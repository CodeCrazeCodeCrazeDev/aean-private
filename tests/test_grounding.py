"""Grounding-layer regression tests: the copy mechanism must re-derive
arg values from the RIGHT span of context, and the answer verifier must
not pass numbers that only substring-match."""
import sys
sys.path.insert(0, '.')

from aean.grounding import (_extract_arg, answer_supported, ground_call,
                            ground_tool_calls)


def test_extract_arg_takes_last_expression_not_first():
    """Multi-turn context: an earlier instruction's expression must NOT
    ground the current call -- the first match was copied verbatim as
    'copied' provenance while being a stale value."""
    ctx = ("first compute 2 + 2 for me. [tool safe_calc executed] "
           "{'result': 4.0}\nnow compute 19 * 3 for me.")
    assert _extract_arg("expr", ctx) == "19 * 3"


def test_extract_arg_takes_last_filename():
    ctx = ("open brief-01.txt first. [tool file_read executed] "
           "{'stdout': 'ok'}\nnow open brief-12.txt")
    assert _extract_arg("path", ctx) == "brief-12.txt"


def test_ground_call_marks_stale_copy_as_copied_new_value():
    ctx = "please evaluate 7 * 8 with the calculator"
    call = {"name": "safe_calc", "args": {"expr": "2 + 2"}}
    new, prov = ground_call(call, ctx)
    assert new["args"]["expr"] == "7 * 8"
    assert prov["expr"] == "copied"


def test_answer_supported_rejects_substring_number_match():
    """Claim number '5' must not be supported by a doc containing '25'
    -- the old substring check treated it as present."""
    draft = "the venture burned 5 cash [doc:a]"
    docs = {"a": "the venture burned 25 cash this quarter"}
    ok, _ = answer_supported(draft, docs)
    assert not ok


def test_answer_supported_accepts_exact_number():
    draft = "the venture burned 25 cash [doc:a]"
    docs = {"a": "the venture burned 25 cash this quarter"}
    ok, _ = answer_supported(draft, docs)
    assert ok


def test_answer_supported_decimal_not_confused_by_prefix():
    """Claim '0.55' must not match doc '10.55'."""
    draft = "the rate is 0.55 per the filing [doc:a]"
    docs = {"a": "the rate is 10.55 per the filing"}
    ok, _ = answer_supported(draft, docs)
    assert not ok


def test_extract_arg_quoted_text_takes_last_match():
    """The quoted fallback had the same stale-span residual: first
    quoted string in accumulated context grounded 'text' instead of
    the current instruction's."""
    ctx = ("remind me the codename is 'project alpha'.\n"
           "now draft 'project beta' into notes.txt")
    assert _extract_arg("text", ctx) == "project beta"
