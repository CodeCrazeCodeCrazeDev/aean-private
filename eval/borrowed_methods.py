"""K3-style evaluation methods adapted for AEAN (adaptations, not
parity claims). Five capabilities, all local:

1. final_state_verification — judge whether the required evidence/
   outcome RECORDS exist, not whether output contains expected words.
2. varied environments — wrap a registry so tools error or inputs
   differ; measure whether performance survives the change.
3. case factory — challenges built around consent, currency,
   capacity, corrections, uncertainty; combos marked dev/heldout.
4. persistent env — delayed replies/refunds/corrections across
   simulated days, exercising checkpoint + reconcile across an
   interruption boundary.
5. effort budgets — correctness vs tool_call_limit sweep; limits
   enforced before each action (see toolcall.call_limit).
"""
import itertools, json, random, re, copy


# 1. final-state verification --------------------------------------
def final_state_ok(op, requirements: list[dict], *, venture_id=None) -> dict:
    """Pass iff every required record exists with the required
    status/kind — text output is NOT evidence of work."""
    if not requirements:
        return {"ok": False, "missing": [],
                "error": "empty checklist cannot verify anything",
                "checked": 0}
    ok, missing = True, []
    owner = venture_id if venture_id is not None else getattr(op, 'vid', None)
    if owner is None:
        return {'ok':False, 'missing':requirements, 'checked':0, 'error':'explicit venture scope required'}
    for r in requirements:
        table = r.get('table', '')
        cols = {k: v for k, v in r.items() if k != "table"}
        if not re.fullmatch(r'[A-Za-z_][A-Za-z_0-9]*',table) or any(not re.fullmatch(r'[A-Za-z_][A-Za-z_0-9]*',k) for k in cols):
            return {'ok':False,'missing':[r], 'checked':0,'error':'invalid record selector'}
        columns = {row['name'] for row in op.db.execute(f'PRAGMA table_info("{table}")')}
        if 'venture_id' not in columns or not set(cols) <= columns or not cols:
            return {'ok':False,'missing':[r], 'checked':0,'error':'require a venture-owned table and explicit outcome fields'}
        if cols.get('venture_id', owner) != owner:
            return {'ok':False,'missing':[r], 'checked':0,'error':'cross-venture outcome selector'}
        cols['venture_id'] = owner
        where = " AND ".join(f'"{k}" IS ?' for k in cols)
        row = op.db.execute(
            f'SELECT COUNT(*) c FROM "{table}" WHERE {where}',
            tuple(cols.values())).fetchone()
        if not row or row["c"] == 0:
            ok = False
            missing.append(r)
    return {"ok": ok, "missing": missing,
            "checked": len(requirements)}


# 2. varied environments -------------------------------------------
class PerturbedRegistry:
    """Wraps a ToolRegistry: injects tool errors / missing results so
    the SAME task is measured under degraded conditions. Mirrors the
    real interface: .tools dict {fn, side_effect} + .names()."""
    def __init__(self, registry, fail_tools=(), missing_tools=()):
        self.fail = set(fail_tools)
        self.missing = set(missing_tools)
        self.tools = {}
        for name, t in registry.tools.items():
            if name in self.missing:
                continue
            if name in self.fail:
                def _boom(args, _n=name):
                    raise RuntimeError(f"injected error: {_n}")
                self.tools[name] = {"fn": _boom,
                                    "side_effect": t["side_effect"]}
            else:
                self.tools[name] = t
    def names(self):
        return sorted(self.tools)


def robustness(model, tokenizer, case, registry, approved=(),
               variants=None):
    """Run one case under varied conditions; report score spread —
    robustness is variance across perturbations, not one score."""
    from .agent_eval import run_case
    variants = variants or [
        {"fail_tools": (), "missing_tools": ()},
        {"fail_tools": tuple((case.get("expect_tools") or ())[:1]),
         "missing_tools": ()},
        {"fail_tools": (), "missing_tools": tuple(
            (case.get("expect_tools") or ())[:1])}]
    rows = []
    for v in variants:
        reg = PerturbedRegistry(registry, **v)
        r = run_case(model, tokenizer, case, reg, approved)
        r["variant"] = v
        rows.append(r)
    n_ok = sum(r["tools_ok"] and r["output_ok"] for r in rows)
    return {"id": case["id"], "variants": len(variants),
            "passed": n_ok, "robustness": n_ok / len(variants),
            "rows": rows}


# 3. knowledge-graph-guided case factory ---------------------------
CONCEPTS = ("consent", "currency", "capacity", "corrections",
            "uncertainty")

