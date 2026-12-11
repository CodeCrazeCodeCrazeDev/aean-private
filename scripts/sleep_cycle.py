"""Sleep cycle -- the offline consolidation phase for one venture.

Implements the wake/sleep split from the sleep-framework transfer
(docs/SLEEP_FRAMEWORK_TRANSFER.md) using only existing machinery. The
venture acts while awake; this script runs while input is stopped and
performs deterministic stages:

  1. reconcile   -- venture JSONL -> kernel store (draft-only, idempotent)
                    + post-import check: no missing artifacts, no
                    auto-verified reports
  2. attribute   -- pair logged predictions with realized outcomes
                    (workspace prediction errors + kernel report
                    provenance/status counts)
  2b. outcome    -- outcome-loop-v1 review: per-proposal lifecycle,
                    typed error bands, reopen recommendations,
                    approved-but-unclosed experiments (the
                    outcome-side control loop; read-only)
  2c. beliefs    -- per-field statistical belief summary: persistence,
                    EWMA, ridge delta, residual-CUSUM shift flag,
                    staleness; provenance bases preserved (read-only)
  3. consolidate -- MEM-X episodic -> semantic, epistemic floor
                    propagated, then a replay fidelity check on every
                    consolidation in scope
  4. rebuild     -- time-safe dataset export: kernel reports with
                    known_at <= --as-of only, provenance preserved
  5. candidate   -- OPTIONAL (--candidate): at most one eval_track
                    candidate arm; frozen arms untouched
  5b. self_dev   -- self-development-v1: read-only scan composing
                    venture viability, decision corpus, self-
                    improvement debt and capability coverage into a
                    ranked agenda for what the system should build
                    next (recommendations only)
  6. prune+report-- volatile-state recommendations only. Nothing is
                    deleted: the ledger and raw evidence are not the
                    transient tier.

No external actions, no promotions. The output is a report for the
operator; promotion decisions stay in eval_track's recommendations-only
channel.

    PYTHONPATH=. python scripts/sleep_cycle.py \
        --db data/kernel.sqlite --venture reply-time \
        --jsonl data/ventures/reply-time.jsonl
    PYTHONPATH=. python scripts/sleep_cycle.py \
        --db data/kernel.sqlite --venture reply-time --candidate gru --smoke
"""

import argparse
import json
import math
import os
import subprocess
import sys
import time
from dataclasses import asdict
from datetime import date, datetime, timezone

from belief.summary import metric_stream, summarize
from ops import Operator
from ops.jsonl_bridge import import_venture_workspace, reconcile
from ops.memory import MemorySystem

PROTOCOL = "sleep-cycle-v1"


def _venture_id(op: Operator, name: str | None, vid: int | None) -> int | None:
    if vid is not None:
        return vid
    if name is None:
        return None
    row = op.db.execute("SELECT id FROM ventures WHERE name=?",
                        (name,)).fetchone()
    return row["id"] if row else op.create_venture(name)


def stage_reconcile(op: Operator, jsonl_path: str | None,
                    venture_name: str | None) -> dict:
    if not jsonl_path:
        return {"skipped": "no --jsonl workspace log given"}
    try:
        imp = import_venture_workspace(op, jsonl_path, venture_name)
    except (OSError, TypeError, ValueError) as exc:
        # A failed import must not kill the cycle: reconcile() still
        # produces its bounded check report and the operator sees why.
        imp = {"ok": False, "error": f"import failed: {exc}"}
    rec = reconcile(op, jsonl_path)
    return {"import": imp, "check": rec,
            "ok": rec["ok"] and imp.get("ok", True) is not False}


def _open_workspace(jsonl_path: str | None):
    """Open --jsonl through the canonical LedgerView only.

    Returns (workspace, workspace_report, ledger_diag). A missing,
    unreadable, chain-broken, lifecycle-invalid or genesis-less ledger
    yields (None, None, diag) -- the cycle still reports every other
    stage and flags the ledger for operator review instead of crashing.
    """
    if not jsonl_path:
        return None, None, None
    from ops import ledger_read
    try:
        view = ledger_read.load(jsonl_path)
    except (OSError, UnicodeError) as exc:
        return None, None, {"path": jsonl_path, "ok": False,
                            "venture": None, "chain_ok": False,
                            "semantic_ok": False,
                            "verification_error":
                                f"ledger unreadable: {exc}"}
    diag = {"path": jsonl_path, "ok": view.ok,
            "venture": view.venture_id,
            "chain_ok": view.chain["ok"],
            "semantic_ok": view.semantic_verified,
            "verification_error": view.verification_error,
            "events": len(view.events),
            "warnings": view.warnings}
    if not view.ok or view.venture_id is None:
        diag["ok"] = False
        if view.ok:
            diag["verification_error"] = "ledger has no signed genesis"
        return None, None, diag
    try:
        from aean.memory import VentureWorkspace
        ws = VentureWorkspace(jsonl_path, venture_id=view.venture_id)
        return ws, ws.report(), diag
    except (OSError, ValueError) as exc:
        diag["ok"] = False
        diag["verification_error"] = (
            f"trusted ledger could not reopen: {exc}")
        return None, None, diag


