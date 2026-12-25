"""Shared pacing and bounded retry policy for model-provider requests."""
import asyncio
import logging
import re
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any

logger = logging.getLogger(__name__)

MIN_REQUEST_INTERVAL_SECONDS = 6.2
MAX_RETRIES = 2
MAX_RETRY_WAIT_SECONDS = 30.0


class ProviderRateLimitError(RuntimeError):
    def __init__(self, retry_after: float | None):
        super().__init__("Model provider rate limit remained active after bounded retries")
        self.retry_after = retry_after


class ProviderUnavailableError(RuntimeError):
    """The model provider remained unavailable after bounded retries."""

    def __init__(self, retry_after: float | None):
        super().__init__("Model provider is temporarily unavailable after bounded retries")
        self.retry_after = retry_after


def _exception_items(error: BaseException):
    pending = [error]
    seen: set[int] = set()
    while pending:
        item = pending.pop()
        if id(item) in seen:
            continue
        seen.add(id(item))
        yield item
        if isinstance(item, BaseExceptionGroup):
            pending.extend(item.exceptions)
        if item.__cause__ is not None:
            pending.append(item.__cause__)
        if item.__context__ is not None:
            pending.append(item.__context__)


def is_rate_limit_error(error: BaseException) -> bool:
    for item in _exception_items(error):
        for candidate in (getattr(item, "status_code", None), getattr(item, "code", None)):
            if candidate == 429 or str(candidate).upper() in {"429", "RESOURCE_EXHAUSTED"}:
                return True
            value = getattr(candidate, "value", None)
            if value == 429:
                return True
        status = getattr(item, "status", None)
        if status is not None and str(status).upper() == "RESOURCE_EXHAUSTED":
            return True
        if re.search(r"\b429\b|RESOURCE_EXHAUSTED", str(item), re.I):
            return True
    return False


def is_temporary_unavailable_error(error: BaseException) -> bool:
    for item in _exception_items(error):
        for candidate in (getattr(item, "status_code", None), getattr(item, "code", None)):
            if candidate == 503 or str(candidate).upper() in {"503", "UNAVAILABLE"}:
                return True
            if getattr(candidate, "value", None) == 503:
                return True
        status = getattr(item, "status", None)
        status_name = getattr(status, "name", "")
        if status is not None and (str(status).upper().endswith("UNAVAILABLE")
                                   or str(status_name).upper() == "UNAVAILABLE"):
            return True
        if re.search(r"\b503\b|\bUNAVAILABLE\b", str(item), re.I):
            return True
    return False


def _duration_seconds(value: Any) -> float | None:
    text = str(value).strip().lower()
    if not text:
        return None
    try:
        return max(0.0, float(text))
    except (TypeError, ValueError):
        pass

    matches = list(re.finditer(r"(\d+(?:\.\d+)?)(ms|h|m|s)", text))
    if not matches or "".join(match.group(0) for match in matches) != text:
        return None

    multipliers = {"ms": 0.001, "s": 1, "m": 60, "h": 3600}
    return sum(float(match.group(1)) * multipliers[match.group(2)] for match in matches)


