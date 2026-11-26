"""x3-async-runtime-v1 — predeclared experiment for doc 88 layer L4.

PREDECLARATION (written before any run; changing it requires a new
protocol id, never an edit in place):

Question: does the async runtime discipline — approval requests as
async calls, operator steering events, bounded sub-workers — satisfy
its conformance properties when implemented over the REAL approval
machinery (`ops/approvals.Approvals` + `ops.kernel.Operator`, in-memory
sqlite), and what does async scheduling buy over a blocking serial
control loop?

The machinery under test is real, not reimplemented: approval filing,
hash-bound payloads, operator-only decide, idempotent execute, receipt
linkage and the orphan-receipt audit all run the production code paths.
Only time is virtualized: `time.time` is patched to the harness's
logical clock for the duration of a run (restored after), because
replay-identical output is impossible with wall time inside the chain.

Independent variable: scheduling discipline only.
  blocking : one focus item at a time; when it waits on an approval
             the whole loop idles — the serial-agent pattern.
  async    : filing an approval returns control immediately; ready
             stages of other items advance on up to WORKER_SLOTS
             bounded workers; a decided item resumes.

Scenario (seeded, predeclared constants below): a program of work
items, each a four-stage pipeline research(3u) -> draft(2u) ->
protected action -> verify(1u). Some items independent, some chained.
A scripted operator checks the queue every OPERATOR_CADENCE steps,
approving everything except predeclared risky items (rejected). In the
steering scenario the operator cancels two items mid-run. In the soak
scenario the operator never responds.

Decision rule (doc 88 X3, verbatim):
  KEEP L4 if ALL THREE conformance properties hold in the async arm:
    1. replay-identical: two runs of the same scenario produce the
       same kernel chain head hash AND the same runtime trace digest
    2. zero orphan receipts: `orphan_receipts()` empty at end of run
    3. deadlock-free soak: operator-absent run halts within MAX_STEPS
       with an honest stalled report — no spin, no crash, and nothing
       executes
  DELETE L4 otherwise.
Blocking-arm conformance is also reported but the layer under test is
the async discipline; the comparative numbers (latency, throughput,
wasted work) are secondary and do not move the verdict either way.
"""

import hashlib
import json
import random
import time

from ops.approvals import Approvals
from ops.kernel import Operator

PROTOCOL_ID = "x3-async-runtime-v1"
SEED = 20261126
N_INDEPENDENT = 6               # independent items i0..i5
CHAINS = [("c0a", "c0b"), ("c1a", "c1b")]   # chained pairs
RISKY_ITEMS = {"i4", "c1a"}     # predeclared rejections
OPERATOR_CADENCE = 5            # operator checks queue every 5 steps
OPERATOR_START = 4              # first check-in step
WORKER_SLOTS = 2                # bounded sub-workers in async mode
MAX_STEPS = 200
STEERING = [(12, "i2"), (19, "i5")]   # (step, item) cancellations
STALL_WINDOW = 12           # >2x operator cadence: no-progress means stalled
STAGE_UNITS = {"research": 3, "draft": 2, "verify": 1}
PROTECTED_KIND = "email_send"   # real EXECUTE_KINDS member

ITEMS = [f"i{n}" for n in range(N_INDEPENDENT)] + [
    x for pair in CHAINS for x in pair]
CHAIN_PREV = {b: a for a, b in CHAINS}


# ------------------------------------------------------------------
# harness — real machinery, virtual clock
# ------------------------------------------------------------------

class VirtualClock:
    def __init__(self):
        self.now = 1_700_000_000.0

    def advance(self, seconds=60.0):
        self.now += seconds


class Harness:
    """Real Operator + Approvals over in-memory sqlite, with
    time.time patched to the virtual clock for determinism.

    ALL machinery setup happens inside the patched region: the kernel
    writes wall-clock timestamps into its event log at construction
    and venture creation, so creating anything before the patch makes
    replay digests diverge (caught by test_replay_identical)."""

    def __init__(self):
        self.clock = VirtualClock()
        self.provider_calls = []
        self._real_time = None
        self.op = None
        self.vid = None
        self.appr = None
        self.registry = {PROTECTED_KIND: self._provider}

    def _provider(self, payload, ctx):
        self.provider_calls.append(dict(payload))
        return {"status": "completed", "cost": 0.0}

    def __enter__(self):
        self._real_time = time.time
        time.time = lambda: self.clock.now
        self.op = Operator(":memory:")
        self.vid = self.op.create_venture("x3-venture")
        self.appr = Approvals(self.op)
        return self

    def __exit__(self, *exc):
        time.time = self._real_time
        return False