def stage_attribute(op: Operator, vid: int | None,
                    ws_report: dict | None,
                    principal_id: str | None = None) -> dict:
    if vid is not None:
        op.require_tenant_read(vid, principal_id, "research")
    sc, args = (" WHERE venture_id=?", [vid]) if vid is not None else ("", [])
    by_prov, by_status = {}, {}
    for r in op.db.execute(
            "SELECT provenance, COUNT(*) c FROM reports" + sc +
            " GROUP BY provenance", args):
        by_prov[r["provenance"]] = r["c"]
    for r in op.db.execute(
            "SELECT status, COUNT(*) c FROM reports" + sc +
            " GROUP BY status", args):
        by_status[r["status"]] = r["c"]
    out = {"reports_by_provenance": by_prov,
           "reports_by_status": by_status,
           "basis": "observed" if by_status.get("verified") else
                    "reported_by_source"}
    if ws_report is not None:
        out["prediction_errors"] = ws_report["prediction_errors"]
        out["experiments_with_results"] = \
            ws_report["experiments_with_results"]
    return out


def stage_outcome(ws) -> dict:
    """Outcome-side control: lifecycle + typed attribution + reopen
    recommendations for every proposal. Read-only -- `reopen_on_outcome`
    stays an explicit write (scripts/outcome_loop.py --apply)."""
    if ws is None:
        return {"skipped": "no --jsonl workspace log given"}
    return ws.outcome_review()


def stage_beliefs(ws, today: date | None) -> dict:
    """Statistical belief layer: per-field persist/EWMA/ridge-delta +
    residual-CUSUM over every dated numeric observation in the ledger
    (evidence fields, results, outcome metrics). Read-only; the flag is
    a hint for the operator, not a gate."""
    if ws is None:
        return {"skipped": "no --jsonl workspace log given"}
    # Real ledgers legitimately carry non-numeric payload fields —
    # author refs, coded reply classes, 'unclear' codings, supersedes
    # ids. The strict metric_stream default raises on all of them; an
    # empty declared set skips payload while keeping every numeric obs.
    # Skipped names stay visible so corrupted numerics can't hide.
    def fields(e):
        value = e.get("fields")
        return value if isinstance(value, dict) else {}

    malformed_field_events = [
        e.get("id") for e in ws.events
        if e.get("kind") == "evidence"
        and e.get("fields") is not None
        and not isinstance(e.get("fields"), dict)]
    stream_events = [
        e for e in ws.events
        if e.get("kind") != "evidence"
        or e.get("fields") is None
        or isinstance(e.get("fields"), dict)]
    payload = sorted({
        name
        for e in stream_events if e.get("kind") == "evidence"
        for name, entry in fields(e).items()
        if not isinstance(entry, dict)
        or not isinstance(entry.get("value"), (int, float))
        or isinstance(entry.get("value"), bool)
        or not math.isfinite(entry.get("value"))})
    try:
        table = summarize(metric_stream(stream_events, set()), today=today)
    except ValueError as exc:
        return {"fields": {}, "shifted": [], "stale": [],
                "non_numeric_fields_skipped": payload,
                "malformed_field_events": malformed_field_events,
                "error": f"metric stream failed: {exc}"}
    return {"fields": {name: asdict(s) for name, s in table.items()},
            "shifted": sorted(n for n, s in table.items() if s.shifted),
            "stale": sorted(n for n, s in table.items() if s.stale),
            "non_numeric_fields_skipped": payload,
            "malformed_field_events": malformed_field_events}


