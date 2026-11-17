"""Validate the rsi-research-v1 verification contract.

The audit records the six AEAN-GENESIS research directives checked
against primary sources on 2026-11-17. This verifier enforces the
contract's integrity: all six directives present, required fields
non-empty, a documented discrepancy wherever a claimed title is not a
verified exact paper, arXiv-shaped identifiers, and authority flags
that can never turn a literature review into permission or reproduced
results. It verifies the RECORD, not the papers' claims — every result
in the audit is labeled paper_reported.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any, Mapping


ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "audit/rsi_research_v1.json"
PROTOCOL = "rsi-research-v1"
DIRECTIVES = ("A", "B", "C", "D", "E", "F")
VERIFICATION_VOCAB = {
    "verified_exact", "verified_nearest_substitute",
    "misattributed_title", "not_found",
}
PRIORITY_VOCAB = {
    "first", "registry-now", "adopt-loop-shape-now",
    "principles-into-AEAN-LEARN-spec; no training",
    "workflow-search-after-rhi-001; distillation-deferred",
    "registry-now; co-evolution-deferred",
    "adopt-loop-shape-now; neural-wm-deferred-behind-evidence-gate",
}
RESULTS_STATUS = {"paper_reported", "reproduced", "not_run"}
COMPLEXITY_PREFIXES = ("low", "low-medium", "medium", "high",
                       "infeasible")
REQUIRED_PAPER_FIELDS = (
    "directive", "claimed_title", "verification", "actual_title",
    "authors", "publication_date", "paper_url", "code_url",
    "core_algorithm", "training_requirements",
    "inference_requirements", "reported_results",
    "reproducibility_limitations", "applicability_qwen35_2b",
    "applicability_entrepreneurship", "integration_complexity",
    "security_implications", "expected_resource_cost",
    "recommended_priority", "results_status",
)
AUTHORITY_FLAGS = (
    "external_actions_authorized", "new_spending_authorized",
    "paper_results_treated_as_reproduced", "training_authorized",
    "any_paper_claims_entrepreneurial_competence",
)
_ARXIV_RE = re.compile(r"^https://arxiv\.org/abs/\d{4}\.\d{4,5}$")
_DATE_RE = re.compile(r"^20\d{2}-\d{2}-\d{2}$")


def _nonempty(value: Any) -> bool:
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, dict)):
        return bool(value)
    return value is not None


def validate_contract(data: Any) -> dict:
    errors: list[str] = []
    if not isinstance(data, Mapping):
        return {"protocol_id": PROTOCOL, "valid": False,
                "errors": ["contract_not_a_mapping"]}
    if data.get("contract") != PROTOCOL:
        errors.append("contract_id_mismatch")

    papers = data.get("papers")
    if not isinstance(papers, list):
        errors.append("papers_missing")
        papers = []
    seen: set[str] = set()
    for i, paper in enumerate(papers):
        where = f"papers[{i}]"
        if not isinstance(paper, Mapping):
            errors.append(f"{where}:not_a_mapping")
            continue
        for field in REQUIRED_PAPER_FIELDS:
            if not _nonempty(paper.get(field)):
                errors.append(f"{where}:missing_or_empty:{field}")
        directive = paper.get("directive")
        if directive in seen:
            errors.append(f"{where}:duplicate_directive:{directive}")
        seen.add(directive)
        verification = paper.get("verification")
        if verification not in VERIFICATION_VOCAB:
            errors.append(f"{where}:bad_verification:{verification!r}")
        url = paper.get("paper_url")
        if isinstance(url, str) and url and not _ARXIV_RE.match(url):
            errors.append(f"{where}:paper_url_not_arxiv:{url}")
        date = paper.get("publication_date")
        if isinstance(date, str) and not _DATE_RE.match(date):
            errors.append(f"{where}:bad_date:{date}")
        priority = paper.get("recommended_priority")
        if priority not in PRIORITY_VOCAB:
            errors.append(f"{where}:bad_priority:{priority!r}")
        complexity = paper.get("integration_complexity")
        if isinstance(complexity, str) and not any(
                complexity.startswith(p)
                for p in COMPLEXITY_PREFIXES):
            errors.append(f"{where}:bad_complexity:{complexity!r}")
        if paper.get("results_status") not in RESULTS_STATUS:
            errors.append(f"{where}:bad_results_status:"
                          f"{paper.get('results_status')!r}")
        elif paper.get("results_status") == "reproduced":
            errors.append(f"{where}:reproduction_not_performed")
        for j, res in enumerate(paper.get("reported_results") or []):
            if isinstance(res, str) and "paper_reported" not in res:
                errors.append(f"{where}:reported_results[{j}]"
                              "_unlabeled")
    missing = set(DIRECTIVES) - seen
    if missing:
        errors.append(f"missing_directives:{sorted(missing)}")

    # Any directive not verified_exact MUST carry a discrepancy record.
    discrepancies = data.get("discrepancies")
    if not isinstance(discrepancies, list):
        discrepancies = []
        errors.append("discrepancies_missing")
    disc_dirs = {d.get("directive") for d in discrepancies
                 if isinstance(d, Mapping)}
    for paper in papers:
        if not isinstance(paper, Mapping):
            continue
        if paper.get("verification") != "verified_exact":
            if paper.get("directive") not in disc_dirs:
                errors.append(
                    f"unverified_directive_without_discrepancy:"
                    f"{paper.get('directive')}")
    for d in discrepancies:
        if not isinstance(d, Mapping):
            continue
        if not _nonempty(d.get("nearest_authentic_source")) and \
                d.get("finding") != "not_found":
            errors.append(
                f"discrepancy_{d.get('directive')}:"
                "missing_nearest_source")

    synth = data.get("synthesis")
    if not isinstance(synth, Mapping):
        errors.append("synthesis_missing")
    else:
        for key in ("adopt_now", "deferred", "verdict"):
            if not _nonempty(synth.get(key)):
                errors.append(f"synthesis_missing:{key}")

    authority = data.get("authority")
    if not isinstance(authority, Mapping):
        errors.append("authority block is missing")
        authority = {}
    for flag in AUTHORITY_FLAGS:
        if authority.get(flag) is not False:
            errors.append(f"authority cannot grant {flag}")

    return {
        "protocol_id": PROTOCOL,
        "valid": not errors,
        "errors": errors,
        "paper_count": len(papers),
        "verified_exact_count": sum(
            1 for p in papers if isinstance(p, Mapping)
            and p.get("verification") == "verified_exact"),
        "discrepancy_count": len(discrepancies),
        "paper_results_treated_as_reproduced": False,
        "training_authorized": False,
        "external_actions_authorized": False,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("verify", "show"))
    parser.add_argument("--contract", type=Path, default=DEFAULT)
    args = parser.parse_args(argv)
    data = json.loads(args.contract.read_text(encoding="utf-8"))
    result = validate_contract(data)
    print(json.dumps(data if args.command == "show" else result,
                     indent=2, sort_keys=True))
    return 0 if args.command == "show" or result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
