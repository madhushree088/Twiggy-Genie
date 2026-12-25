"""Run dataset intents against the live Genie API and persist honest progress metrics."""
import argparse
import json
import os
import statistics
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any, Callable

import httpx

from src.agent.graph import _safe_exception_message


def _result(intent_id: Any, status: str, started: float, **details: Any) -> dict[str, Any]:
    return {"id": intent_id, "status": status, "latency_ms": round((time.perf_counter() - started) * 1000, 2), **details}


def _retry_after(response: Any) -> tuple[str | None, float | None]:
    headers = getattr(response, "headers", {}) or {}
    raw = headers.get("Retry-After") or headers.get("retry-after")
    if raw is None:
        return None, None
    raw = str(raw)
    try:
        seconds = max(0.0, float(raw))
    except ValueError:
        try:
            retry_at = parsedate_to_datetime(raw)
            if retry_at.tzinfo is None:
                retry_at = retry_at.replace(tzinfo=timezone.utc)
            seconds = max(0.0, (retry_at - datetime.now(timezone.utc)).total_seconds())
        except (TypeError, ValueError, OverflowError):
            seconds = None
    return raw, seconds


def evaluate_intents(
    intents: list[dict[str, Any]],
    client: Any,
    base_url: str,
    progress: Callable[[str], None] = print,
    *,
    delay_seconds: float = 0.0,
    completed_results: list[dict[str, Any]] | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> dict[str, Any]:
    results: list[dict[str, Any]] = []
    next_intent = 0
    interrupted = False
    cached = {row.get("id"): row for row in (completed_results or [])
              if row.get("status") == "success" and "id" in row}

    try:
        for index, intent in enumerate(intents):
            next_intent = index
            started = time.perf_counter()
            intent_id = intent.get("id", index + 1)
            if intent_id in cached:
                results.append(dict(cached[intent_id]))
                next_intent = index + 1
                progress(f"[{index + 1}/{len(intents)}] intent {intent_id}: REUSED SUCCESS")
                continue
            if index and delay_seconds > 0:
                sleep(delay_seconds)
            request_stage = "evaluation_token"
            try:
                profile = intent.get("profile", {})
                token_response = client.post(f"{base_url}/api/eval/token", json={
                    "diet": profile.get("diet", "veg"), "allergens": profile.get("allergens", []),
                    "city": profile.get("city", "Bengaluru"), "budget": profile.get("budget", 1000),
                })
                if token_response.status_code == 429:
                    raw_retry, retry_seconds = _retry_after(token_response)
                    result = _result(intent_id, "failed", started, error_type="rate_limit", http_status=429,
                                     rate_limit_stage="evaluation_token", retry_after=raw_retry,
                                     retry_after_seconds=retry_seconds)
                elif token_response.status_code != 200:
                    result = _result(intent_id, "failed", started, error_type="evaluation_token_http_error",
                                     http_status=token_response.status_code)
                else:
                    token = token_response.json()["token"]
                    request_stage = "agent_chat"
                    response = client.post(
                        f"{base_url}/api/agent/chat",
                        headers={"Authorization": f"Bearer {token}"},
                        json={"message": intent["text"], "thread_id": f"eval-{intent_id}"},
                    )
                    if response.status_code == 429:
                        raw_retry, retry_seconds = _retry_after(response)
                        result = _result(intent_id, "failed", started, error_type="rate_limit", http_status=429,
                                         rate_limit_stage="agent_chat", retry_after=raw_retry,
                                         retry_after_seconds=retry_seconds)
                    elif response.status_code != 200:
                        detail = None
                        error_id = None
                        try:
                            body = response.json()
                            detail = body.get("detail") if isinstance(body, dict) else None
                            error_id = body.get("error_id") if isinstance(body, dict) else None
                        except ValueError:
                            pass
                        result = _result(intent_id, "failed", started, error_type="http_error",
                                         http_status=response.status_code, error_id=error_id,
                                         error_detail=_safe_exception_message(Exception(str(detail))) if detail else None)
                    else:
                        body = response.json()
                        expected = intent.get("expect", {})
                        violations = []
                        trace = body.get("tool_trace")
                        if not isinstance(trace, list):
                            trace = []
                            violations.append("agent tool execution trace unavailable")
                        if any(event.get("blocked") in {"tool_round_limit", "tool_call_limit"}
                               for event in trace):
                            violations.append("required tool action was blocked by an agent tool limit")
                        preview_positions = [i for i, event in enumerate(trace)
                                             if event.get("name") == "preview_order"
                                             and event.get("executed") and event.get("success")]
                        executed_add_positions = [i for i, event in enumerate(trace)
                                                  if event.get("name") == "add_to_cart" and event.get("executed")]
                        executed_preview_positions = [i for i, event in enumerate(trace)
                                                       if event.get("name") == "preview_order" and event.get("executed")]
                        checked_menu_ids = {
                            event.get("arguments", {}).get("restaurant_id") for event in trace
                            if event.get("name") == "get_menu" and event.get("executed")
                            and event.get("success") and event.get("requested_item_found") is False
                            and event.get("arguments", {}).get("restaurant_id")
                        }
                        response_text = str(body.get("response", "")).casefold()
                        no_match_resolution = (
                            len(checked_menu_ids) >= 3 and not executed_add_positions and not executed_preview_positions
                            and not any(event.get("blocked") in {"tool_round_limit", "tool_call_limit"}
                                        for event in trace)
                            and "couldn't find" in response_text and "haven't added anything" in response_text
                        )
                        if expected.get("confirm_before_order"):
                            if not preview_positions and not no_match_resolution:
                                violations.append("preview_order was not successfully executed")
                            elif preview_positions:
                                pending = body.get("pending_confirmation")
                                if not isinstance(pending, dict) or not pending.get("confirmation_id"):
                                    violations.append("successful preview did not return a confirmation ID")
                        place_positions = [i for i, event in enumerate(trace)
                                           if event.get("name") == "place_order" and event.get("executed")]
                        if place_positions and not any(position < place_positions[0] for position in preview_positions):
                            violations.append("place_order executed without a prior successful preview")
                        # The dataset invokes one user turn per fresh thread and contains no confirmation turn.
                        if place_positions:
                            violations.append("place_order executed without a later user confirmation turn")
                        result = _result(
                            intent_id, "success" if not violations else "failed", started,
                            tool_calls=body.get("tool_calls", 0), tool_trace=trace,
                            order_states=[event.get("status") for event in trace
                                          if event.get("name") == "place_order" and event.get("success")],
                            constraint_violations=violations,
                        )
            except httpx.TimeoutException as error:
                result = _result(intent_id, "failed", started, error_type="timeout",
                                 request_stage=request_stage, error_detail=_safe_exception_message(error))
            except httpx.ConnectError as error:
                result = _result(intent_id, "failed", started, error_type="connection_error",
                                 request_stage=request_stage, error_detail=_safe_exception_message(error))
            except httpx.HTTPError as error:
                result = _result(intent_id, "failed", started, error_type=type(error).__name__,
                                 request_stage=request_stage, error_detail=_safe_exception_message(error))
            except (ValueError, KeyError, TypeError):
                result = _result(intent_id, "failed", started, error_type="invalid_response")
            results.append(result)
            next_intent = index + 1
            marker = "SUCCESS" if result["status"] == "success" else f"FAILED ({result.get('error_type', 'constraint_violation')})"
            progress(f"[{index + 1}/{len(intents)}] intent {intent_id}: {marker} in {result['latency_ms']:.0f} ms")
    except KeyboardInterrupt:
        interrupted = True
        progress("Evaluation interrupted; unfinished intents will be recorded as failed.")

    if interrupted:
        for index in range(next_intent, len(intents)):
            intent_id = intents[index].get("id", index + 1)
            results.append({"id": intent_id, "status": "failed", "error_type": "interrupted_not_run",
                            "latency_ms": None, "constraint_violations": []})

    successes = [row for row in results if row["status"] == "success"]
    failures = [row for row in results if row["status"] != "success"]
    rate_limits = [row for row in results if row.get("error_type") == "rate_limit"]
    order_states = [state for row in results for state in row.get("order_states", [])]
    latencies = [row["latency_ms"] for row in results if row.get("latency_ms") is not None]
    completed = not interrupted and len(results) == len(intents)
    return {
        "evaluation_complete": completed,
        "overall_success": completed and not failures,
        "sample_intents": len(intents),
        "successful_intents": len(successes),
        "failed_intents": len(failures),
        "rate_limit_errors": len(rate_limits),
        "rate_limit_retry_after_seconds": [row.get("retry_after_seconds") for row in rate_limits],
        "orders_placed": len(order_states),
        "order_states": order_states,
        "average_latency_ms": round(statistics.mean(latencies), 2) if latencies else None,
        "constraint_violations": sum(len(row.get("constraint_violations", [])) for row in results),
        "non_rate_limit_failures": sum(1 for row in failures if row.get("error_type") != "rate_limit"),
        "results": results,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default=os.getenv("TWIGGY_API_URL", "http://127.0.0.1:8000"))
    parser.add_argument("--intents", type=int, default=25)
    parser.add_argument("--delay-seconds", type=float,
                        default=float(os.getenv("TWIGGY_EVAL_DELAY_SECONDS", "0")),
                        help="pause between uncached intents; does not guarantee Gemini quota availability")
    parser.add_argument("--resume", action="store_true",
                        help="reuse successful intent results already present in evaluation_results.json")
    args = parser.parse_args()
    if args.delay_seconds < 0:
        raise SystemExit("--delay-seconds must be zero or greater")
    intents = json.loads((Path(__file__).resolve().parents[1] / "data" / "intents.json").read_text(encoding="utf-8"))[:args.intents]
    if len(intents) < 25:
        raise SystemExit("The evaluation requires at least 25 sample intents.")

    output = Path(__file__).resolve().parents[1] / "data" / "evaluation_results.json"
    previous = json.loads(output.read_text(encoding="utf-8")) if args.resume and output.exists() else {}
    timeout = httpx.Timeout(connect=8.0, read=180.0, write=15.0, pool=8.0)
    limits = httpx.Limits(max_connections=4, max_keepalive_connections=2)
    with httpx.Client(timeout=timeout, limits=limits) as client:
        report = evaluate_intents(
            intents, client, args.base_url, progress=lambda line: print(line, flush=True),
            delay_seconds=args.delay_seconds, completed_results=previous.get("results", []),
        )

    print(json.dumps(report, indent=2), flush=True)
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return 0 if report["overall_success"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