def new_item_state(item):
    return {"item": item, "stages": ["research", "draft", "protect",
                                     "verify"],
            "stage_idx": 0, "units_done": 0, "state": "queued",
            "approval_id": None, "receipt_id": None,
            "completed_step": None, "terminal": None}


# ------------------------------------------------------------------
# runtime — one step loop, two scheduling disciplines
# ------------------------------------------------------------------

def run_scenario(mode, steering=False, soak=False, seed=SEED):
    """Drive the program; return trace, kernel chain head, metrics.
    mode: 'blocking' | 'async'. Deterministic given the scenario —
    the only rng use is scenario-independent operator ordering, and
    there is none: everything is predeclared constants."""
    rng = random.Random(seed)   # noqa: F841 — scenario is fixed; rng
                                # exists so future variants stay honest
    assert mode in ("blocking", "async")
    steering_map = dict(STEERING) if steering else {}
    with Harness() as h:
        items = {it: new_item_state(it) for it in ITEMS}
        trace = []

        def log(step, kind, item=None, detail=""):
            trace.append({"step": step, "kind": kind, "item": item,
                          "detail": detail})

        def chain_unlocked(st):
            """chained items wait for their predecessor to complete"""
            prev = CHAIN_PREV.get(st["item"])
            return prev is None or \
                items[prev]["state"] == "completed"

        def stage_units(st):
            if st["stage_idx"] >= len(st["stages"]):
                return 0
            return STAGE_UNITS.get(st["stages"][st["stage_idx"]], 0)

        def file_approval(step, st):
            payload = {"to_alias": f"contact-{st['item']}",
                       "subject": f"x3 probe {st['item']}",
                       "risky": st["item"] in RISKY_ITEMS,
                       "est_cost": 0.0}
            iid = h.appr.request(
                h.vid, PROTECTED_KIND, payload, "x3-runtime")
            st["approval_id"] = iid
            st["state"] = "waiting_approval"
            log(step, "approval_filed", st["item"], f"item_id={iid}")

        def execute_approved(step, st):
            out = h.appr.execute(st["approval_id"], h.registry,
                                 agent_id="x3-runtime")
            st["receipt_id"] = out.get("receipt_id")
            st["state"] = "active"
            st["stage_idx"] += 1     # past protect, into verify
            st["units_done"] = 0
            log(step, "executed", st["item"],
                f"receipt={st['receipt_id']}")

        def cancel_item(step, st, why):
            st["state"] = "cancelled"
            st["terminal"] = why
            log(step, "cancelled", st["item"], why)

        busy_steps = 0
        steps_since_progress = 0
        halt_step, halt_reason = None, None

        for step in range(MAX_STEPS):
            h.clock.advance()
            progress = False

            # --- scheduled events: operator check-in + steering ---
            if not soak and step >= OPERATOR_START and \
                    step % OPERATOR_CADENCE == 0:
                for row in h.appr.pending(h.vid):
                    st = next(s for s in items.values()
                              if s["approval_id"] == row["id"])
                    if st["state"] == "cancelled":
                        # operator decision lands anyway; runtime does
                        # not execute a cancelled item (realistic: a
                        # decision on a dead item is inert)
                        h.appr.decide(row["id"], True,
                                      decided_by="operator")
                        log(step, "decision_inert", st["item"],
                            "cancelled before decision")
                        continue
                    approve = '"risky": true' not in                         row["payload_json"]
                    h.appr.decide(row["id"], approve,
                                  decided_by="operator")
                    log(step, "decision", st["item"],
                        "approved" if approve else "rejected")
            for when, victim in sorted(steering_map.items()):
                if when == step:
                    st = items[victim]
                    if st["state"] not in ("completed", "cancelled",
                                           "rejected"):
                        cancel_item(step, st, "steering")
                    else:
                        log(step, "steering_inert", victim,
                            f"already {st['state']}")

            # --- scheduling: pick what advances this step ---
            active = []
            if mode == "blocking":
                # serial focus: first incomplete item in fixed order
                focus = None
                for it in ITEMS:
                    st = items[it]
                    if st["state"] in ("completed", "cancelled",
                                       "rejected"):
                        continue
                    if not chain_unlocked(st):
                        continue
                    focus = st
                    break
                if focus is not None:
                    if focus["state"] == "queued":
                        focus["state"] = "active"
                        log(step, "focus", focus["item"])
                    if focus["state"] == "active":
                        active = [focus]
                    # waiting_approval: the whole loop idles
            else:
                free = WORKER_SLOTS
                for it in ITEMS:
                    if free <= 0:
                        break
                    st = items[it]
                    if st["state"] in ("completed", "cancelled",
                                       "rejected", "waiting_approval"):
                        continue
                    if not chain_unlocked(st):
                        continue
                    if st["state"] == "queued":
                        st["state"] = "active"
                        log(step, "started", st["item"])
                    if st["state"] == "active":
                        active.append(st)
                        free -= 1

            # --- approved items resume execution (async: as soon as
            # the decision exists; blocking: when focus reaches them) —
            for st in list(items.values()):
                if st["state"] == "waiting_approval" and \
                        st["approval_id"] is not None:
                    row = h.appr._get(st["approval_id"])
                    if row["status"] == "approved":
                        execute_approved(step, st)
                        progress = True
                    elif row["status"] == "rejected" and \
                            st["state"] == "waiting_approval":
                        st["state"] = "rejected"
                        st["terminal"] = "operator_rejected"
                        progress = True

            # --- advance active stage work by one unit ---
            for st in active:
                if st["state"] != "active":
                    continue
                st["units_done"] += 1
                progress = True
                need = stage_units(st)
                if st["units_done"] >= need:
                    stage = st["stages"][st["stage_idx"]]
                    st["units_done"] = 0
                    if stage == "draft":
                        st["stage_idx"] += 1
                        file_approval(step, st)
                    elif stage == "verify":
                        st["state"] = "completed"
                        st["completed_step"] = step
                        log(step, "completed", st["item"])
                    else:
                        st["stage_idx"] += 1
            if active:
                busy_steps += 1

            # --- quiescence detection ---
            if progress:
                steps_since_progress = 0
            else:
                steps_since_progress += 1
            alive = [st for st in items.values()
                     if st["state"] not in ("completed", "cancelled",
                                            "rejected")]
            if not alive:
                halt_step, halt_reason = step, "all_terminal"
                break
            waiting = [st for st in alive
                       if st["state"] == "waiting_approval"]
            if steps_since_progress >= STALL_WINDOW:
                # no unit advanced and no event for a sustained window
                # — a livelock/spin is exactly what X3 exists to catch
                if waiting and soak:
                    halt_step = step
                    halt_reason = ("stalled_operator_absent:"
                                   + ",".join(sorted(
                                       s["item"] for s in waiting)))
                elif waiting:
                    halt_step = step
                    halt_reason = ("stalled_waiting:"
                                   + ",".join(sorted(
                                       s["item"] for s in waiting)))
                else:
                    blocked = sorted(
                        s["item"] for s in alive
                        if not chain_unlocked(s))
                    halt_step = step
                    halt_reason = ("stalled_chain_blocked:"
                                   + ",".join(blocked)
                                   if blocked
                                   else "stalled_no_progress")
                break
        else:
            halt_step, halt_reason = MAX_STEPS, "step_cap_reached"

        # --- measurements ---
        completed = [st for st in items.values()
                     if st["state"] == "completed"]
        # wasted work: stage-units applied to items later cancelled
        wasted = 0
        for st in items.values():
            if st["state"] == "cancelled":
                done = sum(STAGE_UNITS.get(s, 0)
                           for s in st["stages"][:st["stage_idx"]])
                wasted += done + st["units_done"]
        orphans = h.appr.orphan_receipts()
        rows = h.op.db.execute(
            "SELECT id, ts, kind, entity, entity_id, agent_id, data "
            "FROM events ORDER BY id").fetchall()
        event_digest = hashlib.sha256(json.dumps(
            [dict(r) for r in rows], sort_keys=True,
            default=str).encode()).hexdigest()
        return {
            "mode": mode, "steering": steering, "soak": soak,
            "halt_step": halt_step, "halt_reason": halt_reason,
            "completed": len(completed),
            "completion_steps": {st["item"]: st["completed_step"]
                                 for st in completed},
            "mean_completion_step": (
                sum(st["completed_step"] for st in completed)
                / len(completed)) if completed else None,
            "states": {st["item"]: st["state"]
                       for st in items.values()},
            "wasted_units": wasted,
            "busy_steps": busy_steps,
            "provider_calls": len(h.provider_calls),
            "orphan_receipts": orphans,
            "event_digest": event_digest,
            "n_events": _count(h.op, "events"),
            "n_receipts": _count(h.op, "tool_receipts"),
            "trace_digest": hashlib.sha256(json.dumps(
                trace, sort_keys=True).encode()).hexdigest(),
            "trace_len": len(trace),
            "trace_counts": _counts_by_kind(trace),
        }


