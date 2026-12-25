import asyncio
from types import SimpleNamespace

import pytest

from src.agent.rate_limit import ModelRequestPolicy, ProviderRateLimitError, ProviderUnavailableError


class _RateLimited(Exception):
    status_code = 429

    def __init__(self, retry_after=None, headers=None):
        super().__init__("RESOURCE_EXHAUSTED")
        response_headers = dict(headers or {})
        if retry_after is not None:
            response_headers["Retry-After"] = str(retry_after)
        self.response = SimpleNamespace(headers=response_headers)


class _Unavailable(Exception):
    status_code = 503

    def __init__(self, retry_after=None):
        super().__init__("503 UNAVAILABLE: This model is currently experiencing high demand")
        headers = {"Retry-After": str(retry_after)} if retry_after is not None else {}
        self.response = SimpleNamespace(headers=headers)


class _SequenceModel:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = 0

    async def ainvoke(self, _messages):
        self.calls += 1
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


def _run_immediate(coroutine):
    while True:
        try:
            yielded = coroutine.send(None)
        except StopIteration as completed:
            return completed.value
        if yielded is not None:
            coroutine.close()
            raise AssertionError(f"unexpected async yield in deterministic test: {yielded!r}")


_delays = []


async def _no_wait(delay):
    _delays.append(delay)
    return None


def test_rate_limit_retries_after_header_then_returns_model_result():
    model = _SequenceModel([_RateLimited(0.01), "ok"])
    policy = ModelRequestPolicy(min_interval=0, max_retries=2, max_retry_wait=0.1, sleep=_no_wait)
    assert _run_immediate(policy.invoke(model, [])) == "ok"
    assert model.calls == 2


def test_rate_limit_retry_count_is_bounded_and_preserves_retry_after():
    model = _SequenceModel([_RateLimited(0), _RateLimited(0), _RateLimited(0), "unreachable"])
    policy = ModelRequestPolicy(min_interval=0, max_retries=2, max_retry_wait=0.1, sleep=_no_wait)
    with pytest.raises(ProviderRateLimitError) as error:
        _run_immediate(policy.invoke(model, []))
    assert model.calls == 3
    assert error.value.retry_after == 0


def test_policy_paces_separate_model_rounds():
    _delays.clear()
    model = _SequenceModel(["first", "second"])
    policy = ModelRequestPolicy(max_retries=0, sleep=_no_wait)
    assert _run_immediate(policy.invoke(model, [])) == "first"
    assert _run_immediate(policy.invoke(model, [])) == "second"
    assert len(_delays) == 1
    assert _delays[0] >= 6.0


def test_groq_token_reset_header_controls_rate_limit_retry_wait():
    delays = []

    async def record_delay(delay):
        delays.append(delay)

    model = _SequenceModel([
        _RateLimited(headers={
            "X-RateLimit-Remaining-Requests": "9",
            "X-RateLimit-Remaining-Tokens": "0",
            "X-RateLimit-Reset-Requests": "2m59.56s",
            "X-RateLimit-Reset-Tokens": "7.66s",
        }),
        "available",
    ])
    policy = ModelRequestPolicy(min_interval=0, max_retries=1, max_retry_wait=10, sleep=record_delay)

    assert _run_immediate(policy.invoke(model, [])) == "available"
    assert model.calls == 2
    assert delays == [7.66]


def test_groq_rate_limit_reset_above_cap_is_not_retried():
    model = _SequenceModel([
        _RateLimited(headers={
            "x-ratelimit-remaining-requests": "0",
            "x-ratelimit-remaining-tokens": "100",
            "x-ratelimit-reset-requests": "45s",
            "x-ratelimit-reset-tokens": "2s",
        }),
        "unreachable",
    ])
    policy = ModelRequestPolicy(min_interval=0, max_retries=2, max_retry_wait=30, sleep=_no_wait)

    with pytest.raises(ProviderRateLimitError) as error:
        _run_immediate(policy.invoke(model, []))

    assert model.calls == 1
    assert error.value.retry_after == 45


def test_retry_after_ms_header_is_converted_to_seconds():
    delays = []

    async def record_delay(delay):
        delays.append(delay)

    model = _SequenceModel([
        _RateLimited(headers={"retry-after-ms": "1250"}),
        "available",
    ])
    policy = ModelRequestPolicy(min_interval=0, max_retries=1, sleep=record_delay)

    assert _run_immediate(policy.invoke(model, [])) == "available"
    assert delays == [1.25]


def test_long_retry_after_is_returned_without_retrying_early():
    model = _SequenceModel([_RateLimited(45), "unreachable"])
    policy = ModelRequestPolicy(min_interval=0, max_retries=2, max_retry_wait=1, sleep=_no_wait)
    with pytest.raises(ProviderRateLimitError) as error:
        _run_immediate(policy.invoke(model, []))
    assert model.calls == 1
    assert error.value.retry_after == 45


def test_temporary_503_retries_and_succeeds_after_retry_after():
    delays = []

    async def record_delay(delay):
        delays.append(delay)

    model = _SequenceModel([_Unavailable(0.75), "available"])
    policy = ModelRequestPolicy(min_interval=0, max_retries=2, max_retry_wait=30, sleep=record_delay)

    assert _run_immediate(policy.invoke(model, [])) == "available"
    assert model.calls == 2
    assert delays == [0.75]


def test_temporary_503_retries_are_bounded_and_exhaustion_preserves_retry_after():
    model = _SequenceModel([_Unavailable(1.25), _Unavailable(1.25), _Unavailable(1.25), "unreachable"])
    policy = ModelRequestPolicy(min_interval=0, max_retries=2, max_retry_wait=30, sleep=_no_wait)

    with pytest.raises(ProviderUnavailableError) as error:
        _run_immediate(policy.invoke(model, []))

    assert model.calls == 3
    assert error.value.retry_after == 1.25


def test_503_retry_after_over_cap_returns_without_retrying_early():
    model = _SequenceModel([_Unavailable(45), "unreachable"])
    policy = ModelRequestPolicy(min_interval=0, max_retries=2, max_retry_wait=30, sleep=_no_wait)

    with pytest.raises(ProviderUnavailableError) as error:
        _run_immediate(policy.invoke(model, []))

    assert model.calls == 1
    assert error.value.retry_after == 45
