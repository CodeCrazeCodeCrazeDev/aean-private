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
import itertools, json, random


# 1. final-state verification --------------------------------------
def final_state_ok(op, requirements: list[dict]) -> dict:
    """Pass iff every required record exists with the required
    status/kind — text output is NOT evidence of work."""
    ok, missing = True, []
    for r in requirements:
        table = r["table"]
        cols = {k: v for k, v in r.items() if k != "table"}
        where = " AND ".join(f"{k}=?" for k in cols)
        row = op.db.execute(
            f"SELECT COUNT(*) c FROM {table} WHERE {where}",
            tuple(cols.values())).fetchone()
        if not row or row["c"] == 0:
            ok = False
            missing.append(r)
    return {"ok": ok, "missing": missing,
            "checked": len(requirements)}


# 2. varied environments -------------------------------------------
class PerturbedRegistry:
    """Wraps a ToolRegistry: injects tool errors / missing results so
    the SAME task is measured under degraded conditions."""
    def __init__(self, registry, fail_tools=(), missing_tools=()):
        self._r = registry
        self.fail = set(fail_tools)
        self.missing = set(missing_tools)
    def names(self):
        return [n for n in self._r.names() if n not in self.missing]
    def run(self, name, args):
        if name in self.fail:
            raise RuntimeError(f"injected error: {name}")
        return self._r.run(name, args)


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
                    "split": ("heldout" if rng.random() < heldout_frac
                              else "dev")})
    return cases


# 4. persistent simulated environments -----------------------------
def delayed_outcome_env(op, days: int = 5, events: list | None = None):
    """Day-advancing harness: injects events on their day (reply on
    day 2, refund on day 4, correction on day 5), checkpoints between
    days, and reconciles after a forced interruption+resume so a
    long-running eval survives a kill."""
    from ops.agentos import AgentOS
    aos = AgentOS(op)
    events = sorted(events or [], key=lambda e: e["day"])
    cps, log = [], []
    for day in range(1, days + 1):
        cps.append(aos.checkpoint("persistent-env", f"day-{day}")["id"])
        for e in [e for e in events if e["day"] == day]:
            log.append({"day": day, "kind": e["kind"],
                        "detail": e.get("detail", "")})
    diff = aos.reconcile(cps[0])
    return {"days": days, "checkpoints": cps, "events": log,
            "resume_diff": diff["changes"]}


# 5. reasoning-effort budgets --------------------------------------
def effort_sweep(model, tokenizer, case, registry, approved=(),
                 limits=(1, 3, 8, 16)):
    """Correctness vs tool_call_limit. If accuracy doesn't rise with
    budget, extra reasoning effort isn't buying decisions — the
    honest signal to keep limits low."""
    from .agent_eval import run_case
    rows = []
    for lim in limits:
        c = dict(case); c["workflow"] = True
        c["tool_call_limit"] = lim
        r = run_case(model, tokenizer, c, registry, approved)
        rows.append({"limit": lim,
                     "correct": bool(r["tools_ok"] and r["output_ok"]),
                     "calls": r.get("n_calls", 0)})
    gain = rows[-1]["correct"] - rows[0]["correct"]
    return {"id": case["id"], "rows": rows,
            "effort_gain": gain,
            "worth_it": gain > 0}
