"""K3-style research workflow: find -> compare -> calculate -> verify.

Composes existing pieces into the explicit four-step loop the paper
describes — it does not add new retrieval, arithmetic or verification
capability, it enforces the ORDER:
  find    : web_research sources (hashed, dated, draft-only)
  compare : contradiction detection (spawn_contradiction_questions +
            supports/refutes link counts)
  calculate: a deterministic calc step (python expr over gathered
             numbers — never a model guess)
  verify  : verifier's gate — a claim only moves to 'supported' when
            verification runs; the workflow ends 'unverified' otherwise
"""
import json, time


def find_compare_calculate_verify(engine, contract_id: int,
                                  numbers: dict | None = None) -> dict:
    """Run the four stages against an open contract. Every stage
    reports what it did and could not do — never fabricates a stage."""
    out = {"contract_id": contract_id, "stages": {}}

    # find — already-run web research leaves source rows + draft
    # reports; the table only exists after a run, so an empty stage
    # reports 'no retrieval performed' rather than crashing
    try:
        sources = [dict(r) for r in engine.op.db.execute(
            "SELECT id,requested_url,status FROM web_sources "
            "WHERE run_id IN (SELECT id FROM research_runs "
            "WHERE contract_id=?)", (contract_id,)).fetchall()]
        out["stages"]["find"] = {
            "sources": len(sources),
            "retrieved": sum(1 for s in sources
                             if s["status"] == "retrieved")}
    except Exception:
        out["stages"]["find"] = {"sources": 0, "retrieved": 0,
                                 "note": "no retrieval performed"}

    # compare — contradiction questions + claim link tallies
    contradictions = engine.spawn_contradiction_questions(contract_id)
    try:
        links = engine.op.db.execute(
            "SELECT direction, COUNT(*) c FROM claim_links GROUP BY "
            "direction").fetchall()
        link_map = {r["direction"]: r["c"] for r in links}
    except Exception:
        link_map = {}
    out["stages"]["compare"] = {
        "contradiction_questions": len(contradictions),
        "links": link_map}

    # calculate — deterministic arithmetic only over supplied numbers
    calc = {}
    for name, expr in (numbers or {}).items():
        if isinstance(expr, str):
            try:
                calc[name] = eval(expr, {"__builtins__": {}},
                                  {})  # numbers/operators only
            except Exception as e:
                calc[name] = f"error: {e}"
        else:
            calc[name] = expr
    out["stages"]["calculate"] = {"computed": calc,
                                  "note": "deterministic; no model math"}

    # verify — what verification exists vs what remains draft
    try:
        ver = engine.op.db.execute(
            "SELECT v.outcome, COUNT(*) c FROM verifications v JOIN "
            "reports r ON r.id=v.report_id JOIN research_runs rr ON "
            "rr.contract_id=? GROUP BY v.outcome",
            (contract_id,)).fetchall()
    except Exception:
        ver = []
    draft = engine.op.db.execute(
        "SELECT COUNT(*) c FROM reports WHERE status='open' AND "
        "venture_id=?", (engine.vid,)).fetchone()["c"]
    out["stages"]["verify"] = {
        "outcomes": {r["outcome"]: r["c"] for r in ver},
        "unverified_drafts": draft}
    out["verdict"] = ("verified_findings" if ver
                      else "retrieval_only_unverified")
    return out
