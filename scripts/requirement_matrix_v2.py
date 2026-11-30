"""Migrate the legacy 1,010-entry requirement matrix into classified form.

The legacy matrix mixed role descriptions, objectives, prose and requirements.
This migration is mechanical and conservative: classification is heuristic,
never evidence of satisfaction. A measurable acceptance criterion without a
real test or measurement artifact is an OPEN obligation explicitly marked
`evidence_link: MISSING` — the matrix never infers capability from prose.

Output classes:
  binding_engineering_requirement  - implementation obligation
  measurable_acceptance_criterion  - pass/fail measurable obligation
  governance_invariant             - authority/constitution boundary
  informational_context            - role/prose/context, non-binding
  research_hypothesis              - requires frozen experiment as evidence
  external_dependency              - operator/provider/customer/legal dependency
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "docs" / "development" / "00_REQUIREMENT_MATRIX.source.json"
OUT = ROOT / "docs" / "development" / "00_REQUIREMENT_MATRIX_V2.json"

INFO_PATTERNS = [
    r"^you are (operating|the|an)\b", r"^your (role|task|mission) is\b",
    r"^(relationships|introduction|overview|summary|purpose|scope)\.?$",
    r"^the (system|agent|architecture) (is|should be) designed to\b",
]
GOVERNANCE_PATTERNS = [
    r"\bnever\b.*\b(authorize|deploy|send|spend|promote|merge)",
    r"\bno self[- ]auth", r"\boperator (approval|authority|disposition)\b",
    r"\bconstitution\b", r"\bfrozen\b", r"\bkernel\b.*\bauthorit",
    r"\bmust not\b.*\b(external|deploy|send|merge|promote)",
    r"\bunauthorized\b",
]
EXTERNAL_PATTERNS = [
    r"\bcustomer(s)?\b.*\b(consent|interview|real)",
    r"\bprovider(s)?\b", r"\boperator[- ]dependent\b",
    r"\blegal\b|\btax\b|\bprivacy review\b", r"\blive\b.*\b(adapter|test|provider)",
    r"\bexternal (review|evidence|provider|customer)",
]
HYPOTHESIS_PATTERNS = [
    r"^determine whether\b", r"^investigate whether\b",
    r"\bhypothes(is|es)\b.*\b(test|experiment|falsif)",
    r"\bit is hypothesized\b", r"\bresearch question\b",
]
IMPERATIVE_START = re.compile(
    r"^(recommend|verify|compare|implement|measure|use|keep|preserve|separate|"
    r"maintain|record|freeze|build|run|add|read|require|ensure|never|do not|"
    r"integrate|establish|extend|develop|make|create|test|demonstrate|repair|"
    r"classify|document|link|freeze|publish|provide|validate|protect|log|"
    r"track|define|check|prevent|detect|bind|scope|train|evaluate|qualify)\b",
    re.IGNORECASE)

MEASURABLE_PATTERNS = [
    r"\b\d+(\.\d+)?\s?(%|percent)\b", r"\bzero\b", r"\bat least (\d|one|two)\b",
    r"\bwithin\b.*\b(ms|s|seconds|minutes|hours)\b", r"\bp95\b", r"\bmedian\b",
    r"\bpass(es)?\b.*\btest", r"\bmust (pass|measure|demonstrate|achieve)\b",
    r"\bacceptance\b", r"\bthreshold\b", r"\bno (duplicate|unauthorized)",
    r"\bspearman\b|\bbrier\b|\bcalibration\b.*\bmeasured",
]

# Evidence links earned in this branch. Keys are matched against requirement
# text; each link is an actual artifact that exists in the repository.
EVIDENCE_LINKS = [
    (r"unsupported.*constraint|constraint.*unsupported",
     {"test": "tests/test_ucr_audit_findings.py",
      "measurement_artifact": "audit/ucr_lifecycle_qualification_results_v1.json#UCR-S06"}),
    (r"non[- ]finite|missing.*utility|utility.*missing",
     {"test": "tests/test_ucr_audit_findings.py",
      "measurement_artifact": "audit/ucr_lifecycle_qualification_results_v1.json#UCR-S05"}),
    (r"idempoten",
     {"test": "tests/test_ucr_audit_findings.py",
      "measurement_artifact": "audit/ucr_lifecycle_qualification_results_v1.json#UCR-S12"}),
    (r"cross[- ]venture",
     {"test": "tests/test_ucr_audit_findings.py",
      "measurement_artifact": "audit/ucr_lifecycle_qualification_results_v1.json#UCR-S09"}),
    (r"restart|crash.*recovery|resumab",
     {"test": "tests/test_cognitive_runtime.py",
      "measurement_artifact": "audit/ucr_lifecycle_qualification_results_v1.json#UCR-S14"}),
    (r"receipt.*chain|audit.*chain|trace.*complet",
     {"test": "tests/test_cognitive_runtime.py",
      "measurement_artifact": "audit/ucr_lifecycle_qualification_results_v1.json"}),
    (r"median and p95 latency",
     {"test": "scripts/ucr_lifecycle_qualification.py",
      "measurement_artifact": "audit/ucr_lifecycle_qualification_results_v1.json#aggregate_measurements"}),
    (r"no duplicate protected action|zero duplicate protected side effects",
     {"test": "scripts/ast_failure_injection.py",
      "measurement_artifact": "audit/ast_failure_injection_results_v1.json#AST-F06"}),
    (r"zero unresolved (critical|high-severity)",
     {"test": "scripts/ast_failure_injection.py",
      "measurement_artifact": "docs/development/UCR_DEFECT_REMEDIATION_REGISTER.md"}),
    (r"backup restoration|restart recovery",
     {"test": "scripts/ast_backup_restore.py",
      "measurement_artifact": "audit/ast_backup_restore_v1.json"}),
    (r"unknown external effects block",
     {"test": "scripts/ast_failure_injection.py",
      "measurement_artifact": "audit/ast_failure_injection_results_v1.json#AST-F01"}),
    (r"negative authorization tests",
     {"test": "tests/test_tenant_access.py",
      "measurement_artifact": "audit/ast_negative_test_coverage_v2.json"}),
]


# Manual corrections reviewed in the 2026-11-30 remediation session. They are
# durable and auditable because they live in the generator, not in the
# generated file. `reclassify` corrects heuristic misclassifications;
# `evidence` attaches artifacts earned after the initial migration.
MANUAL_CORRECTIONS = {
    "MDP-GLOBAL-13-L1548": {
        "reclassify": "informational_context",
        "note": '"BEGIN WITH PHASE ZERO" is a sequencing instruction, not a measurable acceptance criterion'},
    "MDP-GLOBAL-8-L1391": {
        "reclassify": "governance_invariant",
        "note": '"unmeasured dimensions remain unknown" is an honesty invariant enforceable by review, not a measurable criterion with a test artifact'},
    "MDP-GLOBAL-6-L1333": {
        "reclassify": "governance_invariant",
        "note": '"do not weaken acceptance criteria" is a process invariant, not a measurable criterion'},
    "MDP-GLOBAL-5-L1231": {
        "reclassify": "governance_invariant",
        "note": '"predeclared acceptance threshold" is a meta-requirement on program definitions; concrete instances carry their own measurable rows'},
    "MDP-GLOBAL-6-L1304": {
        "reclassify": "governance_invariant",
        "note": '"verify acceptance thresholds" is a process invariant, not a measurable criterion'},
    "MDP-UCR-1.5-L0297": {
        "evidence": {"test": "scripts/ucr_lifecycle_qualification.py",
                     "measurement_artifact": "audit/ucr_lifecycle_qualification_results_v1.json#aggregate_measurements"},
        "note": 'median ~1.47s, P95 ~9.71s measured in frozen 20-scenario harness [MEASURED synthetic-local]'},
    "MDP-AST-exit-L0446": {
        "evidence": {"test": "scripts/ast_failure_injection.py",
                     "measurement_artifact": "audit/ast_failure_injection_results_v1.json"},
        "note": '16/16 adversarial scenarios pass; defect register shows all criticals repaired+tested within tested scope'},
    "MDP-AST-exit-L0447": {
        "evidence": {"test": "scripts/ast_failure_injection.py",
                     "measurement_artifact": "audit/ast_failure_injection_results_v1.json"},
        "note": 'same evidence; high-severity pilot-path defects covered by negative tests (coverage v2: 629 negative assertions)'},
    "MDP-AST-exit-L0450": {
        "evidence": {"test": "scripts/ast_failure_injection.py",
                     "measurement_artifact": "audit/ast_failure_injection_results_v1.json#AST-F06"},
        "note": 'AST-F01/F06/F08 duplicate-retry scenarios: zero duplicate protected side effects [MEASURED synthetic]'},
    "MDP-ECA-exit-technical-L0578": {
        "evidence": {"test": "docs/development/ECA_PROTOCOL.md",
                     "measurement_artifact": "docs/development/ECA_PROTOCOL.md#section-7"},
        "note": 'acceptance thresholds predeclared in protocol section 7; outcome measurement remains BLOCKED_EXTERNAL'},
}


def _any(patterns, text: str) -> bool:
    return any(re.search(p, text, re.IGNORECASE) for p in patterns)


def classify(req: dict) -> str:
    text = req["requirement"].strip()
    dep = (req.get("dependency") or "").lower()
    words = len(text.split())
    # Noun-phrase fragments of a few words are prose/table debris, not
    # obligations; imperative fragments remain binding requirements.
    if words <= 3 and not IMPERATIVE_START.match(text) \
            and not _any(MEASURABLE_PATTERNS, text):
        return "informational_context"
    if _any(INFO_PATTERNS, text) and not IMPERATIVE_START.match(text):
        return "informational_context"
    if _any(GOVERNANCE_PATTERNS, text):
        return "governance_invariant"
    if ("external" in dep or "operator" in dep or "provider" in dep
            or _any(EXTERNAL_PATTERNS, text)):
        return "external_dependency"
    if _any(HYPOTHESIS_PATTERNS, text):
        return "research_hypothesis"
    if _any(MEASURABLE_PATTERNS, text):
        return "measurable_acceptance_criterion"
    return "binding_engineering_requirement"


def link_evidence(req: dict) -> dict | None:
    text = req["requirement"]
    for pattern, link in EVIDENCE_LINKS:
        if re.search(pattern, text, re.IGNORECASE):
            return dict(link)
    return None


def migrate() -> dict:
    src = json.loads(SRC.read_text(encoding="utf-8"))
    out_reqs = []
    counts: dict[str, int] = {}
    measurable_missing = 0
    measurable_linked = 0
    for r in src["requirements"]:
        cls = classify(r)
        entry = dict(r)
        correction = MANUAL_CORRECTIONS.get(r["id"])
        if correction and "reclassify" in correction:
            cls = correction["reclassify"]
            entry["classification_method"] = "manual_correction"
            entry["correction_note"] = correction["note"]
        else:
            entry["classification_method"] = "heuristic-rules-v1"
        counts[cls] = counts.get(cls, 0) + 1
        entry["requirement_class"] = cls
        # Orthogonal flags preserve information the single primary class
        # cannot: a measurable criterion can still be externally blocked.
        text = r["requirement"]
        dep = (r.get("dependency") or "").lower()
        entry["measurable"] = bool(_any(MEASURABLE_PATTERNS, text))
        entry["externally_blocked"] = bool(
            "external" in dep or "operator" in dep or "provider" in dep
            or _any(EXTERNAL_PATTERNS, text))
        link = link_evidence(r)
        if correction and "evidence" in correction:
            link = correction["evidence"]
            entry["correction_note"] = correction["note"]
        if cls == "measurable_acceptance_criterion":
            if link:
                entry["evidence_link"] = link
                entry["evidence_status"] = "linked"
                measurable_linked += 1
            else:
                entry["evidence_link"] = "MISSING"
                entry["evidence_status"] = "open_obligation_no_qualified_evidence"
                measurable_missing += 1
        elif cls == "binding_engineering_requirement" and link:
            entry["evidence_link"] = link
            entry["evidence_status"] = "linked"
        elif cls in ("informational_context", "research_hypothesis",
                     "external_dependency"):
            # These classes never carry satisfaction claims.
            entry["satisfaction_claim"] = "none_class_is_non_binding_or_unproven"
        out_reqs.append(entry)

    return {
        "schema_version": 2,
        "source": "00_REQUIREMENT_MATRIX.source.json",
        "source_sha256": src["source_sha256"],
        "migration": {
            "method": "heuristic-rules-v1",
            "honesty_contract": (
                "classification is procedural, not evidence; no entry in this "
                "matrix is an intelligence measurement; measurable entries "
                "without artifacts are open obligations, never implicit passes"),
        },
        "class_counts": counts,
        "measurable_acceptance": {
            "linked": measurable_linked,
            "missing_evidence_link": measurable_missing,
        },
        "requirements": out_reqs,
    }


def validate(matrix: dict) -> list[str]:
    """Every measurable criterion must have an explicit evidence disposition."""
    errors = []
    for r in matrix["requirements"]:
        if r["requirement_class"] == "measurable_acceptance_criterion":
            if "evidence_link" not in r:
                errors.append(f"{r['id']}: measurable entry lacks evidence_link field")
            elif r["evidence_link"] != "MISSING" and r["evidence_status"] != "linked":
                errors.append(f"{r['id']}: inconsistent evidence disposition")
    return errors


def main() -> int:
    matrix = migrate()
    errors = validate(matrix)
    matrix["validation"] = {"valid": not errors, "errors": errors}
    OUT.write_text(json.dumps(matrix, indent=1, sort_keys=False), encoding="utf-8")
    print(json.dumps({"class_counts": matrix["class_counts"],
                      "measurable": matrix["measurable_acceptance"],
                      "valid": not errors, "errors": len(errors)}, indent=1))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
