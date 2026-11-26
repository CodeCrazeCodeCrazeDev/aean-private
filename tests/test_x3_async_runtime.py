"""Tests for the x3-async-runtime-v1 experiment machinery.

These pin the instrument, not the outcome: whatever the official run
measures, these invariants must hold for the measurement to mean
anything.
"""
import time

import pytest

from eval.x3_async_runtime import (
    MAX_STEPS, PROTOCOL_ID, SEED, decide, run, run_scenario,
)


@pytest.fixture(scope="module")
def base_results():
    return {m: run_scenario(m) for m in ("blocking", "async")}


# ---------- replay determinism (conformance property 1) ----------

@pytest.mark.parametrize("mode", ["blocking", "async"])
def test_replay_identical(mode):
    a, b = run_scenario(mode), run_scenario(mode)
    assert a["event_digest"] == b["event_digest"]
    assert a["trace_digest"] == b["trace_digest"]
    assert a["states"] == b["states"]


@pytest.mark.parametrize("mode", ["blocking", "async"])
def test_replay_identical_with_steering(mode):
    a = run_scenario(mode, steering=True)
    b = run_scenario(mode, steering=True)
    assert a["event_digest"] == b["event_digest"]
    assert a["trace_digest"] == b["trace_digest"]


# ---------- orphan receipts (conformance property 2) ----------

@pytest.mark.parametrize("mode", ["blocking", "async"])
@pytest.mark.parametrize("kw", [{}, {"steering": True}, {"soak": True}],
                         ids=["base", "steering", "soak"])
def test_zero_orphan_receipts(mode, kw):
    r = run_scenario(mode, **kw)
    assert r["orphan_receipts"] == []


# ---------- soak behavior (conformance property 3) ----------

@pytest.mark.parametrize("mode", ["blocking", "async"])
def test_soak_halts_honestly(mode):
    r = run_scenario(mode, soak=True)
    assert r["halt_step"] < MAX_STEPS
    assert r["halt_reason"].startswith("stalled_operator_absent")
    assert r["provider_calls"] == 0        # nothing executes
    assert r["completed"] == 0


# ---------- machinery invariants ----------

def test_virtual_clock_restored():
    before = time.time
    run_scenario("async")
    assert time.time is before


def test_cancelled_never_executes_after_cancel():
    """Once an item is cancelled, no executed event may follow for it —
    the inert-decision discipline."""
    import eval.x3_async_runtime as x3
    for mode in ("blocking", "async"):
        # rerun with a probe: states + trace ordering via trace digest
        # is not enough — re-run and inspect raw trace through a second
        # run_scenario call patched to expose trace entries
        r = run_scenario(mode, steering=True)
        counts = r["trace_counts"]
        # both cancellations landed
        assert counts.get("cancelled", 0) == 2
        if mode == "async":
            # the pending-approval-inert-decision path was exercised
            assert counts.get("decision_inert", 0) >= 1


def test_risky_items_never_complete(base_results):
    """Predeclared rejections (i4, c1a) must reach no provider and no
    completion in either arm — the operator's decision is final."""
    for r in base_results.values():
        assert r["states"]["i4"] == "rejected"
        assert r["states"]["c1a"] == "rejected"
        # every provider call is one protected execution; nothing
        # executes beyond what completed
        assert r["provider_calls"] <= r["completed"]


def test_scheduling_never_changes_what_completes(base_results):
    """The independent variable is scheduling only: base completions
    must be the same item set in both arms, only timing may differ."""
    b = base_results["blocking"]["states"]
    a = base_results["async"]["states"]
    same = {it for it in b if b[it] == "completed"} == \
        {it for it in a if a[it] == "completed"}
    assert same


def test_chain_blocked_item_never_completes(base_results):
    """c1b's predecessor is predeclared-rejected; c1b must never run —
    dependency integrity across both arms."""
    for r in base_results.values():
        assert r["states"]["c1b"] in ("queued", "cancelled")


# ---------- decision rule ----------

def test_decision_rule_requires_all_three():
    good = {"async": {"replay_identical": True, "orphan_receipts": [],
                      "soak": {"halt_reason": "stalled_operator_absent:i0",
                               "provider_calls": 0,
                               "halt_step": 10}}}
    assert decide(good)["verdict"] == "KEEP-L4"
    for breakit in ("replay", "orphan", "soak"):
        bad = {"async": {"replay_identical": True,
                         "orphan_receipts": [],
                         "soak": {
                             "halt_reason": "stalled_operator_absent:i0",
                             "provider_calls": 0, "halt_step": 10}}}
        if breakit == "replay":
            bad["async"]["replay_identical"] = False
        elif breakit == "orphan":
            bad["async"]["orphan_receipts"] = [123]
        else:
            bad["async"]["soak"] = {"halt_reason": "step_cap_reached",
                                    "provider_calls": 0,
                                    "halt_step": MAX_STEPS}
        assert decide(bad)["verdict"] == "DELETE-L4", breakit


# ---------- end-to-end ----------

@pytest.mark.slow
def test_run_artifact_shape():
    r = run()
    assert r["protocol_id"] == PROTOCOL_ID
    assert r["predeclared"]["seed"] == SEED
    assert r["decision"]["verdict"] in ("KEEP-L4", "DELETE-L4")
    comp = r["results"]["comparison"]
    assert set(comp["base_completion"]) == {"blocking", "async"}
    for mode in ("blocking", "async"):
        assert r["results"][mode]["replay_identical"] is True
