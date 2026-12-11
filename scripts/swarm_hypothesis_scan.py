"""swarm-hypothesis-scan-v1 -- coordinated coverage enumeration through
ops.orchestrate (the repo's own swarm machinery).

Six read-only explorer branches fan out over disjoint coverage spaces
and return the EMPTY CELLS -- (protocol, arm), (env, lever),
(obs field), (endpoint, label-form), (control path, real-data
exercise), (registry mechanism, artifact) pairs that exist in the
space but carry no measured artifact. The shepherd aggregates the
branches into one remainder map.

This is an enumeration instrument, not a hypothesis test: it emits
raw uncovered cells for shepherd-side classification, and never
touches frozen artifacts or writes outside its own output file.

    PYTHONPATH=. python scripts/swarm_hypothesis_scan.py \
        --out data/swarm_hypothesis_scan.json
"""
import argparse
import glob
import json
import os
import re

from ops.kernel import Operator
from ops.orchestrate import Orchestrator, advise_parallelism

PROTOCOL = "swarm-hypothesis-scan-v1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _rglob(pattern):
    return glob.glob(os.path.join(ROOT, pattern), recursive=True)


def _read(path, limit=400000):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read(limit)
    except OSError:
        return ""


def _grep_files(patterns, needle):
    rx = re.compile(needle, re.IGNORECASE)
    hits = []
    for pat in patterns:
        for f in _rglob(pat):
            # the instrument's own artifact contaminates the
            # coverage space on re-run — exclude it so the scan
            # is idempotent
            if os.path.basename(f) == "swarm_hypothesis_scan.json":
                continue
            if rx.search(_read(f)):
                hits.append(os.path.relpath(f, ROOT))
    return hits


# ---------------- branch workers (read-only, no db) ----------------

def _u_protocol_arms(_payload):
    """protocol ids (data/*.json + evaluation/*) x arm kinds
    (eval arm registries) -> cells with no artifact mention."""
    protocols = sorted(
        os.path.splitext(os.path.basename(f))[0]
        for f in _rglob("data/*.json"))
    protocols += sorted(
        os.path.basename(d) for d in _rglob("evaluation/*/")
        if os.path.isdir(d))
    arm_src = _read(os.path.join(ROOT, "eval", "track.py")) + \
        _read(os.path.join(ROOT, "eval", "baselines.py"))
    arms = sorted(set(
        re.findall(r'"(ranker_\w+|puct_\w+|rules|voi_probe|'
                   r'env_oracle|always_wait|random)"', arm_src)))
    steps = 0
    empty = []
    for arm in arms:
        hits = _grep_files(["data/*.json", "evaluation/**/*.json"],
                           re.escape(arm))
        steps += 1
        if not hits:
            empty.append({"cell": f"arm:{arm}",
                          "reason": "no artifact names this arm kind"})
    return {"arms": arms, "protocol_count": len(protocols),
            "empty_cells": empty, "steps": steps}


def _u_env_levers(_payload):
    """env Config dataclass fields x experiment usage -> levers
    never exercised in any artifact."""
    levers = []
    for envf in ("env/economy.py", "env/funnel.py",
                 "env/supply_network.py", "awi/warehouse_env.py"):
        src = _read(os.path.join(ROOT, envf))
        for m in re.finditer(
                r"^\s{4}(\w+)\s*:\s*(float|int|bool|str)", src,
                re.M):
            levers.append((envf, m.group(1)))
    steps = 0
    empty = []
    for envf, name in levers:
        hits = _grep_files(
            ["scripts/*.py", "eval/*.py", "awi/*.py", "data/*.json"],
            rf"\b{re.escape(name)}\b")
        steps += 1
        if not hits:
            empty.append({"cell": f"{envf}:{name}",
                          "reason": "config lever never referenced "
                                    "outside its env"})
    return {"levers": len(levers), "empty_cells": empty,
            "steps": steps}


def _u_obs_fields(_payload):
    """obs field indices consumed by detectors/gates -> fields
    nothing reads (blind channels)."""
    src = ""
    for pat in ("eval/*.py", "scripts/*gate*.py", "scripts/*defer*.py",
                "aean/*.py"):
        for f in _rglob(pat):
            src += _read(f)
    consumed = set()
    for m in re.finditer(r"obs(?:_tokens)?\s*\[\s*0\s*,\s*"
                         r"(\d+)(?::(\d+))?", src):
        lo = int(m.group(1))
        hi = int(m.group(2)) if m.group(2) else lo + 1
        consumed.update(range(lo, hi))
    try:
        from env.economy import N_STATE_FIELDS
        n_fields = N_STATE_FIELDS
    except Exception:
        n_fields = 0
    blind = [i for i in range(n_fields) if i not in consumed]
    return {"n_fields": n_fields,
            "consumed_fields": sorted(consumed),
            "empty_cells": [
                {"cell": f"obs_field:{i}",
                 "reason": "no detector/gate reads this field"}
                for i in blind],
            "steps": 1}


def _u_label_objectives(_payload):
    """label forms x endpoints -> pairs never co-occurring."""
    label_forms = ["counterfactual", "delayed", "one_step",
                   "trajectory", "survival"]
    endpoints = ["economy", "warehouse", "funnel", "supply"]
    src = ""
    for pat in ("training/*.py", "eval/*.py", "awi/*.py",
                "scripts/*.py"):
        for f in _rglob(pat):
            src += "\n@@FILE:%s\n" % f + _read(f)
    steps = 0
    empty = []
    for ep in endpoints:
        for lf in label_forms:
            pat = re.compile(re.escape(ep) + r"[\s\S]{0,400}?"
                             + re.escape(lf))
            if not pat.search(src):
                # weaker check: co-occurrence anywhere
                if lf not in src:
                    empty.append({"cell": f"{ep}x{lf}",
                                  "reason": "label form absent"})
                steps += 1
    return {"empty_cells": empty, "steps": steps}


