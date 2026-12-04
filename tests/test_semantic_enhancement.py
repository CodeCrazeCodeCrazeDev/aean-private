"""WS3 semantic enhancement seam — governance verification with scripted providers."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ops.objective_pipeline import extract_problem_frame
from ops.semantic_enhancement import semantic_enhance_frame, parse_provider_response

OBJECTIVE = "Help small accounting firms reduce time chasing late client documents"


def test_offline_passthrough_is_honest_fallback():
    frame = extract_problem_frame(OBJECTIVE)
    out = semantic_enhance_frame(OBJECTIVE, frame, provider=None)
    assert out["enhancement"]["fallback"] is True
    assert "offline" in out["enhancement"]["fallback_reason"]


def test_provider_fills_unknowns_with_semantic_provenance():
    def provider(prompt):
        return '{"sector": "accounting-tech", "customer_segment": "small firms", "goal_type": "validate", "confidence": 0.9, "abstain": false}'
    frame = extract_problem_frame("something vague but long enough to pass the length gate easily")
    assert frame["sector"].basis == "unknown"
    out = semantic_enhance_frame("x", frame, provider=provider)
    assert out["sector"].basis == "inferred_semantic"
    assert "sector" in out["enhancement"]["fields_filled"]


def test_operator_supplied_never_overridden():
    def provider(prompt):
        return '{"sector": "wrong-sector", "customer_segment": null, "goal_type": null, "confidence": 0.99, "abstain": false}'
    frame = extract_problem_frame(OBJECTIVE, {"sector": "correct-sector"})
    out = semantic_enhance_frame(OBJECTIVE, frame, provider=provider)
    assert out["sector"].value == "correct-sector"
    assert out["sector"].basis == "operator_supplied"
    assert any(d["resolution"].startswith("operator_supplied") for d in out["enhancement"]["disagreements"])


def test_malformed_output_falls_back():
    for bad in ["not json", '{"no_schema": true}', "", '{"confidence": "high", "abstain": false}']:
        frame = extract_problem_frame(OBJECTIVE)
        out = semantic_enhance_frame(OBJECTIVE, frame, provider=lambda p: bad)
        assert out["enhancement"]["fallback"] is True, bad
        assert out["sector"].basis != "inferred_semantic"


def test_low_confidence_and_abstention_fall_back():
    low = '{"sector": "x", "customer_segment": null, "goal_type": null, "confidence": 0.2, "abstain": false}'
    absn = '{"sector": "x", "customer_segment": null, "goal_type": null, "confidence": 0.9, "abstain": true}'
    for raw in (low, absn):
        frame = extract_problem_frame(OBJECTIVE)
        out = semantic_enhance_frame(OBJECTIVE, frame, provider=lambda p: raw)
        assert out["enhancement"]["fallback"] is True


def test_deterministic_disagreement_recorded_not_overridden():
    def provider(prompt):
        return '{"sector": "zz-no-match", "customer_segment": null, "goal_type": null, "confidence": 0.9, "abstain": false}'
    frame = extract_problem_frame(OBJECTIVE)
    original = frame["sector"].value
    if frame["sector"].basis == "inferred":
        out = semantic_enhance_frame(OBJECTIVE, frame, provider=provider)
        assert out["sector"].value == original  # deterministic wins
        assert out["enhancement"]["disagreements"]


def test_parse_strictness():
    assert parse_provider_response('{"sector": "a", "confidence": 0.5, "abstain": false}') is not None
    assert parse_provider_response('[1,2]') is None
    assert parse_provider_response('{"sector": 42, "confidence": 0.5, "abstain": false}')["sector"] is None


def test_sem01_invalid_confidence_rejected_not_normalized():
    """Original review reproduction: NaN, infinity and boolean confidence were
    normalized into acceptance. Strict parsing must reject all of them."""
    import json
    for bad_conf in ('NaN', 'Infinity', 'true', '1.5', '-0.5', '"high"'):
        raw = '{"sector": "x", "customer_segment": null, "goal_type": null, "confidence": %s, "abstain": false}' % bad_conf
        assert parse_provider_response(raw) is None, bad_conf
    # legitimate values still parse
    good = parse_provider_response('{"sector": "x", "customer_segment": null, "goal_type": null, "confidence": 0.7, "abstain": false}')
    assert good is not None and good["confidence"] == 0.7
    edge = parse_provider_response('{"sector": null, "customer_segment": null, "goal_type": null, "confidence": 0.0, "abstain": true}')
    assert edge is not None