def _retry_after_from_headers(headers: Any) -> float | None:
    if not headers:
        return None
    try:
        values = {str(name).casefold(): value for name, value in headers.items()}
    except AttributeError:
        return None

    retry_after = values.get("retry-after")
    if retry_after is not None:
        try:
            return max(0.0, float(retry_after))
        except (TypeError, ValueError):
            try:
                retry_at = parsedate_to_datetime(str(retry_after))
                if retry_at.tzinfo is None:
                    retry_at = retry_at.replace(tzinfo=timezone.utc)
                return max(0.0, (retry_at - datetime.now(timezone.utc)).total_seconds())
            except (TypeError, ValueError, OverflowError):
                pass

    milliseconds = values.get("retry-after-ms")
    if milliseconds is not None:
        try:
            return max(0.0, float(milliseconds) / 1000)
        except (TypeError, ValueError):
            delay = _duration_seconds(milliseconds)
            if delay is not None:
                return delay

    reset_headers = (
        ("x-ratelimit-remaining-requests", "x-ratelimit-reset-requests"),
        ("x-ratelimit-remaining-tokens", "x-ratelimit-reset-tokens"),
    )
    exhausted_resets = []
    all_resets = []
    for remaining_header, reset_header in reset_headers:
        delay = _duration_seconds(values.get(reset_header))
        if delay is None:
            continue
        all_resets.append(delay)
        try:
            exhausted = float(values.get(remaining_header)) <= 0
        except (TypeError, ValueError):
            exhausted = False
        if exhausted:
            exhausted_resets.append(delay)
    if exhausted_resets:
        return max(exhausted_resets)
    if all_resets:
        return max(all_resets)
    return None


def retry_after_seconds(error: BaseException) -> float | None:
    for item in _exception_items(error):
        for response in (getattr(item, "response", None), item):
            headers = getattr(response, "headers", None)
            delay = _retry_after_from_headers(headers)
            if delay is not None:
                return delay
        delay = getattr(item, "retry_after", None)
        if delay is None:
            delay = getattr(item, "retry_delay", None)
        if delay is not None:
            if hasattr(delay, "total_seconds"):
                delay = delay.total_seconds()
            try:
                return max(0.0, float(delay))
            except (TypeError, ValueError):
                pass
        match = re.search(r"(?:retry(?:ing)?\s+(?:after|in)|retryDelay['\"]?\s*[:=]\s*['\"])(\d+(?:\.\d+)?)\s*(ms|s|seconds?)", str(item), re.I)
        if match:
            delay = float(match.group(1)) / (1000 if match.group(2).lower() == "ms" else 1)
            return delay
    return None


class ModelRequestPolicy:
    def __init__(
        self,
        *,
        min_interval: float = MIN_REQUEST_INTERVAL_SECONDS,
        max_retries: int = MAX_RETRIES,
        max_retry_wait: float = MAX_RETRY_WAIT_SECONDS,
        sleep=asyncio.sleep,
    ):
        self.min_interval = max(0.0, min_interval)
        self.max_retries = max(0, max_retries)
        self.max_retry_wait = max(0.0, max_retry_wait)
        self._sleep = sleep
        self._last_started = 0.0
        self._pace_lock = asyncio.Lock()

    async def _pace(self):
        async with self._pace_lock:
            now = time.monotonic()
            wait = self.min_interval - (now - self._last_started)
            if wait > 0:
                await self._sleep(wait)
            self._last_started = time.monotonic()

    async def invoke(self, model: Any, messages: list[Any]):
        last_delay: float | None = None
        for attempt in range(self.max_retries + 1):
            await self._pace()
            try:
                return await model.ainvoke(messages)
            except Exception as error:
                rate_limited = is_rate_limit_error(error)
                unavailable = is_temporary_unavailable_error(error)
                if not rate_limited and not unavailable:
                    raise
                last_delay = retry_after_seconds(error)
                if last_delay is None:
                    last_delay = min(2 ** attempt, self.max_retry_wait)
                elif last_delay > self.max_retry_wait:
                    logger.warning("Provider retry-after exceeds automatic wait cap; returning bounded service response")
                    error_type = ProviderRateLimitError if rate_limited else ProviderUnavailableError
                    raise error_type(last_delay) from error
                if attempt >= self.max_retries:
                    error_type = ProviderRateLimitError if rate_limited else ProviderUnavailableError
                    raise error_type(last_delay) from error
                error_label = "rate limited" if rate_limited else "temporarily unavailable"
                logger.warning("Model provider %s; retry=%s/%s wait_seconds=%.2f",
                               error_label, attempt + 1, self.max_retries, last_delay)
                await self._sleep(last_delay)
        raise AssertionError("unreachable")


model_request_policy = ModelRequestPolicy()