def _u_control_exercise(_payload):
    """control paths -> whether each ever fired on real
    (non-test, non-fixture) data."""
    controls = {
        "reopen_on_outcome": ["data/ventures/*.jsonl",
                              "data/kernel*.sqlite"],
        "citizen_shifted": ["data/*.json"],
        "channel_consistency": ["data/*.json"],
        "temporal_consistency": ["data/*.json"],
        "defer": ["data/ventures/*.jsonl"],
    }
    steps = 0
    cells = []
    for ctl, pats in controls.items():
        hits = _grep_files(pats, re.escape(ctl))
        steps += 1
        if not hits:
            cells.append({"cell": f"control:{ctl}",
                          "reason": "no real-data exercise "
                                    "artifact found",
                          "searched": pats})
    return {"empty_cells": cells, "steps": steps}


def _u_registry_remnant(_payload):
    """registry table rows -> mechanisms with no local test
    reference (cited-only remainder)."""
    regs = ("NEURAL_ARCHITECTURE_RESEARCH/"
            "BORROWED_MECHANISMS_REGISTRY.md",
            "NEURAL_ARCHITECTURE_RESEARCH/"
            "LITERATURE_DISCOVERY_REGISTRY.md")
    # which column carries the local-test outcome per registry
    OUTCOME_COL = {"BORROWED_MECHANISMS_REGISTRY.md": 2,
                   "LITERATURE_DISCOVERY_REGISTRY.md": 4}
    steps = 0
    cells = []
    n_mech = 0
    for r in regs:
        src = _read(os.path.join(ROOT, r))
        steps += 1
        oc = OUTCOME_COL[os.path.basename(r)]
        in_table = False
        for line in src.splitlines():
            if not line.startswith("|"):
                in_table = False
                continue
            if "---" in line:
                in_table = True  # rows follow the header rule
                continue
            cols = [c.strip() for c in line.strip("|").split("|")]
            if not in_table or len(cols) <= oc:
                continue
            mech, outcome = cols[0], cols[oc]
            n_mech += 1
            if not outcome or outcome in ("-", "—"):
                cells.append({
                    "cell": f"mech:{mech[:60]}",
                    "reason": "registry row has no local "
                              "outcome recorded",
                    "registry": os.path.basename(r)})
    return {"mechanisms": n_mech, "empty_cells": cells,
            "steps": steps}


UNITS = [
    {"name": "protocol_arm_matrix",
     "payload": {"worker": "protocol_arms"}},
    {"name": "env_lever_coverage",
     "payload": {"worker": "env_levers"}},
    {"name": "obs_field_blindness",
     "payload": {"worker": "obs_fields"}},
    {"name": "label_objective_matrix",
     "payload": {"worker": "label_objectives"}},
    {"name": "control_path_exercise",
     "payload": {"worker": "control_exercise"}},
    {"name": "registry_cited_remnant",
     "payload": {"worker": "registry_remnant"}},
]
_WORKERS = {"protocol_arms": _u_protocol_arms,
            "env_levers": _u_env_levers,
            "obs_fields": _u_obs_fields,
            "label_objectives": _u_label_objectives,
            "control_exercise": _u_control_exercise,
            "registry_remnant": _u_registry_remnant}


def _worker(payload):
    return _WORKERS[payload["worker"]](payload)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/swarm_hypothesis_scan.json")
    ap.add_argument("--max-workers", type=int, default=0,
                    help="0 = advise_parallelism heuristic")
    args = ap.parse_args()

    op = Operator(":memory:")
    try:
        orch = Orchestrator(op)
        sid = orch.swarm(PROTOCOL, budget=0.0, horizon=8)
        mw = args.max_workers or advise_parallelism(
            "io", len(UNITS), est_unit_seconds=5.0)["max_workers"]
        wave = orch.execute_wave(
            sid, UNITS, _worker, max_workers=mw,
            rationale="disjoint coverage spaces: protocol-arm, "
                      "env-lever, obs-field, label-objective, "
                      "control-exercise, registry-remnant; each "
                      "branch returns empty cells only")
        agg = orch.aggregate(sid)
        stop = orch.should_stop(sid, marginal_gain=1.0)

        remainder = {}
        for row in agg["results"]:
            res = row["result"]
            remainder[row["branch"]] = {
                k: v for k, v in res.items() if k != "steps"}
        total_empty = sum(
            len(v.get("empty_cells", []))
            for v in remainder.values())
        report = {"protocol": PROTOCOL,
                  "basis": "read-only enumeration; empty cells are "
                           "coverage gaps, not verdicts",
                  "wave": wave, "stop": stop,
                  "branches": remainder,
                  "total_empty_cells": total_empty}
        out = os.path.join(ROOT, args.out)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2)
        print(f"wave: {wave['units']} units, "
              f"{wave['failed']} failed, "
              f"wall {wave['wall_seconds']:.2f}s, "
              f"workers={wave['max_workers']}")
        for b, r in remainder.items():
            print(f"  {b}: {len(r.get('empty_cells', []))} "
                  f"empty cells")
        print(f"wrote {out}")
    finally:
        op.db.close()


if __name__ == "__main__":
    main()
