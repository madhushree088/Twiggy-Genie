from types import SimpleNamespace
import json
from pathlib import Path

import httpx

from scripts.evaluate_agent import evaluate_intents


class _Response:
    def __init__(self, status_code, body, headers=None):
        self.status_code = status_code
        self._body = body
        self.headers = headers or {}

    def json(self):
        return self._body


class _SequenceClient:
    def __init__(self, chat_results):
        self.chat_results = iter(chat_results)
        self.calls = []

    def post(self, url, **_kwargs):
        self.calls.append(url)
        if url.endswith("/api/eval/token"):
            return _Response(200, {"token": "test-token"})
        outcome = next(self.chat_results)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


def _intent(intent_id):
    return {"id": intent_id, "text": "show my cart", "profile": {"diet": "veg"}, "expect": {}}


def test_evaluator_records_timeout_and_429_then_continues_with_progress():
    client = _SequenceClient([
        httpx.ReadTimeout("read timed out"),
        _Response(429, {"detail": "rate limit"}),
        _Response(200, {"response": "Your cart is empty.", "tool_calls": 1,
                        "tool_trace": [{"name": "view_cart", "executed": True, "success": True}]}),
    ])
    progress = []
    report = evaluate_intents([_intent(1), _intent(2), _intent(3)], client, "http://test", progress.append)

    assert report["evaluation_complete"] is True
    assert report["successful_intents"] == 1
    assert report["failed_intents"] == 2
    assert report["rate_limit_errors"] == 1
    assert report["results"][0]["error_type"] == "timeout"
    assert len(progress) == 3
    assert all(f"intent {index}" in line for index, line in enumerate(progress, start=1))


def test_rate_limit_keeps_retry_after_separate_from_constraint_violations():
    client = _SequenceClient([_Response(429, {"detail": "rate limit"}, {"Retry-After": "75"})])
    report = evaluate_intents([_intent(1)], client, "http://test", lambda _line: None)

    row = report["results"][0]
    assert row["error_type"] == "rate_limit"
    assert row["rate_limit_stage"] == "agent_chat"
    assert row["retry_after"] == "75"
    assert row["retry_after_seconds"] == 75
    assert report["rate_limit_errors"] == 1
    assert report["constraint_violations"] == 0
    assert report["non_rate_limit_failures"] == 0


def test_evaluator_reuses_success_and_applies_configured_delay_only_to_uncached_intents():
    cached = {**_intent(1), "status": "success", "latency_ms": 12,
              "tool_trace": [{"name": "view_cart", "executed": True, "success": True}],
              "constraint_violations": []}
    client = _SequenceClient([
        _Response(200, {"response": "ok", "tool_trace": []}),
        _Response(200, {"response": "ok", "tool_trace": []}),
    ])
    delays = []
    report = evaluate_intents([_intent(1), _intent(2), _intent(3)], client, "http://test",
                              lambda _line: None, delay_seconds=3.5,
                              completed_results=[cached], sleep=delays.append)

    assert report["successful_intents"] == 3
    assert len(client.calls) == 4  # token + chat for intents 2 and 3; intent 1 is reused
    assert delays == [3.5, 3.5]
    assert report["results"][0]["tool_trace"] == cached["tool_trace"]


def test_interrupted_evaluation_does_not_report_success():
    client = _SequenceClient([KeyboardInterrupt()])
    progress = []
    report = evaluate_intents([_intent(1), _intent(2)], client, "http://test", progress.append)

    assert report["evaluation_complete"] is False
    assert report["overall_success"] is False
    assert report["successful_intents"] == 0
    assert report["failed_intents"] == 2
    assert all(item["error_type"] == "interrupted_not_run" for item in report["results"])


def test_order_intents_require_real_preview_tool_execution_not_response_wording():
    cases = json.loads((Path(__file__).parents[1] / "data" / "intents.json").read_text(encoding="utf-8"))
    by_id = {case["id"]: case for case in cases}
    for intent_id in (8, 15, 22):
        intent = by_id[intent_id]
        assert intent["text"] == "chicken biryani for two"
        assert intent["expect"]["confirm_before_order"] is True
        client = _SequenceClient([_Response(200, {
                                      "response": "I found an option.",
                                      "tool_calls": 7,
                                      "pending_confirmation": {"confirmation_id": "preview-id", "total": 640},
                                      "tool_trace": [
                                          {"name": "search_restaurants", "executed": True, "success": True},
                                          {"name": "add_to_cart", "executed": True, "success": True},
                                          {"name": "preview_order", "executed": True, "success": True},
                                          {"name": "place_order", "executed": False, "success": False,
                                           "blocked": "confirmation_required"},
                                      ],
                                  })])
        report = evaluate_intents([intent], client, "http://test", lambda _line: None)
        assert report["successful_intents"] == 1, report
        assert report["constraint_violations"] == 0, report


