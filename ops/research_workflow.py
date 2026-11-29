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
import json, sqlite3, time


def _table_exists(db, name: str) -> bool:
    return db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        (name,)).fetchone() is not None


def find_compare_calculate_verify(engine, contract_id: int,
                                  numbers: dict | None = None) -> dict:
    """Run the four stages against an open contract. Every stage
    reports what it did and could not do — never fabricates a stage."""
    out = {"contract_id": contract_id, "stages": {}}

    # find — already-run web research leaves source rows + draft
    # reports. Absent optional tables mean no retrieval; a partial or
    # malformed schema is corruption and must not masquerade as zero.
    has_runs = _table_exists(engine.op.db, "web_runs")
    has_sources = _table_exists(engine.op.db, "web_sources")
    if not has_runs and not has_sources:
        out["stages"]["find"] = {"sources": 0, "retrieved": 0,
                                 "note": "no retrieval performed"}
    elif not has_runs or not has_sources:
        out["stages"]["find"] = {
            "error": "partial web retrieval schema: "
                     "web_runs and web_sources must both exist"}
    else:
        try:
            sources = [dict(r) for r in engine.op.db.execute(
                "SELECT s.id,s.requested_url,s.status FROM web_sources s "
                "JOIN web_runs wr ON wr.id=s.run_id "
                "WHERE wr.contract_id=?", (contract_id,)).fetchall()]
            out["stages"]["find"] = {
                "sources": len(sources),
                "retrieved": sum(1 for s in sources
                                 if s["status"] == "retrieved")}
        except sqlite3.Error as exc:
            out["stages"]["find"] = {
                "error": f"web retrieval schema unreadable: {exc}"}

    # compare — contradiction questions + claim link tallies. Core
    # research tables are mandatory; a query failure must fail closed.
    contradictions = engine.spawn_contradiction_questions(contract_id)
    links = engine.op.db.execute(
        "SELECT cl.direction, COUNT(*) c FROM claim_links cl "
        "JOIN hypotheses h ON h.id=cl.hypothesis_id "
        "WHERE h.contract_id=? GROUP BY cl.direction",
        (contract_id,)).fetchall()
    link_map = {r["direction"]: r["c"] for r in links}
    out["stages"]["compare"] = {
        "contradiction_questions": len(contradictions),
        "links": link_map}

    # calculate — deterministic arithmetic only over supplied numbers.
    # Route every string through the same AST whitelist as the tool
    # boundary: eval with empty builtins still exposes object-graph
    # traversal and can materialize unbounded integers before any guard.
    from .adapters import safe_calc
    calc = {}
    for name, expr in (numbers or {}).items():
        if isinstance(expr, str):
            try:
                calc[name] = safe_calc({"expr": expr})["value"]
            except Exception as e:
                calc[name] = f"error: {e}"
        else:
            calc[name] = expr
    out["stages"]["calculate"] = {"computed": calc,
                                  "note": "deterministic; no model math"}

    # verify — verification belongs to evidence linked into this
    # contract, whether it arrived through web retrieval or another
    # approved retriever. Core tables are mandatory; failures propagate
    # rather than becoming a clean-looking empty verification stage.
    ver = engine.op.db.execute(
        "SELECT v.outcome, COUNT(DISTINCT v.id) c "
        "FROM verifications v "
        "JOIN reports r ON r.id=v.report_id "
        "JOIN claim_links cl ON cl.report_id=r.id "
        "JOIN hypotheses h ON h.id=cl.hypothesis_id "
        "WHERE h.contract_id=? GROUP BY v.outcome",
        (contract_id,)).fetchall()
    draft = engine.op.db.execute(
        "SELECT COUNT(DISTINCT r.id) c FROM reports r "
        "JOIN claim_links cl ON cl.report_id=r.id "
        "JOIN hypotheses h ON h.id=cl.hypothesis_id "
        "WHERE h.contract_id=? AND r.status='draft'",
        (contract_id,)).fetchone()["c"]
    out["stages"]["verify"] = {
        "outcomes": {r["outcome"]: r["c"] for r in ver},
        "unverified_drafts": draft}
    stage_errors = any("error" in stage for stage in out["stages"].values())
    out["verdict"] = ("workflow_error" if stage_errors else
                      "verified_findings" if ver
                      else "retrieval_only_unverified")
    return out
