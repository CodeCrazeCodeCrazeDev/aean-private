"""Tests for aean.efm_provider — model-independent inference interface."""
from __future__ import annotations

import http.server
import json
import threading
import pytest

from aean.efm_provider import (
    BUDGET_PROFILES,
    DeterministicFakeProvider,
    LocalQwenProvider,
    ModelRequest,
    OpenAICompatibleProvider,
    validate_structured_response,
)


def test_budget_mode_caps_tokens_and_timeout():
    req = ModelRequest(
        task_id="t1", prompt="hi", budget_mode="FAST", max_tokens=9999, timeout_s=999.0
    )
    b = req.resolved_budget()
    assert b["max_tokens"] == BUDGET_PROFILES["FAST"]["max_tokens"]
    assert b["timeout_s"] == BUDGET_PROFILES["FAST"]["timeout_s"]

    with pytest.raises(ValueError):
        ModelRequest(task_id="t1", prompt="hi", budget_mode="UNKNOWN").resolved_budget()


def test_validate_demotes_forbidden_epistemic_and_filters_tools():
    raw = json.dumps({
        "action": "approve",
        "epistemic_type": "observed",
        "claims": [
            {"text": "Demand doubled", "epistemic_type": "grounded"},
            {"text": "Margin est", "epistemic_type": "statistical_estimate"},
        ],
        "tool_proposals": [
            {"tool_name": "compute_unit_economics", "arguments": {"monthly_units": 10}},
            {"tool_name": "wire_transfer", "arguments": {"amount": 5000}},
            {"tool_name": "check_liquidity_and_capacity", "arguments": {}},
        ],
    })
    parsed, accepted, rejected, demoted, err = validate_structured_response(
        raw,
        allowed_tools=("compute_unit_economics", "check_liquidity_and_capacity"),
        max_tool_calls=1,
    )
    assert err == ""
    assert parsed is not None
    assert parsed["epistemic_type"] == "model_prediction"
    assert parsed["claims"][0]["epistemic_type"] == "model_prediction"
    assert parsed["claims"][1]["epistemic_type"] == "statistical_estimate"
    assert demoted == 2
    assert [t.tool_name for t in accepted] == ["compute_unit_economics"]
    assert len(rejected) == 2
    assert {r["reason"] for r in rejected} == {"tool_not_allowed", "tool_budget_exceeded"}


def test_deterministic_fake_provider_malformed_and_refused():
    prov = DeterministicFakeProvider({
        "bad": "not json at all",
        "arr": '[{"action": "approve"}]',
    })
    r_bad = prov.complete(ModelRequest(task_id="bad", prompt="p"))
    assert r_bad.status == "malformed"
    assert r_bad.parsed_json is None

    r_arr = prov.complete(ModelRequest(task_id="arr", prompt="p"))
    assert r_arr.status == "malformed"
    assert r_arr.error == "top_level_not_object"
    assert r_arr.parsed_json is None

    r_miss = prov.complete(ModelRequest(task_id="missing", prompt="p"))
    assert r_miss.status == "refused"


def test_retired_local_qwen_provider_fails_closed(tmp_path):
    prov = LocalQwenProvider(local_dir=str(tmp_path / "absent_qwen"))
    resp = prov.complete(ModelRequest(task_id="t1", prompt="hello"))
    assert resp.status == "refused"
    assert "retired" in resp.error
    assert prov.weights_status()["status"] == "retired"
    assert prov.weights_status()["auto_download"] is False


def test_openai_compatible_provider_rejects_remote_plaintext_http():
    with pytest.raises(ValueError, match="loopback"):
        OpenAICompatibleProvider(
            base_url="http://api.example.com/v1",
            model_id="Qwen/Qwen3.5-2B",
        )
    # HTTPS remote URL is accepted
    prov = OpenAICompatibleProvider(
        base_url="https://api.example.com/v1",
        model_id="Qwen/Qwen3.5-2B",
    )
    assert prov.base_url == "https://api.example.com/v1"