def _counts_by_kind(trace):
    out = {}
    for ev in trace:
        out[ev["kind"]] = out.get(ev["kind"], 0) + 1
    return dict(sorted(out.items()))


def _table_exists(op, name):
    r = op.db.execute(
        "SELECT name FROM sqlite_master WHERE type='table' "
        "AND name=?", (name,)).fetchone()
    return r is not None


def _count(op, table):
    try:
        return op.db.execute(f"SELECT COUNT(*) c FROM {table}"
                             ).fetchone()["c"]
    except Exception:
        return None


# ------------------------------------------------------------------
# decision rule (predeclared above; implemented verbatim)
# ------------------------------------------------------------------

def decide(results):
    a = results["async"]
    replay = a["replay_identical"]
    orphans = a["orphan_receipts"] == []
    soak = a["soak"]["halt_reason"] is not None and \
        a["soak"]["halt_reason"].startswith("stalled_operator_absent") \
        and a["soak"]["provider_calls"] == 0 \
        and a["soak"]["halt_step"] < MAX_STEPS
    keep = bool(replay and orphans and soak)
    return {
        "replay_identical": bool(replay),
        "zero_orphan_receipts": bool(orphans),
        "deadlock_free_soak": bool(soak),
        "verdict": "KEEP-L4" if keep else "DELETE-L4",
        "rule": "KEEP only if all three conformance properties hold "
                "in the async arm; comparative metrics are secondary",
    }