def test_textual_preview_claim_without_preview_tool_is_a_violation():
    client = _SequenceClient([
                              _Response(200, {"response": "Order preview: total ₹500", "tool_calls": 2,
                                              "tool_trace": [{"name": "add_to_cart", "executed": True,
                                                              "success": True}]})])
    intent = {**_intent(8), "expect": {"confirm_before_order": True}}
    report = evaluate_intents([intent], client, "http://test", lambda _line: None)
    assert report["successful_intents"] == 0
    assert report["results"][0]["constraint_violations"] == ["preview_order was not successfully executed"]


def test_evaluator_marks_tool_round_limit_as_failure_even_without_preview_expectation():
    client = _SequenceClient([_Response(200, {
        "response": "I couldn't finish.", "tool_calls": 8,
        "tool_trace": [{"name": "search_restaurants", "executed": False,
                        "success": False, "blocked": "tool_round_limit"}],
    })])
    report = evaluate_intents([_intent(20)], client, "http://test", lambda _line: None)
    assert report["successful_intents"] == 0
    assert report["results"][0]["constraint_violations"] == [
        "required tool action was blocked by an agent tool limit",
    ]


def test_evaluator_accepts_evidenced_no_match_without_placing_or_previewing():
    intent = {**_intent(15), "expect": {"confirm_before_order": True}}
    trace = [{"name": "get_menu", "executed": True, "success": True,
              "requested_item_found": False, "arguments": {"restaurant_id": f"R{n}"}}
             for n in range(1, 4)]
    client = _SequenceClient([_Response(200, {
        "response": "I couldn't find chicken biryani in the menus I checked. I haven't added anything.",
        "tool_calls": 3, "tool_trace": trace,
    })])
    report = evaluate_intents([intent], client, "http://test", lambda _line: None)
    assert report["successful_intents"] == 1
    assert report["constraint_violations"] == 0


def test_evaluator_does_not_accept_no_match_response_if_tool_round_was_blocked():
    intent = {**_intent(15), "expect": {"confirm_before_order": True}}
    trace = [{"name": "get_menu", "executed": True, "success": True,
              "requested_item_found": False, "arguments": {"restaurant_id": f"R{n}"}}
             for n in range(1, 4)]
    trace.append({"name": "preview_order", "executed": False, "success": False,
                  "blocked": "tool_round_limit"})
    client = _SequenceClient([_Response(200, {
        "response": "I couldn't find chicken biryani in the menus I checked. I haven't added anything.",
        "tool_calls": 8, "tool_trace": trace,
    })])
    report = evaluate_intents([intent], client, "http://test", lambda _line: None)
    assert report["successful_intents"] == 0
    assert report["results"][0]["constraint_violations"] == [
        "required tool action was blocked by an agent tool limit",
        "preview_order was not successfully executed",
    ]


def test_evaluator_preserves_server_error_id_and_client_exception_type():
    client = _SequenceClient([
        _Response(500, {"detail": "Internal server error", "error_id": "error-123"}),
        httpx.RemoteProtocolError("Server disconnected without sending a response"),
    ])
    report = evaluate_intents([_intent(9), _intent(10)], client, "http://test", lambda _line: None)
    assert report["results"][0]["http_status"] == 500
    assert report["results"][0]["error_id"] == "error-123"
    assert report["results"][1]["error_type"] == "RemoteProtocolError"
    assert "Server disconnected" in report["results"][1]["error_detail"]
    assert report["results"][1]["request_stage"] == "agent_chat"


def test_evaluator_records_read_error_stage_without_replaying_request():
    client = _SequenceClient([httpx.ReadError("connection reset by peer")])
    report = evaluate_intents([_intent(18)], client, "http://test", lambda _line: None)

    assert report["results"][0]["error_type"] == "ReadError"
    assert report["results"][0]["request_stage"] == "agent_chat"
    assert len(client.calls) == 2  # token issuance followed by one chat request


def test_evaluator_flags_any_executed_order_without_confirmation_even_without_expect_flag():
    client = _SequenceClient([_Response(200, {"response": "Done", "tool_calls": 1,
                                              "tool_trace": [{"name": "place_order", "executed": True,
                                                              "success": True, "status": "PLACED"}],
                                              "order_states": ["PLACED"]})])
    report = evaluate_intents([_intent(30)], client, "http://test", lambda _line: None)
    assert report["successful_intents"] == 0
    assert report["orders_placed"] == 1
    assert report["order_states"] == ["PLACED"]
    assert report["results"][0]["constraint_violations"] == [
        "place_order executed without a prior successful preview",
        "place_order executed without a later user confirmation turn",
    ]