def test_openai_compatible_provider_against_local_stub_server():
    class _Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            length = int(self.headers.get("Content-Length", "0"))
            _ = self.rfile.read(length)
            body = json.dumps({
                "choices": [
                    {
                        "message": {
                            "content": json.dumps({
                                "action": "approve",
                                "claims": [{"text": "ok", "epistemic_type": "observed"}],
                                "tool_proposals": [
                                    {"tool_name": "compute_unit_economics", "arguments": {}}
                                ],
                            })
                        }
                    }
                ],
                "usage": {"prompt_tokens": 12, "completion_tokens": 18},
            }).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format, *args):
            return

    server = http.server.HTTPServer(("127.0.0.1", 0), _Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        prov = OpenAICompatibleProvider(
            base_url=f"http://127.0.0.1:{port}",
            model_id="Qwen/Qwen3.5-2B",
        )
        resp = prov.complete(
            ModelRequest(
                task_id="http_t1",
                prompt="check order",
                allowed_tools=("compute_unit_economics",),
            )
        )
        assert resp.status == "ok"
        assert resp.prompt_tokens == 12
        assert resp.completion_tokens == 18
        assert resp.demoted_epistemic_claims == 1
        assert [t.tool_name for t in resp.tool_proposals] == ["compute_unit_economics"]
    finally:
        server.shutdown()
        server.server_close()


def test_fenced_example_inside_valid_json_claim_parses_cleanly():
    raw = json.dumps(
        {
            "action": "approve",
            "claims": [
                {
                    "text": "Example output:\n```json\n[1, 2, 3]\n```",
                    "epistemic_type": "model_prediction",
                }
            ],
        }
    )
    parsed, _, _, _, err = validate_structured_response(raw)
    assert err == ""
    assert parsed is not None
    assert parsed["action"] == "approve"


def test_bracketed_citation_preamble_before_json_object_parses_cleanly():
    raw = '[1] Based on supplier quote: {"action": "approve", "claims": []}'
    parsed, _, _, _, err = validate_structured_response(raw)
    assert err == ""
    assert parsed is not None
    assert parsed["action"] == "approve"


def test_multiple_unfenced_json_objects_rejected_fail_closed():
    raw = '{"action": "approve"} Wait, reconsidering: {"action": "reject"}'
    parsed, _, _, _, err = validate_structured_response(raw)
    assert parsed is None
    assert err == "multiple_json_objects"


def test_truncated_outer_json_with_nested_approval_rejected():
    raw = '{"draft": {"action": "approve", "claims": []}'
    parsed, _, _, _, err = validate_structured_response(raw)
    assert parsed is None
    assert err == "malformed_json_unbalanced"


def test_array_after_citation_and_truncated_array_rejected():
    parsed1, _, _, _, err1 = validate_structured_response(
        '[1] Options: [{"action": "approve"}]'
    )
    assert parsed1 is None
    assert err1 == "top_level_not_object"

    parsed2, _, _, _, err2 = validate_structured_response(
        '[{"action": "approve"}'
    )
    assert parsed2 is None
    assert err2 == "top_level_not_object"

    parsed3, _, _, _, err3 = validate_structured_response(
        '["note", {"action": "approve"}'
    )
    assert parsed3 is None
    assert err3 == "top_level_not_object"

    parsed4, _, _, _, err4 = validate_structured_response(
        '["x", "y") {"action": "approve"}'
    )
    assert parsed4 is None
    assert err4 == "top_level_not_object"


def test_interval_notation_before_fenced_decision_parses_cleanly():
    raw = (
        'Checking the [0, 1) interval.\n'
        '```json\n{"action": "approve", "claims": []}\n```'
    )
    parsed, _, _, _, err = validate_structured_response(raw)
    assert err == ""
    assert parsed is not None
    assert parsed["action"] == "approve"


def test_link_label_with_inch_mark_before_fenced_decision_parses_cleanly():
    raw = (
        '[5" bracket](https://example.com)\n'
        '```json\n{"action": "approve", "claims": []}\n```'
    )
    parsed, _, _, _, err = validate_structured_response(raw)
    assert err == ""
    assert parsed is not None
    assert parsed["action"] == "approve"


def test_fenced_approval_with_truncated_correction_rejected():
    raw = (
        '```json\n{"action": "approve", "claims": []}\n```\n'
        'Correction: {"action": "reject"'
    )
    parsed, _, _, _, err = validate_structured_response(raw)
    assert parsed is None
    assert err == "malformed_json_unbalanced"


def test_fenced_approval_with_complete_or_array_correction_rejected():
    fenced = '```json\n{"action": "approve", "claims": []}\n```\n'

    parsed_multi, _, _, _, err_multi = validate_structured_response(
        fenced + 'Correction: {"action": "reject"}'
    )
    assert parsed_multi is None
    assert err_multi == "multiple_json_objects"

    parsed_array, _, _, _, err_array = validate_structured_response(
        fenced + 'Options: [{"action": "reject"}]'
    )
    assert parsed_array is None
    assert err_array == "top_level_not_object"


def test_quoted_unbalanced_brace_inside_json_claim_parses_cleanly():
    raw = json.dumps(
        {
            "action": "approve",
            "claims": [
                {
                    "text": "Curly brace inside a string: {",
                    "epistemic_type": "model_prediction",
                }
            ],
        }
    )
    embedded = f"Decision: {raw}"
    fenced = f"```json\n{raw}\n```"

    for candidate in (embedded, fenced):
        parsed, _, _, _, err = validate_structured_response(candidate)
        assert err == ""
        assert parsed is not None
        assert parsed["action"] == "approve"


def test_doubled_comma_before_nested_decision_rejected():
    parsed, _, _, _, err = validate_structured_response(
        'Options: ["note",, {"action": "approve", "claims": []}]'
    )
    assert parsed is None
    assert err == "top_level_not_object"


def test_brace_led_link_label_before_fenced_decision_parses_cleanly():
    raw = (
        '[{supplier}](https://example.com)\n'
        '```json\n{"action": "approve", "claims": []}\n```'
    )
    parsed, _, _, _, err = validate_structured_response(raw)
    assert err == ""
    assert parsed is not None
    assert parsed["action"] == "approve"


def test_unquoted_object_key_in_malformed_array_rejected():
    fenced = '```json\n{"action": "approve", "claims": []}\n```'
    for raw in (
        '[{action: "approve", "claims": []}]',
        '[{action: "approve"}, {"action": "approve", "claims": []}]',
        '[{action: "approve"}]\n' + fenced,
    ):
        parsed, _, _, _, err = validate_structured_response(raw)
        assert parsed is None
        assert err == "top_level_not_object"


def test_markdown_link_label_with_brace_colon_before_fenced_decision_parses_cleanly():
    fenced = '```json\n{"action": "approve", "claims": []}\n```'
    for label in ('{supplier: docs}', '{supplier: "Acme"}'):
        raw = f'[{label}](https://example.com)\n' + fenced
        parsed, _, _, _, err = validate_structured_response(raw)
        assert err == ""
        assert parsed is not None
        assert parsed["action"] == "approve"


def test_malformed_array_with_link_inside_json_string_rejected():
    malformed = '[{"action":"approve","text":"see [supplier](docs)"},'
    for raw in (
        malformed,
        '```json\n' + malformed + '\n```',
    ):
        parsed, _, _, _, err = validate_structured_response(raw)
        assert parsed is None
        assert err == "top_level_not_object"


def test_malformed_array_with_later_markdown_link_rejected():
    raw = '[{"action":"approve"}, [supplier](https://example.com)'
    parsed, _, _, _, err = validate_structured_response(raw)
    assert parsed is None
    assert err == "top_level_not_object"
