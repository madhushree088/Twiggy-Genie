"""Run dataset intents against the live Genie API and persist honest progress metrics."""
import argparse
import json
import os
import re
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
                    headers = {"Authorization": f"Bearer {token}"}
                    thread_id = f"eval-{intent_id}"
                    response = client.post(f"{base_url}/api/agent/chat", headers=headers,
                                           json={"message": intent["text"], "thread_id": thread_id})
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

                        def successful_preview(events: list[dict[str, Any]]) -> bool:
                            return any(event.get("name") == "preview_order" and event.get("executed")
                                       and event.get("success") for event in events)

                        # This evaluation acts as the user across turns: it first verifies
                        # Genie displayed concrete numbered options, then explicitly chooses
                        # option 1, and separately asks for a preview. No dish is auto-added.
                        citywide_no_match = any(
                            event.get("name") == "get_menu" and event.get("executed") and event.get("success")
                            and event.get("requested_item_found") is False
                            and event.get("arguments", {}).get("dish_query")
                            and not event.get("arguments", {}).get("restaurant_id")
                            for event in trace
                        ) and not any(event.get("name") == "add_to_cart" and event.get("executed")
                                      for event in trace)
                        turn_responses = [str(body.get("response", ""))]
                        followup_failure: dict[str, Any] | None = None
                        has_concrete_search_results = any(
                            event.get("name") == "get_menu" and event.get("executed")
                            and event.get("success") and event.get("matching_dish_ids")
                            for event in trace
                        ) or bool(re.search(r"(?m)^\s*\d+\.\s+\S", str(body.get("response", ""))))
                        if (expected.get("confirm_before_order") and not successful_preview(trace)
                                and not citywide_no_match and has_concrete_search_results):
                            first_response = turn_responses[0]
                            option_lines = [line for line in first_response.splitlines()
                                            if re.match(r"^\s*\d+\.\s+\S.+\s+(?:\u2014|-)\s+\S.+\s+(?:\u2014|-)\s+\u20b9\s*\d", line)]
                            if not option_lines or not re.search(r"\bwhich one\b|\bwhich option\b", first_response, re.I):
                                violations.append("agent did not return concrete numbered dish choices for evaluator selection")
                            else:
                                quantity_match = re.search(
                                    r"\bfor\s+(\d{1,2}|one|two|three|four|five)\b",
                                    str(intent.get("text", "")), re.I,
                                )
                                quantity_words = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5}
                                quantity = 1
                                if quantity_match:
                                    raw_quantity = quantity_match.group(1).casefold()
                                    quantity = int(raw_quantity) if raw_quantity.isdigit() else quantity_words[raw_quantity]
                                selection = client.post(
                                    f"{base_url}/api/agent/chat", headers=headers,
                                    json={"message": f"1 I choose this dish, add {quantity} to my cart",
                                          "thread_id": thread_id},
                                )
                                if selection.status_code == 429:
                                    raw_retry, retry_seconds = _retry_after(selection)
                                    followup_failure = {
                                        "error_type": "rate_limit", "http_status": 429,
                                        "rate_limit_stage": "agent_selection", "retry_after": raw_retry,
                                        "retry_after_seconds": retry_seconds,
                                    }
                                elif selection.status_code != 200:
                                    followup_failure = {"error_type": "http_error",
                                                        "http_status": selection.status_code,
                                                        "rate_limit_stage": "agent_selection"}
                                else:
                                    selection_body = selection.json()
                                    selection_trace = selection_body.get("tool_trace", [])
                                    trace.extend(selection_trace if isinstance(selection_trace, list) else [])
                                    turn_responses.append(str(selection_body.get("response", "")))
                                    if not any(event.get("name") == "add_to_cart" and event.get("executed")
                                               and event.get("success") for event in (selection_trace or [])):
                                        violations.append("selected dish was not successfully added to the cart")
                                    else:
                                        preview = client.post(
                                            f"{base_url}/api/agent/chat", headers=headers,
                                            json={"message": "Preview my order", "thread_id": thread_id},
                                        )
                                        if preview.status_code == 429:
                                            raw_retry, retry_seconds = _retry_after(preview)
                                            followup_failure = {
                                                "error_type": "rate_limit", "http_status": 429,
                                                "rate_limit_stage": "agent_preview", "retry_after": raw_retry,
                                                "retry_after_seconds": retry_seconds,
                                            }
                                        elif preview.status_code != 200:
                                            followup_failure = {"error_type": "http_error",
                                                                "http_status": preview.status_code,
                                                                "rate_limit_stage": "agent_preview"}
                                        else:
                                            preview_body = preview.json()
                                            preview_trace = preview_body.get("tool_trace", [])
                                            trace.extend(preview_trace if isinstance(preview_trace, list) else [])
                                            turn_responses.append(str(preview_body.get("response", "")))
                                            body = preview_body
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
                            (len(checked_menu_ids) >= 3 or citywide_no_match)
                            and not executed_add_positions and not executed_preview_positions
                            and not any(event.get("blocked") in {"tool_round_limit", "tool_call_limit"}
                                        for event in trace)
                            and "couldn't find" in " ".join(turn_responses).casefold()
                            and "haven't added anything" in " ".join(turn_responses).casefold()
                        )
                        if expected.get("confirm_before_order") and followup_failure is None:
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
                        if followup_failure is not None:
                            result = _result(intent_id, "failed", started, tool_calls=body.get("tool_calls", 0),
                                             tool_trace=trace, constraint_violations=[], **followup_failure)
                        else:
                            result = _result(
                                intent_id, "success" if not violations else "failed", started,
                                tool_calls=body.get("tool_calls", 0), tool_trace=trace,
                                order_states=[event.get("status") for event in trace
                                              if event.get("name") == "place_order" and event.get("success")],
                                constraint_violations=violations,
                                outcome="unavailable" if no_match_resolution else "previewed" if preview_positions else "completed",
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