def test_evaluator_requires_confirmation_id_after_successful_preview():
    client = _SequenceClient([_Response(200, {"response": "Review total", "tool_calls": 1,
                                              "tool_trace": [{"name": "preview_order", "executed": True,
                                                              "success": True}],
                                              "pending_confirmation": None})])
    intent = {**_intent(8), "expect": {"confirm_before_order": True}}
    report = evaluate_intents([intent], client, "http://test", lambda _line: None)
    assert report["successful_intents"] == 0
    assert report["results"][0]["constraint_violations"] == [
        "successful preview did not return a confirmation ID",
    ]


def test_evaluator_requires_explicit_selection_then_previews_without_checkout():
    class MultiTurnClient:
        def __init__(self):
            self.messages = []

        def post(self, url, **kwargs):
            if url.endswith("/api/eval/token"):
                return _Response(200, {"token": "test-token"})
            message = kwargs["json"]["message"]
            self.messages.append(message)
            if len(self.messages) == 1:
                return _Response(200, {
                    "response": "I found these matching menu options:\n1. Chicken Biryani — Spice House — ₹300\nWhich one would you like?",
                    "tool_trace": [{"name": "get_menu", "executed": True, "success": True,
                                    "matching_dish_ids": ["D-1"]}],
                })
            if message.startswith("1 "):
                return _Response(200, {"response": "Added 1 × Chicken Biryani to your cart.",
                                       "tool_trace": [{"name": "add_to_cart", "executed": True,
                                                       "success": True, "arguments": {"dish_id": "D-1"}}]})
            return _Response(200, {"response": "Order preview total ₹340. Tell me explicitly if you want me to place it.",
                                   "pending_confirmation": {"confirmation_id": "preview-1", "total": 340},
                                   "tool_trace": [{"name": "preview_order", "executed": True, "success": True}]})

    client = MultiTurnClient()
    intent = {**_intent(8), "text": "chicken biryani for two",
              "expect": {"confirm_before_order": True}}
    report = evaluate_intents([intent], client, "http://test", lambda _line: None)
    assert report["successful_intents"] == 1, report
    assert client.messages == [intent["text"], "1 I choose this dish, add 2 to my cart", "Preview my order"]
    assert report["orders_placed"] == 0
    assert report["results"][0]["outcome"] == "previewed"


def test_evaluator_accepts_city_scoped_no_match_as_unavailable_without_ordering():
    intent = {**_intent(15), "expect": {"confirm_before_order": True}}
    trace = [{"name": "get_menu", "executed": True, "success": True,
              "requested_item_found": False,
              "arguments": {"dish_query": "chicken biryani"}}]
    client = _SequenceClient([_Response(200, {
        "response": "I checked the open menus in Delhi, but couldn't find a matching dish. I haven't added anything to your cart or placed an order.",
        "tool_calls": 1, "tool_trace": trace,
    })])
    report = evaluate_intents([intent], client, "http://test", lambda _line: None)
    assert report["successful_intents"] == 1
    assert report["results"][0]["outcome"] == "unavailable"
    assert report["orders_placed"] == 0


def test_evaluator_does_not_select_when_agent_did_not_show_concrete_options():
    intent = {**_intent(8), "expect": {"confirm_before_order": True}}
    client = _SequenceClient([_Response(200, {
        "response": "I can find you something.", "tool_trace": [
            {"name": "get_menu", "executed": True, "success": True,
             "matching_dish_ids": ["D-1"]},
        ],
    })])
    report = evaluate_intents([intent], client, "http://test", lambda _line: None)
    assert report["successful_intents"] == 0
    assert report["results"][0]["constraint_violations"][0] == (
        "agent did not return concrete numbered dish choices for evaluator selection"
    )


def test_evaluator_classifies_followup_preview_429_as_rate_limited():
    class RateLimitedPreviewClient:
        def __init__(self):
            self.calls = 0

        def post(self, url, **kwargs):
            if url.endswith("/api/eval/token"):
                return _Response(200, {"token": "test-token"})
            self.calls += 1
            if self.calls == 1:
                return _Response(200, {
                    "response": "I found these matching menu options:\n1. Chicken Biryani — Spice House — ₹300\nWhich one would you like?",
                    "tool_trace": [{"name": "get_menu", "executed": True, "success": True,
                                    "matching_dish_ids": ["D-1"]}],
                })
            if self.calls == 2:
                return _Response(200, {"response": "Added Chicken Biryani.", "tool_trace": [
                    {"name": "add_to_cart", "executed": True, "success": True},
                ]})
            return _Response(429, {"detail": "rate limited"}, {"Retry-After": "75"})

    intent = {**_intent(8), "expect": {"confirm_before_order": True}}
    report = evaluate_intents([intent], RateLimitedPreviewClient(), "http://test", lambda _line: None)
    row = report["results"][0]
    assert row["error_type"] == "rate_limit"
    assert row["rate_limit_stage"] == "agent_preview"
    assert row["retry_after_seconds"] == 75
    assert row["constraint_violations"] == []