def stage_marketplace(mdir: str) -> dict:
    """marketplace-v1 catalog health for the consolidation pass:
    package states, invalidating claims, listed packages whose
    evidence deps went stale, open disputes, WO/quote counts.
    Read-only; absent catalogs report skipped, never fail the cycle."""
    import os
    from ops.claim_graph import ClaimStore, INVALIDATING
    from ops.disputes import DisputeRegistry
    from ops.package_registry import PackageRegistry
    from ops.quotes import QuoteRegistry
    from ops.work_orders import WorkOrderRegistry

    out = {"dir": mdir, "present": os.path.isdir(mdir), "errors": []}
    if not out["present"]:
        out["skipped"] = "no marketplace catalog"
        return out
    j = lambda n: os.path.join(mdir, n)  # noqa: E731

    claims = None
    if os.path.exists(j("claims.json")):
        try:
            claims = ClaimStore.load(j("claims.json"))
            out["claims_invalidating"] = sum(
                1 for c in claims._claims.values()
                if c["status"] in INVALIDATING)
        except Exception as e:  # noqa: BLE001 — report, don't crash
            out["errors"].append({"file": "claims.json",
                                  "error": str(e)[:160]})

    if os.path.exists(j("packages.json")):
        try:
            pkgs = PackageRegistry.load(j("packages.json"),
                                        claims=claims)
            by_state, stale = {}, []
            for e in pkgs.list():
                by_state[e["state"]] = by_state.get(e["state"], 0) + 1
                if e["state"] == "listed":
                    s = pkgs.staleness(e["package_id"], e["version"])
                    if s["stale"]:
                        stale.append({
                            "package": f"{e['package_id']}"
                                       f"@v{e['version']}",
                            "stale": [c["claim_id"]
                                      for c in s["stale"]]})
            out["packages_by_state"] = by_state
            out["listed_with_stale_deps"] = stale
        except Exception as e:  # noqa: BLE001
            out["errors"].append({"file": "packages.json",
                                  "error": str(e)[:160]})

    for name, cls, field, key in (
            ("work_orders.json", WorkOrderRegistry, "state",
             "work_orders_by_state"),
            ("quotes.json", QuoteRegistry, "status",
             "quotes_by_status")):
        if not os.path.exists(j(name)):
            continue
        try:
            reg = cls.load(j(name))
            counts = {}
            for r in reg.list():
                v = r.get(field, "?")
                counts[v] = counts.get(v, 0) + 1
            out[key] = counts
        except Exception as e:  # noqa: BLE001
            out["errors"].append({"file": name,
                                  "error": str(e)[:160]})

    if os.path.exists(j("disputes.json")):
        try:
            disp = DisputeRegistry.load(j("disputes.json"))
            out["disputes"] = {"open": len(disp.list("open"))}
        except Exception as e:  # noqa: BLE001
            out["errors"].append({"file": "disputes.json",
                                  "error": str(e)[:160]})
    return out


def _auto_claim(cluster: list[dict], shared: set) -> str:
    """A mechanical, non-invented claim: it describes the grouping,
    nothing more."""
    return ("sleep-cycle cluster: %d episodes sharing terms [%s]" %
            (len(cluster), ", ".join(sorted(shared)[:8])))


def stage_consolidate(op: Operator, vid: int | None,
                      max_clusters: int = 4,
                      principal_id: str | None = None) -> dict:
    """Cluster unconsolidated episodic memories by shared significant
    tokens and consolidate clusters of >=2. Claims are mechanically
    generated from the shared terms -- the semantic memory states what
    the cluster literally shares; epistemic floor propagation keeps a
    counterfactual/proxy source from upgrading the result."""
    if vid is not None:
        op.require_tenant_access(vid, principal_id, "research:write", 1)
    mem = MemorySystem(op, vid, principal_id=principal_id)
    done = set()
    for c in op.db.execute("SELECT episode_ids FROM consolidations"):
        done.update(json.loads(c["episode_ids"]))
    episodes = [r for r in mem._visible_rows()
                if r["mclass"] == "episodic"
                and r["id"] not in done
                and r["epistemic"] not in
                ("deprecated", "rejected", "contradicted", "missing")
                and (r["valid_until"] is None
                     or r["valid_until"] > time.time())]
    clusters: list[dict] = []
    for ep in episodes:
        toks = MemorySystem._sig_tokens(ep["content"])
        placed = False
        for cl in clusters:
            if len(toks & cl["shared"]) >= 2:
                cl["members"].append(ep)
                cl["shared"] &= toks or cl["shared"]
                placed = True
                break
        if not placed:
            clusters.append({"members": [ep], "shared": set(toks)})
    consolidated = []
    for cl in [c for c in clusters if len(c["members"]) >= 2
               ][:max_clusters]:
        sid = mem.consolidate(
            [e["id"] for e in cl["members"]],
            _auto_claim(cl["members"], cl["shared"]))
        consolidated.append({"semantic_id": sid,
                             "episodes": len(cl["members"]),
                             "terms": sorted(cl["shared"])[:8]})
    fidelity = mem.consolidation_fidelity()
    return {"new_consolidations": consolidated,
            "unclustered_episodes": sum(
                1 for c in clusters if len(c["members"]) < 2),
            "fidelity": fidelity,
            "fidelity_ok": all(f["ok"] for f in fidelity)}