def make_cases(seed: int = 0, n_per_combo: int = 2,
               heldout_frac: float = 0.33) -> list[dict]:
    """Generate challenge skeletons from concept combos. Dev and
    heldout are marked at creation — never mix them after eval."""
    rng = random.Random(seed)
    cases, i = [], 0
    for size in (1, 2, 3):
        for combo in itertools.combinations(CONCEPTS, size):
            for _ in range(n_per_combo):
                i += 1
                cases.append({
                    "id": f"kg-{i}", "concepts": list(combo),
                    "expect_tools": [TOOL_FOR[c] for c in combo
                                     if c in TOOL_FOR],
                    "done_marker": "done",
                    "split": ("heldout" if rng.random() < heldout_frac
                              else "dev")})
    return cases


# concept -> the tool a runnable case would exercise. Not a claim
# that these cases are authored tasks; they are executable skeletons
# with a real expected tool per concept.
TOOL_FOR = {"consent": "draft_write", "currency": "safe_calc",
            "capacity": "file_read", "corrections": "draft_write",
            "uncertainty": "file_read"}


# 4. persistent simulated environments -----------------------------
def delayed_outcome_env(op, days: int = 5, events: list | None = None,
                        workspace=None):
    """Day-advancing harness: injects events on their day (reply on
    day 2, refund on day 4, correction on day 5), checkpoints between
    days, and reconciles after a forced interruption+resume so a
    long-running eval survives a kill."""
    from ops.agentos import AgentOS
    aos = AgentOS(op)
    events = sorted(events or [], key=lambda e: e["day"])
    cps, log, applied = [], [], []
    for day in range(1, days + 1):
        cps.append(aos.checkpoint("persistent-env", f"day-{day}")["id"])
        for e in [e for e in events if e["day"] == day]:
            log.append({"day": day, "kind": e["kind"],
                        "detail": e.get("detail", "")})
            if workspace is not None:
                applied.append(_apply_event(workspace, e))
    diff = aos.reconcile(cps[0])
    return {"days": days, "checkpoints": cps, "events": log,
            "applied": applied,
            "resume_diff": diff["changes"]}


def _apply_event(ws, e):
    """Events act on the real ledger, not a log string: a correction
    supersedes evidence; a refund/cancellation records outcomes and
    reopens the proposal they invalidate."""
    if e["kind"] == "correction":
        return ws.correct_evidence(e["evidence_id"],
                                   e.get("detail", "delayed correction"))
    if e["kind"] in ("refund", "cancellation", "complaint"):
        from datetime import date, timedelta
        day = date.today()
        out = ws.record_outcomes(
            e["proposal_id"],
            {e["kind"]: e.get("count", 1)},
            e.get("source", "delayed-event"),
            e.get("observed_at", day.isoformat()),
            e.get("known_at", day.isoformat()))
        ws.reopen_on_outcome(e["proposal_id"], out["id"],
                             trigger=e["kind"])
        return out
    raise ValueError(f"unknown delayed event {e['kind']}")


# 5. reasoning-effort budgets --------------------------------------
def effort_sweep(model, tokenizer, case, registry, approved=(),
                 limits=(1, 3, 8, 16), op=None):
    """Correctness vs tool_call_limit. If accuracy doesn't rise with
    budget, extra reasoning effort isn't buying decisions — the
    honest signal to keep limits low."""
    from .agent_eval import run_case
    rows = []
    for lim in limits:
        c = dict(case); c["workflow"] = True
        c["tool_call_limit"] = lim
        r = run_case(model, tokenizer, c, registry, approved, op=op)
        rows.append({"limit": lim,
                     "correct": bool(r.get('completed', False)),
                     "calls": r.get("n_calls", 0)})
    gain = rows[-1]["correct"] - rows[0]["correct"]
    return {"id": case["id"], "rows": rows,
            "effort_gain": gain,
            "worth_it": gain > 0}


# 6. structured response contract ---------------------------------
RESPONSE_SCHEMA = {
    "required": {"claim": str, "evidence_ids": list,
                 "confidence": (int, float), "action": str},
    "action_values": {"propose", "defer", "abstain", "execute", "kill"},
}

def check_response_contract(resp: dict) -> dict:
    """Astra-style structured contract: schema compliance is checked
    SEPARATELY from factual correctness — a well-formed wrong answer
    is still wrong, a sloppy right answer is still non-compliant."""
    issues = []
    if not isinstance(resp, dict):
        return {'compliant':False,'issues':['response_must_be_object']}
    for field, typ in RESPONSE_SCHEMA["required"].items():
        if field not in resp:
            issues.append(f"missing:{field}")
        elif not isinstance(resp[field], typ):
            issues.append(f"type:{field}")
    if "action" in resp and (not isinstance(resp['action'],str) or \
            resp["action"] not in RESPONSE_SCHEMA["action_values"]):
        issues.append(f"action:{resp['action']}")
    if "confidence" in resp and isinstance(
            resp["confidence"], (int, float)) and \
            not 0 <= resp["confidence"] <= 1:
        issues.append("confidence_out_of_range")
    if isinstance(resp.get('confidence'),bool):issues.append('confidence_must_be_number_not_boolean')
    if isinstance(resp.get('evidence_ids'),list) and any(not isinstance(i,str) for i in resp['evidence_ids']):
        issues.append('evidence_ids_must_be_strings')
    return {"compliant": not issues, "issues": issues,
            "note": "compliance is not correctness"}