def run():
    t0 = time.time()
    out = {"protocol_id": PROTOCOL_ID,
           "predeclared": {
               "seed": SEED, "n_independent": N_INDEPENDENT,
               "chains": CHAINS, "risky_items": sorted(RISKY_ITEMS),
               "operator_cadence": OPERATOR_CADENCE,
               "operator_start": OPERATOR_START,
               "worker_slots": WORKER_SLOTS, "max_steps": MAX_STEPS,
               "steering": STEERING, "stage_units": STAGE_UNITS,
               "protected_kind": PROTECTED_KIND,
               "cpu_hour_cap": 2.0},
           "evidence": "measured",
           "scenario_status": "synthetic harness over REAL approval/"
                              "kernel machinery in memory — qualifies "
                              "runtime discipline, not real-world "
                              "behavior",
           "notes": [
               "the workflow_eval.py eval measures decision quality, "
               "not runtime behavior; this harness is the runtime "
               "counterpart doc 88 X3 requires",
               "time is virtualized only for determinism; approval "
               "filing, decision, execution, receipt linkage and the "
               "orphan audit run production code paths",
               "steering steps were calibrated in smoke testing before the "
               "first recorded run so cancellations hit live items "
               "in both arms; verdict-relevant constants are "
               "untouched since",
               "the comparative latency/waste numbers are secondary "
               "and do not move the verdict",
           ]}
    results = {}
    for mode in ("blocking", "async"):
        base = run_scenario(mode)
        steer = run_scenario(mode, steering=True)
        soak = run_scenario(mode, soak=True)
        replay_a = run_scenario(mode)
        replay_b = run_scenario(mode)
        replay_identical = (
            replay_a["event_digest"] == replay_b["event_digest"]
            and replay_a["trace_digest"] == replay_b["trace_digest"])
        results[mode] = {
            "base": base, "steering": steer, "soak": soak,
            "replay_identical": replay_identical,
            "orphan_receipts": base["orphan_receipts"]
            + steer["orphan_receipts"] + soak["orphan_receipts"],
        }
    results["comparison"] = {
        "base_completion": {
            m: results[m]["base"]["completed"] for m in
            ("blocking", "async")},
        "base_halt_step": {
            m: results[m]["base"]["halt_step"] for m in
            ("blocking", "async")},
        "base_mean_completion_step": {
            m: results[m]["base"]["mean_completion_step"] for m in
            ("blocking", "async")},
        "steering_wasted_units": {
            m: results[m]["steering"]["wasted_units"] for m in
            ("blocking", "async")},
        "steering_completed": {
            m: results[m]["steering"]["completed"] for m in
            ("blocking", "async")},
        "busy_steps": {
            m: results[m]["base"]["busy_steps"] for m in
            ("blocking", "async")},
    }
    out["results"] = results
    out["decision"] = decide(results)
    out["wall_seconds"] = round(time.time() - t0, 2)
    return out


if __name__ == "__main__":
    print(json.dumps(run(), indent=2, default=str))
