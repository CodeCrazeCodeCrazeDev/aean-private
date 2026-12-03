"""WS4: the complete first entrepreneurial workflow, one integrated chain:

  user objective -> evidence acquisition -> economic-state update ->
  opportunity assessment -> financial analysis -> proposed experiment ->
  authorization -> outcome ingestion -> decision revision

Every element uses its existing implementation against the SAME venture
ledger — this test demonstrates composition, not module presence.
Synthetic-local control: integration integrity, not real-world competence.
"""
import json
from datetime import date

from aean.memory import VentureWorkspace
from ops import business_state
from ops.economic_model import NUMERIC_INPUTS, evaluate_scenario
from ops.founder_tick import tick
from ops.kernel import Operator
from ops.ledger_read import LedgerView, parse_events, verify_chain
from ops.venture_viability import evaluate as viability_evaluate


def test_complete_first_workflow_chain(tmp_path):
    today = date.today().isoformat()
    ws_path = str(tmp_path / "v1.jsonl")

    # 1. USER OBJECTIVE — the venture workspace is created for a typed
    #    business objective (b2b software selection service)
    ws = VentureWorkspace(ws_path, venture_id="v1", business_type="b2b_software")

    # 2. EVIDENCE ACQUISITION — dated, provenanced, basis-labelled
    ev1 = ws.add_evidence("three of five interviewed owners lost bookings "
                          "to slow follow-up", source_id="interviews-1",
                          observed_at="2026-11-01", known_at="2026-11-02",
                          basis="reported_by_source")
    ev2 = ws.add_evidence("operator counted 11/20 reviews citing response "
                          "speed as decisive", source_id="review-count-1",
                          observed_at="2026-11-03", known_at="2026-11-03",
                          basis="observed")

    # 3. ECONOMIC-STATE UPDATE — canonical business-state snapshot
    #    projected from the SAME ledger into the kernel store
    kernel = Operator(str(tmp_path / "k.db"))
    kernel.create_venture("v1")
    rec1 = business_state.materialize(kernel, str(tmp_path), "v1",
                                      agent_id="operator")
    assert rec1["version"] == 1
    snap1 = business_state.load_latest(kernel, "v1")
    assert snap1["snapshot"]["business_type"] == "b2b_software"
    assert snap1["input_fingerprints"]["projection_sha256"]

    # 4. OPPORTUNITY ASSESSMENT — the decision brief composes the
    #    hypothesis, evidence lineage, economics and falsifiability
    #    contract into the operator-facing assessment. Requires a
    #    proposal first (it is the assessment OF the proposal).
    p = ws.draft_experiment(
        "owners pay a deposit for a faster follow-up service",
        metric="deposit_conversion", predicted_value=0.15, cost_cap=200.0,
        stop_rule="after 30 outreach visits or 2026-12-31",
        alternatives=["do nothing", "lower price point"],
        evidence_ids=[ev1["id"], ev2["id"]],
        what_would_change="conversion below 0.05 after 30 visits",
        failure_modes=["small sample", "interview demand not real"],
        permissions_needed=[])
    brief = ws.decision_brief(p["id"], cash=5000.0, monthly_burn=1000.0)
    assert brief["needs_operator_approval"] is True
    assert len(brief["evidence"]) == 2
    assert brief["runway_months"] == 5.0
    assert brief["what_would_change"] == "conversion below 0.05 after 30 visits"

    # 5. FINANCIAL ANALYSIS — unit economics + cash projection through
    #    the economic model, inside its evidence discipline: calculated
    #    but NOT commercially verified (no real outcome evidence) and
    #    no authority granted
    inputs = {name: "0" for name in NUMERIC_INPUTS}
    inputs.update({
        "price_per_order": "100", "forecast_orders_per_month": "10",
        "new_customers_per_month": "10", "operator_hourly_cost": "1",
        "lifetime_orders_per_customer": "2",
        "operator_capacity_minutes_per_month": "10000",
        "opening_cash": "5000", "horizon_months": "3"})
    prov = [{"basis": "assumed", "source_id": "operator-estimates-1",
             "as_of": today, "inputs": list(NUMERIC_INPUTS)}]
    econ = evaluate_scenario(inputs, prov, currency="USD",
                             regulatory_status="unresolved",
                             vendor_obligations=[], real_outcome_evidence=False)
    assert econ["status"] == "calculated"
    assert econ["metrics"]["cash_projection"]["survives_horizon"] is True
    assert econ["commercially_verified"] is False  # no real outcomes yet
    assert econ["authority_granted"] is False      # never grants authority

    # 6. PROPOSED EXPERIMENT — already drafted in step 4 with the full
    #    falsifiability contract; verify it lands in the ledger
    events = parse_events(ws_path)
    assert any(e["kind"] == "proposal" and e["id"] == p["id"] for e in events)

    # 7. AUTHORIZATION — explicit operator review gate
    ws.review_experiment(p["id"], reviewer="operator", approve=True,
                         approved_budget=150.0)

    # 8. OUTCOME INGESTION — realized result BELOW the weaken threshold,
    #    honestly reported (predicted 0.15, realized 0.03)
    ws.record_result(p["id"], metric_value=0.03, source_id="dash-1",
                     observed_at=today, known_at=today)

    # 9. DECISION REVISION — founder tick reads the post-outcome ledger
    #    and emits iterate_or_pivot: the system recommends revising the
    #    direction because the realized outcome broke the weaken barrier.
    #    The recommendation is a CARD — it executes nothing.
    events = parse_events(ws_path)
    chain = verify_chain(events)
    assert chain["ok"] is True
    view = LedgerView(path=ws_path, events=events, chain=chain)
    spec = {"id": "deposit_conversion", "proposal_id": p["id"],
            "numerator": {"field": "deposit_conversion", "value": "rate"},
            "weaken_below": 0.05, "support_above": 0.30,
            "min_n": 1, "stop_after": "2099-01-01"}
    out = tick({"ledger": view, "registry": [spec], "today": today})
    kinds = [c["kind"] for c in out["cards"]]
    assert "iterate_or_pivot" in kinds
    for card in out["cards"]:
        assert "execute" not in card or card.get("execute") is not True

    # chain-wide invariants
    # a. economic state updates post-outcome — snapshot v2 differs from v1
    rec2 = business_state.materialize(kernel, str(tmp_path), "v1",
                                      agent_id="operator")
    assert rec2["version"] == 2
    snap2 = business_state.load_latest(kernel, "v1")
    assert (snap2["input_fingerprints"]["projection_sha256"]
            != snap1["input_fingerprints"]["projection_sha256"])
    # b. viability ladder reads the same ledger — outcome_measured reached,
    #    paid stages correctly unreachable (no fabricated receipts)
    rep = viability_evaluate(str(tmp_path), "v1")
    assert rep["stage_index"] >= 3
    assert rep["stage_index"] < 4
    # c. zero external actions in every ledger event
    assert all(e.get("external_actions", 0) == 0 for e in events
               if isinstance(e, dict))
