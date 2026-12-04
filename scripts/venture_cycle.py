"""Operator CLI for one real venture decision cycle.

This is the missing half of Gate 1: the workspace API existed, but using
it required writing Python. This script walks a real decision through the
full loop from the terminal -- evidence in, experiment drafted against
that evidence, operator review, draft artifacts, realized result out.
Every step appends to a hash-chained audit log; nothing here can act on
the outside world.

    PYTHONPATH=. python scripts/venture_cycle.py init \
        --venture acme-widgets --business-type ecommerce
    PYTHONPATH=. python scripts/venture_cycle.py evidence \
        --venture acme-widgets --claim "3 of 5 buyers said stockouts cost them a weekend" \
        --source-id "call-notes-2025-01-14" --observed-at 2025-01-14 \
        --known-at 2025-01-14 --basis observed
    PYTHONPATH=. python scripts/venture_cycle.py propose \
        --venture acme-widgets --hypothesis "Buyers will pay a $99 deposit" \
        --metric deposit_conversion --predicted 0.15 --cost-cap 200 \
        --stop-rule "stop after 30 checkout visits or $200 spend" \
        --alternatives "do nothing|lower price|different segment" \
        --evidence <evidence-id>
    PYTHONPATH=. python scripts/venture_cycle.py brief \
        --venture acme-widgets --proposal <id> --cash 12000 --burn 800
    PYTHONPATH=. python scripts/venture_cycle.py review \
        --venture acme-widgets --proposal <id> --reviewer peterson \
        --approve --budget 150
    PYTHONPATH=. python scripts/venture_cycle.py artifact \
        --venture acme-widgets --proposal <id> --kind outreach \
        --request-id outreach-v1 --content-file email.txt
    PYTHONPATH=. python scripts/venture_cycle.py result \
        --venture acme-widgets --proposal <id> --value 0.11 \
        --source-id "stripe-dashboard-2025-02-01" \
        --observed-at 2025-02-01 --known-at 2025-02-01
    PYTHONPATH=. python scripts/venture_cycle.py report --venture acme-widgets
"""

import argparse
import json
import os
import sys

from aean.memory import VentureWorkspace


def _ws(args) -> VentureWorkspace:
    os.makedirs(args.dir, exist_ok=True)
    return VentureWorkspace(os.path.join(args.dir, f"{args.venture}.jsonl"),
                            venture_id=args.venture,
                            business_type=getattr(args, "business_type",
                                                  None))