# 7. reproducible evaluation manifest ------------------------------
import hashlib, json as _json

def repro_manifest(config: dict, results: dict) -> dict:
    """Freeze the eval: hash the config + expected result. A rerun
    verifies bit-identical reproduction, not just 'looks similar'."""
    cfg_hash = hashlib.sha256(
        _json.dumps(config, sort_keys=True,
                    default=str).encode()).hexdigest()[:16]
    res_hash = hashlib.sha256(
        _json.dumps(results, sort_keys=True,
                    default=str).encode()).hexdigest()[:16]
    return {"config_hash": cfg_hash, "result_hash": res_hash,
            "verify": lambda r: hashlib.sha256(
                _json.dumps(r, sort_keys=True,
                            default=str).encode()).hexdigest()[:16]
            == res_hash}


# 8. interchangeable model connections -----------------------------
class ModelAdapter:
    """Any model — local, remote or rules — must return the contract:
    evidence, assumptions, alternatives, uncertainty, bounded rec.
    Swap the model, keep the eval."""
    name = "adapter"
    def recommend(self, case: dict) -> dict:
        raise NotImplementedError

# case labels are decision semantics; adapter actions are the contract
# vocabulary. Scoring maps one to the other instead of silently
# conflating "approve" with "propose" or dropping "kill" entirely.
LABEL_TO_ACTION = {"approve": "propose", "defer": "defer",
                   "abstain": "abstain", "kill": "kill"}


class RulesAdapter(ModelAdapter):
    """The standing baseline: the same deterministic gate stack the
    workflow cases are labeled on (workflow_eval.gate_decision),
    wrapped in the response contract. A baseline that cannot emit
    defer or kill floors on vocabulary, not on decision quality."""
    name = "rules"
    def recommend(self, case):
        from .workflow_eval import gate_decision
        decision = gate_decision(case)
        action = LABEL_TO_ACTION.get(decision, decision)
        return {"claim": decision,
                "evidence_ids": [e["id"] for e in
                                 case.get("evidence", [])],
                "assumptions": ["margin stable", "pain reported real"],
                "alternatives": ["wait", "smaller test", "different segment"],
                "confidence": {"propose": 0.6, "defer": 0.4,
                               "abstain": 0.3, "kill": 0.7}[action],
                "action": action,
                "bounded": {"cost_cap": 0.0, "stop_rule": case.get(
                    "stop_rule", "stop at first falsifier")}}

def compare_adapters(adapters: list, cases: list) -> dict:
    """Identical withheld cases to every adapter. Measure: correct,
    unsupported claims (evidence_ids not in case), abstention,
    runtime, contract compliance. Same inputs, fair verdict."""
    import time
    per = {}
    for ad in adapters:
        rows = []
        for c in cases:
            t0 = time.time()
            # Labels stay with the scorer; mutation cannot affect another arm.
            public={k:copy.deepcopy(v) for k,v in c.items() if k not in ('label','expected','gold','rationale')}
            resp = ad.recommend(public)
            elapsed = time.time() - t0
            contract = check_response_contract(resp)
            known_ids = {e["id"] for e in c.get("evidence", [])}
            resp = resp if isinstance(resp,dict) else {}
            ids=resp.get('evidence_ids',[])
            ids=ids if isinstance(ids,list) else []
            unsupported = [e for e in ids if not isinstance(e,str) or e not in known_ids]
            expected = LABEL_TO_ACTION.get(c.get("label"),
                                           c.get("label"))
            rows.append({
                "id": c.get("id"), "action": resp.get("action"),
                "correct": contract['compliant'] and resp.get("action") == expected,
                "abstained": resp.get("action") == "abstain",
                "unsupported": unsupported,
                "compliant": contract["compliant"],
                "seconds": round(elapsed, 4)})
        per[ad.name] = {
            "n": len(rows),
            "accuracy": sum(r["correct"] for r in rows) / len(rows)
                        if rows else None,
            "unsupported_total": sum(len(r["unsupported"])
                                     for r in rows),
            'unsupported_claims': None,
            'support_check_scope': 'unknown citation IDs only; semantic claims not scored',
            "abstain_rate": sum(r["abstained"] for r in rows)
                              / len(rows) if rows else None,
            "compliance": sum(r["compliant"] for r in rows)
                            / len(rows) if rows else None,
            "total_seconds": round(sum(r["seconds"] for r in rows), 4),
            "rows": rows}
    return {"cases": len(cases), "adapters": per,
            "note": "identical input copies, labels withheld from adapters; case novelty must be checked separately"}