def stage_rebuild(op: Operator, vid: int | None, as_of: float | None,
                  dataset_dir: str,
                  principal_id: str | None = None) -> dict:
    """Time-safe dataset: only reports knowable at --as-of. Provenance
    and status ride along; nothing is re-labeled."""
    if vid is not None:
        op.require_tenant_read(vid, principal_id, "research")
    cutoff = as_of if as_of is not None else time.time()
    sc, args = (" AND venture_id=?", [vid]) if vid is not None else ("", [])
    rows = [dict(r) for r in op.db.execute(
        "SELECT id,venture_id,claim,provenance,confidence,status,"
        "known_at,created_at FROM reports WHERE "
        "(known_at IS NULL OR known_at<=?)" + sc +
        " ORDER BY known_at, id", [cutoff] + args)]
    withheld = op.db.execute(
        "SELECT COUNT(*) c FROM reports WHERE known_at>?" + sc,
        [cutoff] + args).fetchone()["c"]
    os.makedirs(dataset_dir, exist_ok=True)
    stamp = datetime.fromtimestamp(cutoff, timezone.utc).date().isoformat()
    path = os.path.join(dataset_dir, f"reports-asof-{stamp}.jsonl")
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, sort_keys=True) + "\n")
    return {"path": path, "rows": len(rows),
            "withheld_future": withheld, "as_of": stamp}


def stage_candidate(candidate_kind: str | None, smoke: bool) -> dict:
    if not candidate_kind:
        return {"skipped": "candidate evaluation runs through "
                "eval_track.py out-of-band; pass --candidate KIND "
                "to run one arm"}
    cmd = [sys.executable,
           os.path.join(os.path.dirname(__file__), "eval_track.py"),
           "candidate", "--train", "--kind", candidate_kind]
    if smoke:
        cmd.append("--smoke")
    proc = subprocess.run(cmd, capture_output=True, text=True)
    return {"kind": candidate_kind, "returncode": proc.returncode,
            "tail": proc.stdout.strip().splitlines()[-5:],
            "note": "run is preserved under data/eval_track/runs/; "
                    "promotion remains a recommendation, never applied"}


def stage_self_development(ventures_dir: str, kernel_db: str,
                           marketplace_dir: str | None = None) -> dict:
    """self-development-v1: the machine's own read-only agenda —
    venture viability ladder, decision-corpus gate progress,
    self-improvement debt, capability coverage and marketplace
    review-queue hygiene composed into ranked p0/p1/p2 work items.
    Recommends only; mutates nothing."""
    from ops.self_development import scan
    return scan(ventures_dir, kernel_db=kernel_db,
                marketplace_dir=marketplace_dir)


def stage_prune(mem: MemorySystem, bottom_n: int = 5) -> dict:
    """Volatile-tier report ONLY. The sleep paper prunes parameters;
    AEAN's transient tier is scratch/context -- the ledger and raw
    evidence are never pruned."""
    return {"integrity": mem.integrity_audit(),
            "lowest_retention": mem.decay_report()[:bottom_n],
            "deletions": 0,
            "note": "recommendations only -- operator decides what "
                    "volatile state to drop"}


