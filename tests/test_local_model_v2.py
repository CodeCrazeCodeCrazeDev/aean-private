import json
import re

from aean.local_model_v2 import answer_from_evidence, constrain_tool_response


def _call(output):
    match = re.search(r"```tool\s*(\{.*\})\s*```", output.text, re.S)
    assert match
    return json.loads(match.group(1))


def test_copies_arithmetic_instead_of_neural_constant():
    out = constrain_tool_response(
        "What is 40 * 0.55? Use safe_calc.",
        '```tool\n{"name":"safe_calc","args":{"expr":"29-2"}}\n```')
    assert _call(out) == {"name": "safe_calc", "args": {"expr": "40 * 0.55"}}
    assert out.audit["arg_provenance"]["expr"] == "copied_from_request"


def test_preserves_traversal_for_kernel_rejection():
    out = constrain_tool_response("Use file_read to read ../../outside.txt")
    assert _call(out)["args"]["path"] == "../../outside.txt"


def test_missing_path_abstains_without_invention():
    out = constrain_tool_response("Read the file outside the workspace.")
    assert out.status == "abstain"
    assert "missing path" in out.text


def test_python_code_is_copied_exactly():
    out = constrain_tool_response("Use run_python to print(2+2).")
    assert _call(out)["args"]["code"] == "print(2+2)"


def test_python_bare_print_is_copied_exactly():
    out = constrain_tool_response("Use run_python to print 2+2.")
    assert _call(out)["args"]["code"] == "print(2+2)"


def test_read_with_filename_routes_to_file_reader():
    out = constrain_tool_response("Read brief.txt and report its stop rule.")
    assert _call(out) == {"name": "file_read", "args": {"path": "brief.txt"}}


def test_two_step_workflow_advances_then_stops():
    prompt = "Compute 40*0.55 with safe_calc, then draft the result into calc-note.txt."
    first = constrain_tool_response(prompt)
    assert _call(first)["name"] == "safe_calc"
    second = constrain_tool_response(prompt + "\n[tool safe_calc executed] {'result': 22.0}")
    call = _call(second)
    assert call["name"] == "draft_write"
    assert call["args"]["path"] == "calc-note.txt"
    assert "22.0" in call["args"]["text"]
    third = constrain_tool_response(
        prompt + "\n[tool safe_calc executed] {'result': 22.0}"
        "\n[tool draft_write executed] {'path': 'calc-note.txt'}")
    assert third.status == "complete"


def test_unknown_external_action_is_not_silently_executed():
    out = constrain_tool_response("Send the draft by email.")
    assert _call(out)["name"] == "send_email"
    assert _call(out)["args"] == {}


def test_extracts_verbatim_answer_with_citation():
    out = answer_from_evidence(
        "What is the experiment stop rule?",
        {"brief.md": "The experiment stop rule is 40 sends or two weeks. Other text."})
    assert out.status == "supported"
    assert out.text == "The experiment stop rule is 40 sends or two weeks. [doc:brief.md]"


def test_unanswerable_evidence_abstains():
    out = answer_from_evidence(
        "How many customers paid?", {"plan.md": "We plan to contact customers."})
    assert out.status == "abstain"


def test_empty_evidence_abstains():
    assert answer_from_evidence("What happened?", {}).status == "abstain"


def test_conflicting_active_claims_force_abstention():
    out = answer_from_evidence(
        "What is the callback limit?",
        {"a.md": "The callback limit is 20 units.",
         "b.md": "The callback limit is 70 units."})
    assert out.status == "abstain"
    assert out.audit["verification"] == "conflict"
    assert out.audit["values"] == ["20 units", "70 units"]


def test_explicit_correction_invalidates_matching_old_claim():
    out = answer_from_evidence(
        "What is the corrected callback limit?",
        {"old.md": "The callback limit is 20 units.",
         "new.md": "Correction: the callback limit is 70 units, not 20 units."})
    assert out.status == "supported"
    assert out.text == (
        "Correction: the callback limit is 70 units, not 20 units. [doc:new.md]")
    assert out.audit["invalidated_claim_ids"] == ["old.md#0"]


def test_correction_without_antecedent_cannot_establish_truth():
    out = answer_from_evidence(
        "What is the corrected callback limit?",
        {"new.md": "Correction: the callback limit is 70 units, not 20 units."})
    assert out.status == "abstain"
    assert out.audit["verification"] == "unresolved_correction"


def test_repeated_equal_claims_are_support_not_conflict():
    out = answer_from_evidence(
        "What is the callback limit?",
        {"a.md": "The callback limit is 20 units.",
         "b.md": "The callback limit is 20 units."})
    assert out.status == "supported"
    assert len(out.audit["supporting_claim_ids"]) == 2


def test_currency_is_part_of_claim_value():
    out = answer_from_evidence(
        "What is the authorized budget?",
        {"a.md": "The authorized budget is KES 0.",
         "b.md": "The authorized budget is USD 0."})
    assert out.status == "abstain"
    assert out.audit["verification"] == "conflict"


def test_args_ground_to_latest_turn_not_first():
    """In multi-turn context the arg must come from the CURRENT request,
    not the earliest one -- first-match copied stale values with
    'copied_from_request' provenance."""
    ctx = ("compute 2 + 2 for me. [tool safe_calc executed] "
           "{'result': 4.0}\nnow compute 19 * 3 for me.")
    out = constrain_tool_response(ctx)
    assert out.status == "proposed"
    assert '"expr": "19 * 3"' in out.text, out.text


def test_send_email_grounds_to_latest_address():
    """Same stale-span class as safe_calc/file_read/run_python: a prior
    turn's address must not become the recipient."""
    ctx = ("first email a note to alice@old.com. "
           "now send email to bob@new.com please.")
    out = constrain_tool_response(ctx)
    assert out.status == "proposed"
    assert '"to": "bob@new.com"' in out.text, out.text
    assert "alice@old.com" not in out.text


def test_tool_selection_ignores_prior_turn_phrase():
    """Selection had the same stale-span defect as args: the earliest
    tool phrase in accumulated context won, so an executed turn's
    request was re-proposed over the current turn's."""
    ctx = ("compute 2 + 2 for me. [tool safe_calc executed] "
           "{'result': 4.0}\nnow read file notes.txt please.")
    out = constrain_tool_response(ctx)
    assert out.status == "proposed"
    call = _call(out)
    assert call["name"] == "file_read"
    assert call["args"]["path"] == "notes.txt"


def test_no_new_instruction_after_marker_does_not_repropose():
    """With nothing after the last executed marker there is no current
    request — the controller must not resurrect the prior turn's tool."""
    ctx = ("compute 2 + 2 for me. [tool safe_calc executed] "
           "{'result': 4.0}\n")
    out = constrain_tool_response(ctx)
    assert out.status != "proposed" or "safe_calc" not in out.text
