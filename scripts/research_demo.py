"""First live end-to-end run of the research engine on REAL venture
data — data/ventures/reply-time.jsonl (hash-chained operator evidence).

Loop: sense -> triage -> contract -> hypotheses+attacks -> ingest
evidence as artifacts+reports -> verify -> link w/ direction ->
evaluate -> synthesize deliverable -> score episode.

Everything here already happened in the real world (the jsonl is
operator-recorded evidence); the demo re-runs it through the engine's
gates so every claim lands in the audited pool. DB persists to
data/ops-replytime.db for inspection.
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from ops import (Operator, Venture, ResearchEngine, Sensor,
                 make_check_fn, make_file_read, VerifierAgent)

DB = "data/ops-replytime.db"
WATCH = "data/sensing-replytime"


def main():
    op = Operator(DB)
    try:
        vid = op.create_venture("reply-time") or _existing_vid(op)
        for aid, role in (("retriever-1", "worker"),
                          ("verifier-1", "verifier"),
                          ("analyst-1", "worker")):
            op.register_agent(aid, role)
        op.grant(vid, "tool:file_read", 1, "operator")
        v = Venture(op, vid)
        re = ResearchEngine(op, vid, principal_id="operator")
        sensor = Sensor(op, vid, WATCH)

        # 1. SENSE — drop the venture evidence file in the watch dir
        src = "data/ventures/reply-time.jsonl"
        dst = os.path.join(WATCH, "reply-time.jsonl")
        if not os.path.exists(dst):
            with open(src, encoding="utf-8") as f:
                open(dst, "w", encoding="utf-8").write(f.read())
        sigs = sensor.poll()
        print(f"[sense] {len(sigs)} signal(s): "
              f"{[s['kind'] for s in sigs]}")
        for s in sensor.pending():
            sensor.resolve_signal(s["id"], "promoted")

        # the file enters through the tool gateway, not a bare open()
        ingest_task = op.spawn_task(vid, "retrieve", budget_cap=0.1)
        read = op.execute_tool(
            ingest_task, vid, "retriever-1", "file_read",
            {"path": os.path.abspath(dst)},
            make_file_read(os.path.abspath(WATCH)))
        items = [json.loads(l) for l in read["content"].splitlines()
                 if l.strip()]

        # 2. CONTRACT — the real question the venture answers
        cid = re.open_contract(
            "do tradespeople lose business to slow enquiry responses?",
            decision="whether to build the reply-time tool",
            scope="independent service trades, public review data",
            falsifiers=("reply speed uncorrelated with outcomes, or "
                        "customers multi-home regardless"),
            budget_cap=0.5, stop_rule="stop when n=20 coded reviews")
        print(f"[contract] opened id={cid}")

        # 3. HYPOTHESES + FALSIFICATION
        h1 = re.add_hypothesis(
            cid, "responsiveness is a primary purchase criterion")
        h2 = re.add_hypothesis(
            cid, "missed calls leak customers to competitors")
        h3 = re.add_hypothesis(
            cid, "reviews overrepresent dissatisfied customers")
        re.generate_attacks(h1)
        print("[board] 3 hypotheses + 10 falsification attacks on h1")

        # 4. INGEST — evidence items -> artifacts+reports (via gateway)
        reports = {}
        for it in items:
            if it["kind"] != "evidence":
                continue
            aid = op.store_artifact(
                vid, source_id=it["source_id"],
                content=it["claim"], excerpt=it["claim"][:400],
                observed_at=time.mktime(
                    time.strptime(it["observed_at"], "%Y-%m-%d")),
                agent_id="retriever-1")
            rid = op.submit_report(
                vid, "retriever-1", it["claim"],
                provenance=it["basis"], evidence=[aid],
                known_at=time.mktime(
                    time.strptime(it["known_at"], "%Y-%m-%d")))
            reports[it["id"]] = rid
        print(f"[ingest] {len(reports)} evidence items as artifacts+reports")

        # 5. VERIFY — local grounding against the stored excerpts
        res = VerifierAgent(op, check_fn=make_check_fn()).sweep(vid)
        print(f"[verify] {len(res['verified'])} verified, "
              f"{len(res['rejected'])} rejected")
        for rid in res["verified"]:
            op.commit_report(rid, by="verifier-1")

        # 6. LINK — claim->hypothesis with direction
        rids = list(reports.values())
        re.link_evidence(h1, rids[2], "supports")   # Apntly reviews
        re.link_evidence(h2, rids[0], "supports")   # booking/response data
        re.link_evidence(h2, rids[1], "supports")   # missed-call analysis
        for h in (h1, h2, h3):
            print(f"[board] h{h}: {re.evaluate_hypothesis(h)}")

        # 7. SYNTHESIZE + SCORE
        d = re.synthesize(cid)
        print(f"[deliverable] {d['answer']}")
        print(f"[unknowns] {d['unknowns']}")
        print(f"[score] {op.score_episode(vid)}")
        print(f"[audit] {len(op.event_log())} events in "
              f"{os.path.abspath(DB)}")
    finally:
        op.db.close()


def _existing_vid(op):
    return op.db.execute(
        "SELECT id FROM ventures WHERE name='reply-time'").fetchone()[0]


if __name__ == "__main__":
    main()