def _emit(event: dict):
    print(json.dumps({"id": event["id"], "kind": event["kind"],
                      "basis": event.get("basis")}, indent=2))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dir", default="ventures",
                    help="workspace directory (local files only)")
    ap.add_argument("--kernel-db", default=None,
                    help="after a successful command, reconcile the "
                         "workspace into this kernel SQLite db (draft "
                         "reports + artifacts pointing back to the "
                         "jsonl event hashes; idempotent)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("init")
    p.add_argument("--venture", required=True)
    p.add_argument("--business-type", required=True,
                   choices=["b2b_software", "service", "ecommerce",
                            "generic"])

    p = sub.add_parser("evidence")
    p.add_argument("--venture", required=True)
    p.add_argument("--claim", required=True)
    p.add_argument("--source-id", required=True,
                   help="where this came from (call notes, dashboard, ...)")
    p.add_argument("--observed-at", required=True, help="YYYY-MM-DD")
    p.add_argument("--known-at", required=True, help="YYYY-MM-DD")
    p.add_argument("--basis", required=True,
                   choices=sorted(VentureWorkspace.EVIDENCE_BASIS))

    p = sub.add_parser("reviews")
    p.add_argument("--venture", required=True)
    p.add_argument("--source-id", required=True,
                   help="stable id of the source page/export")
    p.add_argument("--observed-at", required=True, help="YYYY-MM-DD")
    p.add_argument("--known-at", required=True, help="YYYY-MM-DD")
    p.add_argument("--file", required=True,
                   help="JSON list of reviews: [{text, rating?, date?,"
                        " url?, author_ref?}, ...]")
    p.add_argument("--consent-basis", default="public_post",
                   choices=["public_post", "operator_interview",
                            "consented_export"])
    p.add_argument("--record-coding", action="store_true",
                   help="append a typed aggregate coding event "
                        "(responsiveness_mention_rate, inferred) so the "
                        "reviewer can ground on it")

    p = sub.add_parser("propose")
    p.add_argument("--venture", required=True)
    p.add_argument("--hypothesis", required=True)
    p.add_argument("--metric", required=True)
    p.add_argument("--predicted", type=float, required=True,
                   help="predicted metric value in [0,1]")
    p.add_argument("--cost-cap", type=float, required=True)
    p.add_argument("--stop-rule", required=True)
    p.add_argument("--alternatives", required=True,
                   help="pipe-separated alternatives considered")
    p.add_argument("--evidence", nargs="+", required=True,
                   help="evidence ids (at least one observed/reported)")
    p.add_argument("--what-would-change", required=True,
                   help="the observation that would change this decision")
    p.add_argument("--failure-modes", required=True,
                   help="pipe-separated ways this could fail")
    p.add_argument("--permissions", required=True,
                   help="pipe-separated permissions the action needs "
                        "(use 'none' if none)")
    p.add_argument("--provenance", default=None,
                   help="pipe-separated spine arm(s) that recommended "
                        "this proposal (e.g. 'founder_tick|belief_alerts')"
                        " — recorded on the proposal event for outcome "
                        "attribution")

    p = sub.add_parser("brief")
    p.add_argument("--venture", required=True)
    p.add_argument("--proposal", required=True)
    p.add_argument("--cash", type=float)
    p.add_argument("--burn", type=float)

    p = sub.add_parser("review")
    p.add_argument("--venture", required=True)
    p.add_argument("--proposal", required=True)
    p.add_argument("--reviewer", required=True)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--approve", action="store_true")
    g.add_argument("--reject", action="store_true")
    p.add_argument("--budget", type=float, default=0.0)
    p.add_argument("--acknowledge-stale", action="store_true",
                   help="confirm you re-read the brief after premise "
                        "evidence was corrected post-drafting")

    p = sub.add_parser("artifact")
    p.add_argument("--venture", required=True)
    p.add_argument("--proposal", required=True)
    p.add_argument("--kind", required=True,
                   choices=["product_spec", "outreach", "crm_note",
                            "finance_plan", "support_reply"])
    p.add_argument("--request-id", required=True,
                   help="idempotency key for this draft")
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--content")
    src.add_argument("--content-file")

    p = sub.add_parser("review-artifact")
    p.add_argument("--venture", required=True)
    p.add_argument("--artifact", required=True)
    p.add_argument("--reviewer", required=True)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--approve", action="store_true")
    g.add_argument("--reject", action="store_true")

    p = sub.add_parser("correct")
    p.add_argument("--venture", required=True)
    p.add_argument("--evidence", required=True)
    p.add_argument("--reason", required=True)
    p.add_argument("--replacement", default=None)
    p.add_argument("--corrected-by", default="operator")

    p = sub.add_parser("result")
    p.add_argument("--venture", required=True)
    p.add_argument("--proposal", required=True)
    p.add_argument("--value", type=float, required=True)
    p.add_argument("--source-id", required=True)
    p.add_argument("--observed-at", required=True)
    p.add_argument("--known-at", required=True)

    p = sub.add_parser("objective")
    p.add_argument("--venture", required=True)
    p.add_argument("--text", required=True,
                   help="natural-language entrepreneurial objective; the "
                        "objective pipeline generates the analysis — the "
                        "operator supplies no candidates")
    p.add_argument("--context", default=None,
                   help="optional JSON object of operator-supplied extraction "
                        "overrides (sector, customer_segment, goal_type)")

    p = sub.add_parser("propose-generated")
    p.add_argument("--venture", required=True)
    p.add_argument("--text", required=True,
                   help="the same objective text used for the objective command "
                        "(deterministic regeneration)")
    p.add_argument("--evidence", nargs="+", required=True,
                   help="evidence ids the operator actually collected against "
                        "the pipeline's evidence requirements")
    p.add_argument("--predicted", type=float, default=None,
                   help="preregistered metric prediction in [0,1]; default 0.5 "
                        "(maximum-uncertainty prior, explicitly labelled)")
    p.add_argument("--cost-cap", type=float, default=100.0)

    p = sub.add_parser("report")
    p.add_argument("--venture", required=True)

    args = ap.parse_args(argv)

    try:
        if args.cmd == "init":
            ws = _ws(args)
            print(f"workspace {ws.path} (venture {ws.venture_id}, "
                  f"{ws.business_type})")
        elif args.cmd == "evidence":
            _emit(_ws(args).add_evidence(
                args.claim, args.source_id, args.observed_at,
                args.known_at, args.basis))
        elif args.cmd == "reviews":
            from ops.review_intake import (ingest_reviews, coding_counts,
                                           record_coding)
            with open(args.file, encoding="utf-8") as f:
                revs = json.load(f)
            ws = _ws(args)
            evs = ingest_reviews(ws, revs, args.source_id,
                                 args.observed_at, args.known_at,
                                 consent_basis=args.consent_basis)
            out = {"ingested": len(evs), "coding": coding_counts(evs)}
            if args.record_coding:
                ce = record_coding(ws, evs,
                                   args.source_id + "#lexical-coding",
                                   args.known_at)
                out["coding_evidence_id"] = ce["id"]
            print(json.dumps(out, indent=2))
        elif args.cmd == "propose":
            _emit(_ws(args).draft_experiment(
                args.hypothesis, args.metric, args.predicted,
                args.cost_cap, args.stop_rule,
                args.alternatives.split("|"), args.evidence,
                what_would_change=args.what_would_change,
                failure_modes=args.failure_modes.split("|"),
                permissions_needed=[] if args.permissions == "none"
                else args.permissions.split("|"),
                provenance=({"sources": args.provenance.split("|")}
                            if args.provenance else None)))
        elif args.cmd == "brief":
            print(json.dumps(_ws(args).decision_brief(
                args.proposal, cash=args.cash,
                monthly_burn=args.burn), indent=2))
        elif args.cmd == "review":
            _emit(_ws(args).review_experiment(
                args.proposal, args.reviewer, args.approve, args.budget,
                acknowledge_stale=args.acknowledge_stale))
        elif args.cmd == "artifact":
            content = args.content
            if args.content_file:
                with open(args.content_file, encoding="utf-8") as f:
                    content = f.read()
            _emit(_ws(args).draft_artifact(
                args.proposal, args.kind, content, args.request_id))
        elif args.cmd == "review-artifact":
            _emit(_ws(args).review_artifact(
                args.artifact, args.reviewer, args.approve))
        elif args.cmd == "correct":
            _emit(_ws(args).correct_evidence(
                args.evidence, args.reason, args.replacement,
                corrected_by=args.corrected_by))
        elif args.cmd == "result":
            _emit(_ws(args).record_result(
                args.proposal, args.value, args.source_id,
                args.observed_at, args.known_at))
        elif args.cmd == "objective":
            from ops.objective_pipeline import run_pipeline
            import hashlib
            context = json.loads(args.context) if args.context else None
            result = run_pipeline(args.text, context=context)
            digest = hashlib.sha256(args.text.encode()).hexdigest()[:8]
            out_path = os.path.join(
                args.dir, f"{args.venture}.objective-{digest}.json")
            with open(out_path, "w", encoding="utf-8") as f:
                json.dump(result, f, indent=1)
            summary = {
                "analysis_file": out_path,
                "status": result["status"],
                "external_actions": 0,
                "advisory_only": True,
                "note": "generated analysis — not evidence, not a proposal",
            }
            if result["status"] == "complete":
                summary["recommendation"] = result["recommendation"]["recommendation"]
                summary["primary_action"] = result["recommendation"]["primary_action"]
                summary["blocking_unknowns"] = result["financial_assessment"]["blocking_unknowns"]
                summary["research_questions"] = [q["question"] for q in
                                                 result["research_questions"]]
                summary["evidence_requirements"] = [
                    {"id": r["requirement_id"], "type": r["evidence_type"],
                     "method": r["collection_method"]}
                    for r in result["evidence_requirements"]]
                summary["next_steps"] = [
                    "collect evidence per the requirements above, then record it: "
                    "venture_cycle.py evidence --venture %s --claim ... --basis observed" % args.venture,
                    "then draft the generated experiment against that evidence: "
                    "venture_cycle.py propose-generated --venture %s --text '<same objective>' "
                    "--evidence <ids>" % args.venture]
            else:
                summary["clarification_questions"] = result.get("clarification_questions")
            print(json.dumps(summary, indent=2))
        elif args.cmd == "propose-generated":
            from ops.objective_pipeline import run_pipeline
            result = run_pipeline(args.text)
            if result.get("status") != "complete":
                print(json.dumps({"rejected": "pipeline abstained — objective "
                                  "carries insufficient structure",
                                  "status": result["status"]}, indent=2))
                sys.exit(1)
            rec = result["recommendation"]
            exp = next((e for e in result["experiments"]
                        if e["alternative_action"] == rec["primary_action"]),
                       result["experiments"][0])
            predicted = args.predicted if args.predicted is not None else 0.5
            prediction_basis = ("operator_supplied" if args.predicted is not None
                                else "maximum_uncertainty_prior_generated")
            hypothesis = (result["hypotheses"][0]["claim"]
                          + f" [generated by objective pipeline; prediction basis: "
                            f"{prediction_basis}; numeric estimates are unvalidated priors]")
            ev = _ws(args).draft_experiment(
                hypothesis, "measured_signal", predicted, args.cost_cap,
                exp["stop_rule"],
                [a["action"] for a in result["alternatives"]
                 if a["action"] != exp["alternative_action"]][:3] or ["do nothing"],
                args.evidence,
                what_would_change=exp["what_would_change"],
                failure_modes=exp["failure_modes"],
                permissions_needed=exp["permissions_needed"],
                provenance={"sources": ["objective_pipeline"],
                            "pipeline_version": result["pipeline_version"],
                            "generated_not_operator_authored": True})
            _emit(ev)
        elif args.cmd == "report":
            print(json.dumps(_ws(args).report(), indent=2))
        if args.kernel_db:
            from ops import Operator
            from ops.jsonl_bridge import import_venture_workspace
            op = Operator(args.kernel_db)
            try:
                print(json.dumps({"kernel_import":
                                  import_venture_workspace(
                                      op, _ws(args).path)}, indent=2))
            finally:
                op.db.close()
    except ValueError as e:
        print(f"rejected: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
