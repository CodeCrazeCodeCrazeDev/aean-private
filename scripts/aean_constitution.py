"""aean-constitution-v1 -- architecture, evidence and control review gates.

Machine record: audit/aean_constitution_v1.json. Docs: docs/AEAN_CONSTITUTION.md,
docs/AEAN_DEVELOPMENT_PROTOCOL.md. Stdlib only; grants no authority.

  verify                    contract integrity, maturity evidence rules, pins
  check-diff --base REF     tests-with-source, ADR-with-protected-change,
                            ADR-with-promotion, against a git base
  hashes                    print current sha256 of protected paths (re-pin aid)
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTRACT_REL = "audit/aean_constitution_v1.json"
PROTOCOL_ID = "aean-constitution-v1"
MATURITY = ("PROPOSED", "RESEARCHING", "EXPERIMENTAL", "IMPLEMENTED",
            "VALIDATED", "PRODUCTION-ELIGIBLE", "DEPRECATED", "REJECTED")
RANK = {"PROPOSED": 0, "RESEARCHING": 1, "EXPERIMENTAL": 2,
        "IMPLEMENTED": 3, "VALIDATED": 4, "PRODUCTION-ELIGIBLE": 5}
DOMAINS = tuple("D-" + r for r in
                "I II III IV V VI VII VIII IX X XI XII".split())
SOURCE_DIRS = ("aean/", "belief/", "env/", "eval/", "ops/", "training/",
               "awi/", "cockpit/", "scripts/")
ADR_DOC = "docs/AEAN_ARCHITECTURAL_DECISIONS.md"
REGISTRY_DOC = "docs/AEAN_CAPABILITY_REGISTRY.md"
GAP_DOC = "docs/AEAN_ALIGNMENT_AUDIT_V1.md"
ADR_FIELDS = ("title", "problem", "alternatives", "selected", "evidence",
              "rejected", "risks", "reversal_criteria")
MEASURED_PREFIXES = ("evaluation/", "audit/")
# evaluation/ and audit/ hold synthetic receipts; only venture records are real.
REAL_EVIDENCE_PREFIX = "data/ventures/"
PRIORITIES = ("P0", "P1", "P2", "P3")
ARMS = ("deterministic_baseline", "conventional_optimization",
        "ai_assisted_design")
SHARED = ("same_constraints", "same_information",
          "same_simulator_call_budget", "same_cost_accounting",
          "same_scenarios")
REQUIRED_METRICS = ("total_surplus", "participant_profit_delta",
                    "insolvencies", "unmet_demand_fraction",
                    "resource_utilization", "fill_rate_under_disruption",
                    "constraint_violations", "compute_seconds",
                    "heldout_generalization")
_ROW = re.compile(r"^\|\s*(C\d+)\s*\|\s*(D-[IVX]+)\s*\|[^|]*\|\s*([A-Z-]+)\s*\|",
                  re.M)


def sha256_file(path: Path) -> str:
    """Line-ending-normalized digest, so autocrlf checkouts match LF pins."""
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def load_contract(root: Path = ROOT) -> dict:
    return json.loads((root / CONTRACT_REL).read_text(encoding="utf-8"))


def _read(root: Path, rel: str) -> str | None:
    p = root / rel
    return p.read_text(encoding="utf-8") if p.is_file() else None


def _check_capability(c: dict, adr_ids: set, root: Path, errors: list):
    cid = c.get("id", "?")
    m = c.get("maturity")
    if m not in MATURITY:
        errors.append(f"{cid}: unknown maturity {m!r}")
        return
    if c.get("domain") not in DOMAINS:
        errors.append(f"{cid}: unknown domain {c.get('domain')!r}")
    if not c.get("missing"):
        errors.append(f"{cid}: missing-proof statement required")
    for key in ("code", "tests", "artifacts", "docs"):
        for rel in c.get(key) or []:
            if not (root / rel).exists():
                errors.append(f"{cid}: evidence path missing: {rel}")
    code, tests = c.get("code") or [], c.get("tests") or []
    arts, docs = c.get("artifacts") or [], c.get("docs") or []
    adr = c.get("adr")
    if adr is not None and adr not in adr_ids:
        errors.append(f"{cid}: unknown adr {adr}")
    if m in ("PROPOSED", "RESEARCHING") and not (docs or arts):
        errors.append(f"{cid}: {m} needs a doc reference")
    if m in ("EXPERIMENTAL", "IMPLEMENTED", "VALIDATED",
             "PRODUCTION-ELIGIBLE") and not (code and tests):
        errors.append(f"{cid}: {m} needs code and test paths")
    if m in ("VALIDATED", "PRODUCTION-ELIGIBLE"):
        if not any(a.startswith(MEASURED_PREFIXES)
                   and re.search(r"(results|receipt)[^/]*\.json$", a)
                   for a in arts):
            errors.append(f"{cid}: {m} needs a measured artifact (results*/"
                          "receipt* .json) under evaluation/ or audit/")
        if not c.get("scope"):
            errors.append(f"{cid}: {m} needs a declared scope")
        if adr not in adr_ids:
            errors.append(f"{cid}: {m} needs an ADR")
    if m == "PRODUCTION-ELIGIBLE":
        errors.append(f"{cid}: PRODUCTION-ELIGIBLE refused: no operator "
                      "authorization receipt (production_eligible_authorized)")
    if m in ("DEPRECATED", "REJECTED") and (not (docs or arts)
                                            or adr not in adr_ids):
        errors.append(f"{cid}: {m} needs a doc/artifact and an ADR")
    rwe = c.get("real_world_evidence")
    if rwe != "none" and not (isinstance(rwe, str)
                              and rwe.startswith(REAL_EVIDENCE_PREFIX)
                              and (root / rwe).is_file()):
        errors.append(f"{cid}: real_world_evidence must be 'none' or an "
                      f"existing venture record under {REAL_EVIDENCE_PREFIX}")


def _check_experiment(e: dict, errors: list):
    if not isinstance(e, dict):
        errors.append("reference_experiment missing")
        return
    status = e.get("status")
    if status not in ("preregistered_not_run", "run"):
        errors.append(f"experiment: bad status {status!r}")
    if status == "preregistered_not_run" and e.get("results") is not None:
        errors.append("experiment: results present while not run")
    if e.get("simulation_counts_as_real_outcome") is not False:
        errors.append("experiment: simulation must not count as real outcome")
    if tuple(e.get("arms") or ()) != ARMS:
        errors.append("experiment: arms must be " + ", ".join(ARMS))
    sc = e.get("shared_conditions") or {}
    for k in SHARED:
        if sc.get(k) is not True:
            errors.append(f"experiment: shared condition {k} must be true")
    missing = [m for m in REQUIRED_METRICS if m not in (e.get("metrics") or [])]
    if missing:
        errors.append(f"experiment: missing metrics {missing}")
    dev = set(e.get("dev_scenario_families") or [])
    held = set(e.get("heldout_scenario_families") or [])
    if len(held) < 3:
        errors.append("experiment: need >=3 held-out scenario families")
    if dev & held:
        errors.append(f"experiment: held-out families overlap dev {sorted(dev & held)}")
    if not isinstance(e.get("min_seeds"), int) or e["min_seeds"] < 4:
        errors.append("experiment: min_seeds must be >=4")
    acc = e.get("acceptance") or {}
    for k, v in acc.items():
        if k == "multiple_comparison":
            continue
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            errors.append(f"experiment: threshold {k} must be numeric")
    for k in ("min_relative_unmet_demand_reduction", "max_new_insolvencies",
              "max_median_participant_profit_loss",
              "max_hard_constraint_violations"):
        if k not in acc:
            errors.append(f"experiment: threshold {k} not predeclared")


def validate_contract(data: dict, root: Path = ROOT) -> dict:
    errors: list = []
    if data.get("protocol_id") != PROTOCOL_ID:
        errors.append("protocol_id mismatch")
    for k, v in (data.get("claims") or {}).items():
        if v is not False:
            errors.append(f"claim {k} must be false")
    if not data.get("claims"):
        errors.append("claims missing")
    for k, v in (data.get("authority") or {}).items():
        if v is not False:
            errors.append(f"authority {k} must be false")
    if not data.get("authority"):
        errors.append("authority missing")
    for d in data.get("required_documents") or []:
        text = _read(root, d["path"])
        if text is None:
            errors.append(f"required document missing: {d['path']}")
            continue
        for h in d.get("headings") or []:
            if h not in text:
                errors.append(f"{d['path']}: missing heading {h!r}")
    if not data.get("required_documents"):
        errors.append("required_documents missing")
    for a in data.get("agent_instructions") or []:
        text = _read(root, a["path"])
        if text is None:
            errors.append(f"agent instructions missing: {a['path']}")
            continue
        for ref in a.get("must_reference") or []:
            if ref not in text:
                errors.append(f"{a['path']}: does not reference {ref}")
    if tuple(data.get("domains") or ()) != DOMAINS:
        errors.append("domains must be exactly D-I..D-XII")

    decisions = data.get("decisions") or []
    adr_ids = set()
    adr_text = _read(root, ADR_DOC) or ""
    for a in decisions:
        aid = a.get("id", "?")
        if not re.fullmatch(r"ADR-\d{3}", aid) or aid in adr_ids:
            errors.append(f"bad or duplicate ADR id {aid}")
        adr_ids.add(aid)
        for f in ADR_FIELDS:
            if not a.get(f):
                errors.append(f"{aid}: field {f} empty")
        if f"## {aid} " not in adr_text:
            errors.append(f"{aid}: not present in {ADR_DOC}")

    caps = data.get("capabilities") or []
    ids = [c.get("id") for c in caps]
    if len(ids) != len(set(ids)):
        errors.append("duplicate capability ids")
    for c in caps:
        _check_capability(c, adr_ids, root, errors)
    for d in DOMAINS:
        if not any(c.get("domain") == d for c in caps):
            errors.append(f"domain {d} has no capability row")
    reg = {m.group(1): (m.group(2), m.group(3))
           for m in _ROW.finditer(_read(root, REGISTRY_DOC) or "")}
    for c in caps:
        if reg.get(c.get("id")) != (c.get("domain"), c.get("maturity")):
            errors.append(f"{c.get('id')}: registry doc row disagrees with "
                          f"contract ({reg.get(c.get('id'))})")
    extra = set(reg) - set(ids)
    if extra:
        errors.append(f"registry doc has rows not in contract: {sorted(extra)}")

    gaps = data.get("gaps") or []
    gap_text = _read(root, GAP_DOC) or ""
    last = -1
    for g in gaps:
        gid = g.get("id", "?")
        pr = g.get("priority")
        if pr not in PRIORITIES:
            errors.append(f"{gid}: bad priority {pr!r}")
            continue
        if PRIORITIES.index(pr) < last:
            errors.append(f"{gid}: gap register not ordered by priority")
        last = PRIORITIES.index(pr)
        if g.get("domain") not in DOMAINS:
            errors.append(f"{gid}: bad domain")
        for b in g.get("blocks") or []:
            if b not in ids:
                errors.append(f"{gid}: blocks unknown capability {b}")
        if not g.get("next_evidence") or not g.get("evidence"):
            errors.append(f"{gid}: evidence and next_evidence required")
        if f"| {gid} |" not in gap_text:
            errors.append(f"{gid}: not present in {GAP_DOC}")

    _check_experiment(data.get("reference_experiment"), errors)

    pins = data.get("protected_paths") or {}
    if not pins:
        errors.append("protected_paths missing")
    for rel, digest in pins.items():
        p = root / rel
        if not p.is_file():
            errors.append(f"protected path missing: {rel}")
        elif sha256_file(p) != digest:
            errors.append(f"protected_path_drift: {rel} (add an ADR, then re-pin)")
    return {"protocol_id": PROTOCOL_ID, "valid": not errors, "errors": errors,
            "capabilities": len(caps), "decisions": len(decisions),
            "gaps": len(gaps), "protected_paths": len(pins)}


def evaluate_diff(changed: list, base: dict | None, head: dict) -> dict:
    changed = sorted(set(changed))
    errors: list = []
    src = [f for f in changed
           if f.startswith(SOURCE_DIRS) and f.endswith(".py")]
    tests = [f for f in changed if f.startswith("tests/")]
    if src and not tests:
        errors.append(f"source_changed_without_tests: {src}")
    adr_changed = ADR_DOC in changed
    pins_head = head.get("protected_paths") or {}
    pins_base = (base or {}).get("protected_paths") or {}
    touched = [f for f in changed if f in pins_head or f in pins_base]
    if (touched or (base is not None and pins_head != pins_base)) \
            and not adr_changed:
        errors.append(f"protected_change_without_adr: {touched or 'pins'}")
    base_caps = {c["id"]: c for c in (base or {}).get("capabilities") or []}
    promoted = []
    for c in head.get("capabilities") or []:
        new = RANK.get(c.get("maturity"), -1)
        old_c = base_caps.get(c["id"])
        old = RANK.get(old_c.get("maturity"), -1) if old_c else -1
        if base is not None and new > old and new >= RANK["EXPERIMENTAL"]:
            promoted.append(c["id"])
            if not adr_changed or not c.get("adr"):
                errors.append(f"promotion_without_adr: {c['id']} -> "
                              f"{c.get('maturity')}")
    return {"protocol_id": PROTOCOL_ID, "valid": not errors,
            "errors": errors, "changed": len(changed),
            "source_changed": src, "tests_changed": tests,
            "protected_touched": touched, "promoted": promoted}


def _git(root: Path, *args) -> str:
    return subprocess.run(["git", *args], cwd=root, check=True,
                          capture_output=True, text=True,
                          encoding="utf-8").stdout


def merge_base(base_ref: str, root: Path = ROOT) -> str:
    return _git(root, "merge-base", base_ref, "HEAD").strip()


def changed_files(base_ref: str, root: Path = ROOT) -> list:
    out = _git(root, "diff", "--name-only", merge_base(base_ref, root))
    out += _git(root, "ls-files", "--others", "--exclude-standard")
    return [l for l in out.splitlines() if l.strip()]


def base_contract(base_ref: str, root: Path = ROOT) -> dict | None:
    try:
        mb = merge_base(base_ref, root)
        return json.loads(_git(root, "show", f"{mb}:{CONTRACT_REL}"))
    except (subprocess.CalledProcessError, json.JSONDecodeError):
        return None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("verify")
    cd = sub.add_parser("check-diff")
    cd.add_argument("--base", default="origin/master")
    sub.add_parser("hashes")
    a = ap.parse_args(argv)
    if a.cmd == "verify":
        res = validate_contract(load_contract())
    elif a.cmd == "check-diff":
        res = evaluate_diff(changed_files(a.base), base_contract(a.base),
                            load_contract())
    else:
        res = {rel: sha256_file(ROOT / rel)
               for rel in load_contract()["protected_paths"]}
        print(json.dumps(res, indent=2))
        return 0
    print(json.dumps(res, indent=2))
    return 0 if res["valid"] else 1


if __name__ == "__main__":
    sys.exit(main())
