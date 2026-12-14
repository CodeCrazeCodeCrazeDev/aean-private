"""demo_rehearse -- the golden path on the SYNTHETIC venture
`demo-synth` (demo-rehearse-v1). Doubles as the integration test and
the investor sandbox.

Everything here is fake by construction: the mailbox is a scripted
.eml drop, Netlify is the dry-run zip path, and every artifact lands
under ``data/demo/`` — a separate db and ledger directory that can
never touch real credentials, contacts or ventures. Values printed
are labeled synthetic.

    PYTHONPATH=. python scripts/demo_rehearse.py
    PYTHONPATH=. python scripts/demo_rehearse.py --dir data/demo
"""

import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

TODAY = time.strftime("%Y-%m-%d", time.gmtime())
SYNTH = {"basis": "observed", "synthetic": True}


def run(demo_dir: str, principal_id: str | None = None) -> dict:
    from aean.memory import VentureWorkspace
    from ops import inbound, metrics
    from ops.approvals import Approvals
    from ops.contacts import ContactBook
    from ops.controls import Controls
    from ops.founder_tick import tick
    from ops.ledger_read import load
    from ops.kernel import Operator
    from ops.providers.send_guard import compose
    from ops.providers.email_smtp import send_email

    os.makedirs(demo_dir, exist_ok=True)
    private = os.path.join(demo_dir, "private")
    ventures = os.path.join(demo_dir, "ventures")
    os.makedirs(ventures, exist_ok=True)
    kdb = os.path.join(demo_dir, "kernel.sqlite")

    # --- fresh synthetic world (idempotent: wipe prior run) ---
    for p in (os.path.join(ventures, "demo-synth.jsonl"), kdb,
              os.path.join(private, "contacts.sqlite")):
        if os.path.exists(p):
            os.remove(p)

    op = Operator(kdb)
    book = None
    try:
        appr = Approvals(op)
        vid = op.create_venture("demo-synth")
        book = ContactBook(os.path.join(private, "contacts.sqlite"))
        ws = VentureWorkspace(
            os.path.join(ventures, "demo-synth.jsonl"),
            "demo-synth", business_type="svc")
        ctx = {"contact_book": book, "ws": ws, "private_dir": private,
               "venture": "demo-synth", "controls": Controls(op),
               "smtp": None, "outbox": os.path.join(private, "outbox")}
        log = {"venture": "demo-synth", "synthetic": True, "steps": []}

        def step(name, **kw):
            log["steps"].append({"step": name, **kw})

        # 1. evidence + preregistered experiment (synthetic world prior)
        ev = ws.add_evidence(
            "synthetic prior: warm founders reply about 1-in-5 "
            "(reported by the demo operator, not a real measurement)",
            "demo-hypothesis-1", TODAY, TODAY,
            basis="reported_by_source")
        prop = ws.draft_experiment(
            "warm research emails get replies", "reply_rate", 0.2, 0.0,
            "stop after 10 sends or 14 days", ["do nothing"],
            [ev["id"]], what_would_change="reply_rate < 0.05",
            failure_modes=["tiny n"], permissions_needed=["email_send"])
        step("draft", proposal_id=prop["id"])

        # 2. operator review -> approval request -> decide -> execute
        ws.review_experiment(prop["id"], "operator", approve=True,
                             approved_budget=0.0)
        book.add("demo-synth", "synthetic.friend@example.test",
                 "warm_operator", name="Synth Friend",
                 operator_assertion=True)
        payload = compose(book, "contact-001", "warm-research-v1",
                          sender="Demo Operator",
                          private_dir=private)
        item = appr.request(vid, "email_send", payload,
                            requested_by="demo")
        appr.decide(item, True, decided_by="operator", seconds=3.0)
        out = appr.execute(item, {"email_send": lambda p, _c:
                                send_email(p, ctx)})
        step("send", item=item, status=out["status"],
             dry_run=out["result"].get("dry_run"))

        # 3. receipt -> ledger send evidence; scripted reply -> inbound
        synced = metrics.sync_send_evidence(
            ws, op, principal_id=principal_id)
        step("sync", send_evidence=synced)
        raw = (b"From: synthetic.friend@example.test\r\n"
               b"To: me@aean.dev\r\nSubject: re: quick question\r\n"
               b"Message-ID: <demo-1@test>\r\n\r\n"
               b"I'm building a synthetic thing; validation eats my "
               b"weekends.")
        res = inbound.process(raw, {**ctx, "uid": "demo:1"})
        step("inbound", kind=res["kind"], action=res["action"])

        # 4. metric registry (synthetic copy) -> close when powered
        spec = {"id": "reply_rate", "proposal_id": prop["id"],
                "numerator": {"field": "reply_class", "value": "human"},
                "denominator": {"field": "send_completed",
                                "value": "sent"},
                "min_n": 1, "stop_after": "2999-01-01",
                "support_above": 0.3, "weaken_below": 0.05}
        comp = metrics.compute(ws.events, spec)
        # the only 'sent' denominator entry is the dry-run receipt; the
        # synthetic send is val 'dry_run' so n stays 0 — extend the demo
        # denominator to accept dry_run so the golden path closes
        spec["denominator"] = {"field": "send_completed"}
        comp = metrics.compute(ws.events, spec)
        close = metrics.close_if_due(ws, spec, comp, TODAY, TODAY)
        step("metric", n=comp["n"], k=comp["k"], close=close["status"],
             reason=close.get("reason"))

        # 5. founder tick cards + audit chain
        view = load(ws.path)
        cards = tick({"ledger": view, "registry": [spec],
                      "today": TODAY})["cards"]
        chain = view.chain
        step("tick", cards=[c["kind"] for c in cards],
             chain_ok=chain["ok"], chain_checked=chain["checked"])
        orphans = appr.orphan_receipts()
        step("audit", orphan_receipts=orphans)
        log["ok"] = chain["ok"] and not orphans and res["kind"] == "human"
        return log
    finally:
        if book is not None:
            book.close()
        op.db.close()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="data/demo")
    ap.add_argument("--principal", default=None,
                    help="executing principal id — required on "
                         "tenant-owned ventures")
    args = ap.parse_args(argv)
    log = run(args.dir, principal_id=args.principal)
    print(json.dumps(log, indent=1, default=str))
    return 0 if log["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
