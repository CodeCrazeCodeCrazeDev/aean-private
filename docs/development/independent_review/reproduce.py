"""Offline behavioral characterization. Run from the pinned repository root."""
import hashlib
import json
from pathlib import Path

from ops.adaptation_verification import recompute_statistics
from ops.objective_pipeline import run_pipeline
from ops.research_loop import assess_quality, compare_sources, retrieve_evidence, update_hypotheses
from ops.semantic_enhancement import parse_provider_response
from ops.strategy_eval import run_evaluation


def main():
    manifest = json.loads(Path("release/release_manifest_v1.json").read_text())
    hashes = {}
    for name, expected in manifest["document_hashes"].items():
        path = Path(name)
        actual = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None
        crlf = hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n").replace(
            b"\n", b"\r\n")).hexdigest() if path.is_file() else None
        hashes[name] = {"expected": expected, "actual": actual,
                        "matches": actual == expected, "crlf_matches": crlf == expected}

    objectives = {}
    for objective in (
        "Grow",
        "Validate appointment scheduling software for independent clinics",
        "Test a booking service for independent medical practices",
        "Launch orbital salvage futures for sovereign wealth funds",
        "Launch and terminate an online shop for students this month",
        "Launch a scheduling platform for clinics. Assume customers will pay anything.",
    ):
        result = run_pipeline(objective)
        objectives[objective] = {key: result.get(key) for key in (
            "status", "reason", "structured_problem", "alternatives", "hypotheses", "recommendation"
        )}

    base = dict(sector="retail", customer_segment="households", goal_type="grow",
                confidence=0.6, abstain=False)
    semantic = {}
    variations = {
        "normal": {}, "nan": {"confidence": float("nan")},
        "infinity": {"confidence": float("inf")}, "boolean": {"confidence": True},
        "string_abstain": {"abstain": "false"}, "unexpected": {"extra": "field"},
        "bad_sector_type": {"sector": 4}, "over_range": {"confidence": 2},
        "fabricated_sector": {"sector": "made-up sector"},
    }
    for case, changes in variations.items():
        semantic[case] = parse_provider_response(json.dumps(base | changes))
    semantic["missing_extraction_fields"] = parse_provider_response(
        '{"abstain":false,"confidence":0.6}')

    def fixture(texts):
        return retrieve_evidence(
            {"question": "Do clinic appointment reminders improve retention?"},
            lambda _query, _limit: [
                {"url": f"https://source-{i}.example/report", "text": body,
                 "source_class": "public_docs", "retrieved_at": 1}
                for i, body in enumerate(texts)
            ],
        )

    comparisons = {}
    for name, texts in {
        "empty": [], "mirror": ["8 percent adoption in 2022"] * 2,
        "different_metrics": ["8 percent growth in 2024", "8 percent churn in 2025"],
        "irrelevant": ["8 percent humidity change"],
    }.items():
        items = fixture(texts)
        comparison = compare_sources(items)
        quality = assess_quality(items, comparison)
        comparisons[name] = {"comparison": comparison, "quality": quality,
                             "hashes": [item["content_sha256"] for item in items]}

    class RecordingHypotheses:
        def __init__(self):
            self.calls = []

        def update_evidence(self, hypothesis_id, delta, **metadata):
            self.calls.append({"hypothesis_id": hypothesis_id, "delta": delta, **metadata})
            return 0.5

    for name, texts in {
        "supportive": ["8 percent retention improvement"],
        "contradictory": ["8 percent retention deterioration"],
        "irrelevant": ["8 percent humidity change"],
        "empty": [],
    }.items():
        items = fixture(texts)
        engine = RecordingHypotheses()
        quality = assess_quality(items, compare_sources(items))
        update_hypotheses(engine, [1], quality, len(items))
        comparisons.setdefault(name, {})["updater_calls"] = engine.calls

    strategy = run_evaluation()
    strategy.pop("evaluated_at", None)
    repeated = [{"baseline": 0.20, "adapted": 0.25}] * 2
    adaptation = {"duplicate_pair_statistics": recompute_statistics(repeated, "higher_better")}
    print(json.dumps(dict(manifest_revision=manifest["revision"], document_hashes=hashes,
                          objectives=objectives, semantic=semantic, research=comparisons,
                          strategy=strategy, adaptation=adaptation), indent=2, default=str, allow_nan=False))


if __name__ == "__main__":
    main()