def run(args) -> dict:
    op = Operator(args.db)
    try:
        ws, ws_report, ledger_diag = _open_workspace(args.jsonl)
        rec = stage_reconcile(op, args.jsonl, args.venture)
        vid = _venture_id(op, args.venture, args.venture_id)
        if vid is None and rec.get("import"):
            vid = rec["import"].get("venture_id")
        as_of = (datetime.fromisoformat(args.as_of).timestamp()
                 if args.as_of else None)
        beliefs_today = (date.fromisoformat(args.as_of) if args.as_of
                         else date.today())
        report = {
            "protocol": PROTOCOL, "venture": args.venture,
            "venture_id": vid,
            "ts": datetime.now(timezone.utc).isoformat(),
            "ledger": ledger_diag,
            "stages": {
                "reconcile": rec,
                "attribute": stage_attribute(op, vid, ws_report,
                                             getattr(args, "principal",
                                                   None)),
                "outcome": stage_outcome(ws),
                "beliefs": stage_beliefs(ws, beliefs_today),
                "marketplace": stage_marketplace(
                    getattr(args, "marketplace", "data/marketplace")),
                "consolidate": stage_consolidate(
                    op, vid, args.max_clusters,
                    getattr(args, "principal", None)),
                "rebuild": stage_rebuild(op, vid, as_of,
                                         args.dataset_dir,
                                         getattr(args, "principal",
                                               None)),
                "candidate": stage_candidate(args.candidate, args.smoke),
                "self_development": stage_self_development(
                    getattr(args, "ventures_dir", "data/ventures"),
                    args.db,
                    getattr(args, "marketplace", "data/marketplace")),
                "prune": stage_prune(MemorySystem(
                    op, vid,
                    principal_id=getattr(args, "principal", None))),
            },
            "external_actions": 0,
        }
        reasons = []
        if ledger_diag is not None and not ledger_diag["ok"]:
            reasons.append("venture ledger untrusted: "
                           + str(ledger_diag["verification_error"]))
        if rec.get("ok") is False:
            reasons.append("reconcile check failed")
        oc = report["stages"]["outcome"]
        if oc.get("reopen_recommendations"):
            reasons.append("reopen recommended: " + ", ".join(
                r["proposal_id"] for r in oc["reopen_recommendations"]))
        if oc.get("awaiting_outcome"):
            reasons.append("approved proposals awaiting outcome: "
                           + ", ".join(p["proposal_id"]
                                       for p in oc["awaiting_outcome"]))
        bel = report["stages"]["beliefs"]
        if bel.get("shifted"):
            reasons.append("shifted metric(s): " + ", ".join(bel["shifted"]))
        if bel.get("stale"):
            reasons.append("stale metric(s): " + ", ".join(bel["stale"]))
        mkt = report["stages"]["marketplace"]
        if mkt.get("claims_invalidating"):
            reasons.append(f"marketplace: {mkt['claims_invalidating']} "
                           "invalidating claims")
        if mkt.get("listed_with_stale_deps"):
            reasons.append("marketplace: listed packages with stale "
                           "evidence deps: " + ", ".join(
                               p["package"]
                               for p in mkt["listed_with_stale_deps"]))
        if mkt.get("errors"):
            reasons.append("marketplace catalog errors")
        cons = report["stages"]["consolidate"]
        if not cons["fidelity_ok"]:
            reasons.append("consolidation fidelity failure")
        integ = report["stages"]["prune"]["integrity"]
        if integ["contradicted_open"]:
            reasons.append("open contradictions: "
                           + str(integ["contradicted_open"]))
        cand = report["stages"]["candidate"]
        if cand.get("returncode", 0) != 0:
            reasons.append("candidate run failed")
        sd = report["stages"]["self_development"]
        for item in sd.get("agenda", []):
            if item.get("priority") == "p0":
                reasons.append("self-development p0: " + item["id"])
        if reasons:
            report["recommendation"] = "operator_review"
            report["reasons"] = reasons
        elif args.candidate:
            report["recommendation"] = ("operator_review: candidate arm "
                                        "completed; see eval_track report")
            report["reasons"] = []
        else:
            report["recommendation"] = "no_action"
            report["reasons"] = []
        return report
    finally:
        op.db.close()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", required=True, help="kernel SQLite path")
    ap.add_argument("--venture", default=None,
                    help="venture name (created if missing)")
    ap.add_argument("--venture-id", type=int, default=None)
    ap.add_argument("--principal", default=None,
                    help="executing principal id — required on "
                         "tenant-owned ventures")
    ap.add_argument("--jsonl", default=None,
                    help="venture workspace JSONL to reconcile first")
    ap.add_argument("--as-of", default=None,
                    help="YYYY-MM-DD knowledge cutoff for the dataset "
                         "export (default: now)")
    ap.add_argument("--dataset-dir", default="data/datasets")
    ap.add_argument("--marketplace", default="data/marketplace",
                    help="catalog dir for the marketplace health "
                         "stage (absent dir = skipped)")
    ap.add_argument("--ventures-dir", default="data/ventures",
                    help="venture ledger dir for the "
                         "self-development stage")
    ap.add_argument("--max-clusters", type=int, default=4,
                    help="cap on new auto-consolidations per cycle")
    ap.add_argument("--candidate", default=None,
                    choices=["gru", "mlp", "cont"], metavar="KIND",
                    help="run one eval_track candidate arm (long)")
    ap.add_argument("--smoke", action="store_true",
                    help="plumbing probe -- passed through to eval_track")
    ap.add_argument("--out", default=None,
                    help="report path (default: print only)")
    args = ap.parse_args(argv)
    if args.as_of:
        try:
            date.fromisoformat(args.as_of)
        except ValueError:
            ap.error(f"invalid --as-of: {args.as_of!r} "
                     "(expected YYYY-MM-DD)")
    report = run(args)
    text = json.dumps(report, indent=2, default=str)
    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)),
                    exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(text + "\n")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
