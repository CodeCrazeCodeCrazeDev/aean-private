"""Self-improvement loop — capability discovery -> scientific
experimentation -> verified improvement -> deployment -> outcome
learning -> improvement-process learning.

Distinct from the research engine: research produces KNOWLEDGE; this
loop decides whether knowledge should CHANGE THE SYSTEM, and learns
from every experiment — including the ones that get rejected.

Key principles enforced in code:
- Capability gaps are first-class objects (observed vs target +
  failure mechanism), not just "last bug fixed"
- Candidates ranked by info-per-cost before any code changes
- Evaluation contracts are IMMUTABLE once locked — you cannot
  rewrite the test after seeing the result
- Capability Delta is a VECTOR — +reasoning -latency -safety is
  not automatically a win
- Collateral damage is measured: what did the change break that
  we weren't trying to fix?
- DO NOTHING is a first-class decision — a system compelled to
  change itself is dangerous
- Rejected experiments still teach: outcome recorded regardless
- Deployment is staged: candidate -> shadow/canary -> promote OR
  rollback — never straight to production
- The immutable control plane stays perpendicular: this module can
  never grant permissions
"""
from __future__ import annotations

import json
import hashlib
import math
import time

SI_SCHEMA = """
CREATE TABLE IF NOT EXISTS capabilities(
  name TEXT PRIMARY KEY, target REAL NOT NULL, current REAL,
  measured_at REAL);
CREATE TABLE IF NOT EXISTS capability_gaps(
  id INTEGER PRIMARY KEY, capability TEXT NOT NULL,
  observed REAL, target REAL, gap REAL, mechanism TEXT DEFAULT '',
  status TEXT DEFAULT 'open', created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS improvement_candidates(
  id INTEGER PRIMARY KEY, gap_id INTEGER NOT NULL,
  hypothesis TEXT NOT NULL, expected_gain REAL DEFAULT 0,
  confidence REAL DEFAULT 0.5, cost REAL DEFAULT 1.0,
  risk REAL DEFAULT 0.5, info_gain REAL DEFAULT 0.5,
  falsifiers TEXT DEFAULT '',
  status TEXT DEFAULT 'proposed', created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS eval_contracts(
  id INTEGER PRIMARY KEY, candidate_id INTEGER NOT NULL,
  capability TEXT NOT NULL, primary_metric TEXT NOT NULL,
  higher_is_better INTEGER DEFAULT 1, baseline REAL,
  min_delta REAL DEFAULT 0.0, min_samples INTEGER DEFAULT 1,
  secondary TEXT DEFAULT '[]', regression_set TEXT DEFAULT '[]',
  budget REAL DEFAULT 0, locked INTEGER DEFAULT 0,
  created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS canary_results(
  id INTEGER PRIMARY KEY, candidate_id INTEGER NOT NULL,
  metric TEXT NOT NULL, value REAL NOT NULL,
  n INTEGER DEFAULT 0, notes TEXT DEFAULT '',
  created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS delta_reports(
  id INTEGER PRIMARY KEY, candidate_id INTEGER NOT NULL,
  deltas TEXT NOT NULL, collateral TEXT NOT NULL,
  decision TEXT, notes TEXT, created_at REAL NOT NULL);
"""

CANDIDATE_STATES = ("proposed", "contracted", "experimenting",
                    "evaluated", "rejected", "canary", "promoted",
                    "rolled_back")


class SelfImproveLoop:
    def __init__(self, op, venture_id: int | None = None,
                 principal_id: str | None = None):
        self.op, self.vid = op, venture_id
        self.principal_id = principal_id
        op.db.executescript(SI_SCHEMA)
        op.db.executescript('''CREATE TABLE IF NOT EXISTS release_evaluations(
            candidate_id INTEGER PRIMARY KEY, scope TEXT NOT NULL, contract TEXT NOT NULL,
            digest TEXT NOT NULL, reviewed_cases TEXT, reviewer TEXT, review_seconds REAL,
            rollback_tested INTEGER DEFAULT 0);
            CREATE TABLE IF NOT EXISTS release_versions(scope TEXT PRIMARY KEY, version TEXT NOT NULL);''')
        if 'reviewed_result_hash' not in {r['name'] for r in op.db.execute('PRAGMA table_info(release_evaluations)')}:
            op.db.execute('ALTER TABLE release_evaluations ADD COLUMN reviewed_result_hash TEXT')
        cols = {r["name"] for r in op.db.execute(
            "PRAGMA table_info(eval_contracts)")}
        for col, ddl in (
                ("higher_is_better", "ALTER TABLE eval_contracts ADD "
                 "COLUMN higher_is_better INTEGER DEFAULT 1"),
                ("baseline", "ALTER TABLE eval_contracts ADD COLUMN "
                 "baseline REAL"),
                ("min_delta", "ALTER TABLE eval_contracts ADD COLUMN "
                 "min_delta REAL DEFAULT 0.0"),
                ("min_samples", "ALTER TABLE eval_contracts ADD "
                 "COLUMN min_samples INTEGER DEFAULT 1")):
            if col not in cols:
                op.db.execute(ddl)
        op.db.commit()

    def _authorize_write(self, action: str, level: int,
                         actor: str | None, *,
                         legacy_operator: bool = False) -> None:
        """Tenant gate for the release-control plane.

        ``venture_id=None`` is the operator-local scope and keeps legacy
        behavior.  On a bound venture the actor needs the action policy;
        an unowned venture in optional mode keeps the local path."""
        from .kernel import PermissionDenied
        if self.vid is None:
            if legacy_operator and actor != "operator":
                raise PermissionDenied("operator authority required")
            return
        decision = self.op.require_tenant_access(
            self.vid, actor, action, level)
        if decision["org_id"] is None and legacy_operator and \
                actor != "operator":
            raise PermissionDenied("operator authority required")

    def freeze_release(self, candidate_id, *, development_cases, heldout_cases,
                       baseline_version, candidate_version):
        """Freeze case identifiers and version pointers before measuring a change."""
        self._authorize_write("release:freeze", 2, self.principal_id)
        ec=self._contract(candidate_id)
        if not ec: raise PermissionError('lock evaluation metrics first')
        if self.op.db.execute('SELECT 1 FROM delta_reports WHERE candidate_id=?',(candidate_id,)).fetchone():
            raise PermissionError('freeze before inspecting candidate results')
        if self.op.db.execute('SELECT 1 FROM canary_results WHERE candidate_id=?',(candidate_id,)).fetchone():
            raise PermissionError('freeze before inspecting canary results')
        if not all(isinstance(x,str) and x.strip() for x in [baseline_version,candidate_version]):
            raise ValueError('baseline and candidate version references are required')
        if not development_cases or not heldout_cases or any(not isinstance(x,str) or not x for x in development_cases+heldout_cases):
            raise ValueError('nonempty development and held-out case identifiers required')
        if len(set(heldout_cases))!=len(heldout_cases) or set(development_cases)&set(heldout_cases):
            raise ValueError('held-out cases must be distinct and separate from development')
        if len(heldout_cases)<ec['min_samples']:
            raise ValueError('held-out case count is below min_samples')
        scope=str(self.vid) if self.vid is not None else 'operator-local'
        for r in self.op.db.execute('SELECT contract FROM release_evaluations WHERE scope=?',(scope,)):
            previous = json.loads(r['contract'])
            exposed = set(previous['heldout_cases']) | set(previous['development_cases'])
            if set(heldout_cases) & exposed:
                raise PermissionError('held-out cases were already used or exposed in development; use fresh cases')
        contract=json.dumps(dict(development_cases=development_cases,heldout_cases=heldout_cases,
            baseline_version=baseline_version,candidate_version=candidate_version,metrics=dict(ec)),sort_keys=True)
        with self.op._tx('release_evaluation_frozen','candidate',candidate_id):
            self.op.db.execute('INSERT INTO release_evaluations(candidate_id,scope,contract,digest) VALUES(?,?,?,?)',
                (candidate_id,scope,contract,hashlib.sha256(contract.encode()).hexdigest()))
            self.op.db.execute('INSERT OR IGNORE INTO release_versions VALUES(?,?)',(scope,baseline_version))

    def _release(self, candidate_id):
        row = self.op.db.execute('SELECT * FROM release_evaluations WHERE candidate_id=?', (candidate_id,)).fetchone()
        scope = str(self.vid) if self.vid is not None else 'operator-local'
        if not row or row['scope'] != scope:
            raise PermissionError('owned frozen release required')
        if hashlib.sha256(row['contract'].encode()).hexdigest() != row['digest']:
            raise PermissionError('release contract changed')
        return row

    def _result_hash(self, candidate_id):
        records = {table:[dict(r) for r in self.op.db.execute(
            f'SELECT * FROM {table} WHERE candidate_id=? ORDER BY id', (candidate_id,))]
            for table in ('canary_results','delta_reports')}
        if not records['canary_results']:
            raise PermissionError('review must follow measured canary results')
        return hashlib.sha256(json.dumps(records,sort_keys=True,allow_nan=False).encode()).hexdigest()

    def review_release(self, candidate_id, *, case_ids, reviewer, review_seconds, by='operator'):
        """Record human review of the frozen holdout; role labels are attestations."""
        self._authorize_write("release:review", 2, by, legacy_operator=True)
        row=self._release(candidate_id)
        result_hash=self._result_hash(candidate_id)
        c=json.loads(row['contract'])
        if set(case_ids)!=set(c['heldout_cases']) or len(case_ids)!=len(set(case_ids)):
            raise PermissionError('review must cover every frozen held-out case exactly once')
        if not reviewer or isinstance(review_seconds,bool) or not isinstance(review_seconds,(int,float)) or not math.isfinite(review_seconds) or review_seconds<=0:
            raise ValueError('actual reviewer and measured review time required')
        with self.op._tx('release_reviewed','candidate',candidate_id,reviewer):
            self.op.db.execute('UPDATE release_evaluations SET reviewed_cases=?,reviewer=?,review_seconds=?,reviewed_result_hash=? WHERE candidate_id=?',
                              (json.dumps(case_ids),reviewer,review_seconds,result_hash,candidate_id))

    def rehearse_rollback(self, candidate_id):
        """Exercise version-pointer restoration in a savepoint; no code deployment."""
        self._authorize_write("release:rehearse", 1, self.principal_id)
        row=self._release(candidate_id)
        c=json.loads(row['contract'])
        self.op.db.execute('SAVEPOINT rollback_rehearsal')
        try:
            self.op.db.execute('UPDATE release_versions SET version=? WHERE scope=?',(c['candidate_version'],row['scope']))
            self.op.db.execute('UPDATE release_versions SET version=? WHERE scope=?',(c['baseline_version'],row['scope']))
            assert self.op.db.execute('SELECT version FROM release_versions WHERE scope=?',(row['scope'],)).fetchone()[0]==c['baseline_version']
        finally:
            self.op.db.execute('ROLLBACK TO rollback_rehearsal'); self.op.db.execute('RELEASE rollback_rehearsal')
        with self.op._tx('rollback_rehearsed','candidate',candidate_id):
            self.op.db.execute('UPDATE release_evaluations SET rollback_tested=1 WHERE candidate_id=?',(candidate_id,))
        return {'restored':True,'scope':'local version pointer only; not deployed code'}

    # ---------- 1-2. capability sensing -> gaps ----------

    def record_capability(self, name: str, current: float,
                          target: float) -> int | None:
        """Sense a capability; a shortfall opens a gap object with the
        failure mechanism field empty until diagnosed."""
        self._authorize_write("improve:sense", 1, self.principal_id)
        self.op.db.execute(
            "INSERT OR REPLACE INTO capabilities(name,target,current,"
            "measured_at) VALUES(?,?,?,?)",
            (name, target, current, time.time()))
        gap = target - current
        gid = None
        if gap > 0:
            cur = self.op.db.execute(
                "INSERT INTO capability_gaps(capability,observed,"
                "target,gap,created_at) VALUES(?,?,?,?,?)",
                (name, current, target, gap, time.time()))
            gid = cur.lastrowid
        self.op.db.commit()
        return gid

    def triage_gaps(self, consequence: dict | None = None) -> list[dict]:
        """Rank open gaps by size x consequence [EST] — triage is
        impact-aware, not just 'latest failure'."""
        consequence = consequence or {}
        rows = self.op.db.execute(
            "SELECT * FROM capability_gaps WHERE status='open'").fetchall()
        return sorted(
            (dict(r) | {"triage": r["gap"] *
                        consequence.get(r["capability"], 0.5)}
             for r in rows),
            key=lambda r: -r["triage"])

    def diagnose(self, gap_id: int, mechanism: str) -> None:
        self.op.db.execute(
            "UPDATE capability_gaps SET mechanism=? WHERE id=?",
            (mechanism, gap_id))
        self.op.db.commit()

    # ---------- 3-5. competing hypotheses + info-gain gate ----------

    MAX_PENDING = 8

    def propose(self, gap_id: int, hypothesis: str,
                expected_gain: float = 0.0, confidence: float = 0.5,
                cost: float = 1.0, risk: float = 0.5,
                info_gain: float = 0.5,
                falsifiers: str = "") -> int:
        self._authorize_write("improve:propose", 1, self.principal_id)
        # improvement debt: unjudged proposals must not pile up
        # forever — force a verdict (decide/rollback) before queuing more
        pending = self.op.db.execute(
            "SELECT COUNT(*) c FROM improvement_candidates WHERE "
            "status IN ('proposed','contracted','canary')").fetchone()["c"]
        if pending >= self.MAX_PENDING:
            raise PermissionError(
                f"{pending} improvement candidates still open "
                f"(cap {self.MAX_PENDING}) — decide, reject or roll "
                "back before proposing more")
        cur = self.op.db.execute(
            "INSERT INTO improvement_candidates(gap_id,hypothesis,"
            "expected_gain,confidence,cost,risk,info_gain,falsifiers,"
            "created_at) VALUES(?,?,?,?,?,?,?,?,?)",
            (gap_id, hypothesis, expected_gain, confidence, cost,
             risk, info_gain, falsifiers, time.time()))
        self.op.db.commit()
        return cur.lastrowid

    @staticmethod
    def required_n(p0: float, effect: float, alpha: float = 0.05,
                   power: float = 0.8) -> int:
        """Conservative two-sided normal-approx sample size to detect
        `effect` on a binary metric at baseline rate p0. Contract
        min_samples should come from THIS, not a round number — n=6 was
        noise-level. Protocols with a preregistered directional analysis
        must declare and use a one-sided design explicitly."""
        if effect <= 0:
            raise ValueError("effect must be positive")
        from ops.power import required_n_two_proportions
        return required_n_two_proportions(p0, effect, alpha=alpha,
                                          power=power)

    @staticmethod
    def experiment_value(expected_decision_gain: float,
                         info_gain: float, cost: float,
                         risk: float) -> float:
        """The Information-Gain gate: B(100, 0.9) is not better than
        A(10, 0.8) by default — value scales with what we'd learn and
        what it decides, divided by what it costs and risks."""
        return expected_decision_gain * info_gain / (cost + risk)

    def rank_candidates(self, gap_id: int) -> list[dict]:
        rows = self.op.db.execute(
            "SELECT * FROM improvement_candidates WHERE gap_id=? AND "
            "status='proposed'", (gap_id,)).fetchall()
        return sorted(
            (dict(r) | {"value": self.experiment_value(
                r["expected_gain"], r["info_gain"],
                r["cost"], r["risk"])} for r in rows),
            key=lambda r: -r["value"])

    # ---------- 7. immutable evaluation contract ----------

    def lock_eval_contract(self, candidate_id: int, capability: str,
                           primary_metric: str,
                           higher_is_better: bool = True,
                           baseline: float | None = None,
                           min_delta: float = 0.0,
                           min_samples: int = 1,
                           secondary: list | None = None,
                           regression_set: list | None = None,
                           budget: float = 0.0) -> int:
        """The eval contract is written ONCE, then locked — changing
        the metric after seeing the result is how self-improvement
        lies to itself. Success is defined BEFORE the experiment:
        primary metric must beat `baseline` by `min_delta` in the
        declared direction, and every capability in regression_set
        must have been measured."""
        if self._contract(candidate_id) is not None:
            raise PermissionError('candidate already has a locked evaluation contract')
        cur = self.op.db.execute(
            "INSERT INTO eval_contracts(candidate_id,capability,"
            "primary_metric,higher_is_better,baseline,min_delta,"
            "min_samples,secondary,regression_set,budget,locked,"
            "created_at) VALUES(?,?,?,?,?,?,?,?,?,?,1,?)",
            (candidate_id, capability, primary_metric,
             int(higher_is_better), baseline, min_delta, min_samples,
             json.dumps(secondary or []),
             json.dumps(regression_set or []), budget, time.time()))
        changed = self.op.db.execute(
            "UPDATE improvement_candidates SET status='contracted' "
            "WHERE id=? AND status='proposed'", (candidate_id,))
        if changed.rowcount != 1:
            self.op.db.rollback()
            raise PermissionError(
                f"candidate {candidate_id} is no longer proposed")
        self.op.db.commit()
        return cur.lastrowid

    def _contract(self, candidate_id: int):
        return self.op.db.execute(
            "SELECT * FROM eval_contracts WHERE candidate_id=? "
            "ORDER BY id DESC LIMIT 1", (candidate_id,)).fetchone()

    def amend_eval_contract(self, contract_id: int, **fields) -> None:
        r = self.op.db.execute(
            "SELECT locked FROM eval_contracts WHERE id=?",
            (contract_id,)).fetchone()
        if r["locked"]:
            raise PermissionError(
                f"eval contract {contract_id} is locked")
        allowed = {"capability", "primary_metric", "secondary",
                   "regression_set", "budget"}
        for k, v in fields.items():
            if k not in allowed:
                raise ValueError(f"cannot amend {k}")
            self.op.db.execute(
                f"UPDATE eval_contracts SET {k}=? WHERE id=?",
                (json.dumps(v) if isinstance(v, list) else v,
                 contract_id))
        self.op.db.commit()

    # ---------- 7-8. capability delta + collateral damage ----------

    def report_delta(self, candidate_id: int, deltas: dict,
                     collateral: dict, notes: str = "") -> dict:
        """deltas: measured {capability: delta-vs-baseline} —
        REALIZED numbers, not expectations. collateral: the same for
        capabilities not targeted. If a locked eval contract exists it
        is enforced: direction, baseline+min_delta, and every required
        regression capability must have been measured — missing
        regressions make the result 'insufficient', not a guess."""
        ec = self._contract(candidate_id)
        regression = any(v < 0 for v in collateral.values())
        if ec is not None:
            cap = ec["capability"]
            if cap not in deltas:
                decision = "insufficient"     # primary not measured
            else:
                gain = (deltas[cap] if ec["higher_is_better"]
                        else -deltas[cap])
                required = set(json.loads(ec["regression_set"]))
                missing = required - set(collateral) - set(deltas)
                if missing:
                    decision = "insufficient"  # regressions unmeasured
                elif gain < ec["min_delta"]:
                    decision = "reject"        # below locked threshold
                elif regression:
                    decision = "mixed"
                else:
                    decision = "success"
            primary_gain = deltas.get(cap, 0.0)
        else:
            primary_gain = max(deltas.values(), default=0.0)
            if regression:
                decision = "mixed" if primary_gain > 0 else "reject"
            elif primary_gain > 0:
                decision = "success"
            elif any(v > 0 for v in deltas.values()):
                decision = "inconclusive"
            else:
                decision = "reject"
        self.op.db.execute(
            "INSERT INTO delta_reports(candidate_id,deltas,collateral,"
            "decision,notes,created_at) VALUES(?,?,?,?,?,?)",
            (candidate_id, json.dumps(deltas), json.dumps(collateral),
             decision, notes, time.time()))
        status = {"success": "evaluated", "mixed": "evaluated",
                  "inconclusive": "evaluated",
                  "insufficient": "evaluated",
                  "reject": "rejected"}[decision]
        changed = self.op.db.execute(
            "UPDATE improvement_candidates SET status=? WHERE id=? "
            "AND status IN ('proposed','contracted','evaluated','rejected')",
            (status, candidate_id))
        if changed.rowcount != 1:
            self.op.db.rollback()
            raise PermissionError(
                f"candidate {candidate_id} changed concurrently")
        self.op.db.commit()
        return {"decision": decision, "primary_gain": primary_gain,
                "regression": regression}

    # ---------- 11-14. do-nothing + staged deployment ----------

    def decide(self, candidate_id: int) -> str:
        """Evidence -> action: reject/inconclusive(gather)/success ->
        CANARY, never straight to promoted. No meaningful gain IS a
        decision — 'no_change' keeps the system stable."""
        r = self.op.db.execute(
            "SELECT decision FROM delta_reports WHERE candidate_id=? "
            "ORDER BY id DESC LIMIT 1", (candidate_id,)).fetchone()
        if r is None or r["decision"] == "insufficient":
            return "insufficient_evidence"
        if r["decision"] == "success":
            changed = self.op.db.execute(
                "UPDATE improvement_candidates SET status='canary' "
                "WHERE id=? AND status IN ('evaluated','canary')",
                (candidate_id,))
            if changed.rowcount != 1:
                self.op.db.rollback()
                raise PermissionError(
                    f"candidate {candidate_id} is not evaluated")
            self.op.db.commit()
            return "canary"
        return r["decision"]          # reject | mixed | inconclusive

    def record_canary(self, candidate_id: int, metric: str,
                      value: float, n: int = 0,
                      notes: str = "") -> None:
        """Measured result from the shadow/canary stage — promotion
        requires this to exist and to meet the locked contract."""
        if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or type(n) is not int or n < 0:
            raise ValueError('finite measurement and nonnegative integer sample count required')
        self.op.db.execute(
            "INSERT INTO canary_results(candidate_id,metric,value,n,"
            "notes,created_at) VALUES(?,?,?,?,?,?)",
            (candidate_id, metric, value, n, notes, time.time()))
        self.op.db.commit()

    def promote(self, candidate_id: int) -> None:
        """Only a canary with MEASURED results meeting the locked
        contract may promote — no skipping shadow stage, and vibes
        don't count."""
        r = self.op.db.execute(
            "SELECT status FROM improvement_candidates WHERE id=?",
            (candidate_id,)).fetchone()
        if r["status"] != "canary":
            raise PermissionError(
                f"candidate {candidate_id} is {r['status']}, "
                f"must pass through canary first")
        ec = self._contract(candidate_id)
        if ec is None:
            raise PermissionError(
                "no eval contract — promotion without a locked "
                "criterion is a bypass, not a shortcut")
        cr = self.op.db.execute(
            "SELECT value,n FROM canary_results WHERE candidate_id=?"
            " AND metric=? ORDER BY id DESC LIMIT 1",
            (candidate_id, ec["primary_metric"])).fetchone()
        if cr is None:
            raise PermissionError(
                "no measured canary result for the locked "
                "primary metric")
        if cr["n"] < ec["min_samples"]:
            raise PermissionError(
                f"canary n={cr['n']} below contract min_samples="
                f"{ec['min_samples']} — a zero-sample canary is "
                f"not evidence")
        base = ec["baseline"] or 0.0
        ok = (cr["value"] - base >= ec["min_delta"]
              if ec["higher_is_better"]
              else base - cr["value"] >= ec["min_delta"])
        if not ok:
            raise PermissionError(
                f"canary {cr['value']} fails locked contract "
                f"(baseline={base}, min_delta={ec['min_delta']}, "
                f"higher_is_better={ec['higher_is_better']})")
        # measured regression checks at canary stage too — a pass on
        # the primary metric with unmeasured OR FAILED collateral is
        # not a pass: each required regression needs >= min_samples
        # and a non-negative measured delta.
        required = set(json.loads(ec["regression_set"]))
        measured = {}
        for r2 in self.op.db.execute(
                "SELECT metric,value,n FROM canary_results WHERE "
                "candidate_id=? ORDER BY id", (candidate_id,)):
            measured[r2["metric"]] = r2   # latest row per metric
        missing = required - set(measured)
        if missing:
            raise PermissionError(
                f"canary missing regression measurements: "
                f"{sorted(missing)}")
        for metric in sorted(required):
            row = measured[metric]
            if row["n"] < ec["min_samples"]:
                raise PermissionError(
                    f"canary regression '{metric}' has n={row['n']} "
                    f"< min_samples={ec['min_samples']}")
            if row["value"] < 0:
                raise PermissionError(
                    f"canary regression '{metric}' measured "
                    f"{row['value']} < 0 — promoting a regression "
                    "is how self-improvement rots")
        release=self._release(candidate_id)
        if not release['reviewer'] or not release['rollback_tested']:
            raise PermissionError('promotion requires frozen held-out evaluation, actual review and rollback rehearsal')
        if release['reviewed_result_hash'] != self._result_hash(candidate_id):
            raise PermissionError('results changed since review; inspect the current results before promotion')
        if hashlib.sha256(release['contract'].encode()).hexdigest()!=release['digest']:
            raise PermissionError('release evaluation contract changed')
        c=json.loads(release['contract'])
        if dict(ec)!=c['metrics']: raise PermissionError('frozen evaluation metrics changed')
        with self.op._tx('local_release_promoted','candidate',candidate_id):
            changed=self.op.db.execute('UPDATE release_versions SET version=? WHERE scope=? AND version=?',
                (c['candidate_version'],release['scope'],c['baseline_version']))
            if changed.rowcount!=1: raise PermissionError('baseline changed; reevaluate before promotion')
            promoted=self.op.db.execute("UPDATE improvement_candidates SET status='promoted' WHERE id=? AND status='canary'",(candidate_id,))
            if promoted.rowcount!=1: raise PermissionError(f'candidate {candidate_id} is no longer a canary')

    def rollback(self, candidate_id: int, reason: str = "") -> None:
        release=self.op.db.execute('SELECT * FROM release_evaluations WHERE candidate_id=?',(candidate_id,)).fetchone()
        if release: release = self._release(candidate_id)
        with self.op._tx('local_release_rolled_back','candidate',candidate_id,reason=reason):
            if release:
                c=json.loads(release['contract'])
                changed=self.op.db.execute('UPDATE release_versions SET version=? WHERE scope=? AND version=?',
                    (c['baseline_version'],release['scope'],c['candidate_version']))
                if changed.rowcount!=1: raise PermissionError('a different release is active; do not overwrite it')
            rolled=self.op.db.execute("UPDATE improvement_candidates SET status='rolled_back' WHERE id=? AND status IN ('canary','promoted')",(candidate_id,))
            if rolled.rowcount!=1: raise PermissionError(f'candidate {candidate_id} is not canary/promoted')

    # ---------- 9-12. research debt + meta-improvement ----------

    def research_debt(self) -> dict:
        """Unresolved uncertainty the system is carrying — counts,
        not vibes. Tables owned by other layers (research engine)
        are counted when present, absent otherwise."""
        tables = {r["name"] for r in self.op.db.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        def n(table, q):
            # Absent table = honest zero (subsystem not deployed); a
            # present table that errors must propagate — a fabricated
            # 0 would silently under-report real debt.
            if table not in tables:
                return 0
            return self.op.db.execute(q).fetchone()["n"]
        return {"hypotheses_total": n(
                    "hypotheses",
                    "SELECT COUNT(*) AS n FROM hypotheses"),
                "unverified_reports": n(
                    "reports",
                    "SELECT COUNT(*) AS n FROM reports WHERE "
                    "status='draft'"),
                "open_gaps": n(
                    "capability_gaps",
                    "SELECT COUNT(*) AS n FROM capability_gaps WHERE "
                    "status='open'"),
                "unresolved_attacks": n(
                    "attacks",
                    "SELECT COUNT(*) AS n FROM attacks WHERE "
                    "status='unresolved' AND hypothesis_id IS NOT NULL")}

    def improvement_policy(self) -> dict:
        """Meta-improvement: which kinds of candidates promote vs
        reject — the seed for improving the improvement process."""
        rows = self.op.db.execute(
            "SELECT status,risk,cost FROM improvement_candidates"
            ).fetchall()
        out = {"promoted": 0, "rejected": 0, "rolled_back": 0,
               "total": len(rows),
               "mean_risk_of_rejected": None}
        risks = [r["risk"] for r in rows if r["status"] == "rejected"]
        for r in rows:
            if r["status"] in out:
                out[r["status"]] += 1
        if risks:
            out["mean_risk_of_rejected"] = sum(risks) / len(risks)
        return out

    # ---------- self-improvement memory (SIM-style problem view) ----------

    def gap_history(self, capability: str) -> dict:
        """The recurring-problem entry for one capability: every gap
        opened for it plus every attempt against it, in order —
        rationale (hypothesis), predicted (expected_gain), observed
        (delta report + decision). Read-only; the intake and any
        proposer should consult this before drafting a new attempt —
        an attempt that was already rejected must not be re-drafted
        unchanged."""
        gaps = [dict(r) for r in self.op.db.execute(
            "SELECT * FROM capability_gaps WHERE capability=? "
            "ORDER BY created_at", (capability,))]
        reports = {}
        for r in self.op.db.execute(
                "SELECT d.* FROM delta_reports d JOIN "
                "improvement_candidates c ON c.id=d.candidate_id JOIN "
                "capability_gaps g ON g.id=c.gap_id WHERE "
                "g.capability=? ORDER BY d.id", (capability,)):
            reports[r["candidate_id"]] = dict(r)   # latest wins
        attempts = []
        for r in self.op.db.execute(
                "SELECT c.* FROM improvement_candidates c JOIN "
                "capability_gaps g ON g.id=c.gap_id WHERE "
                "g.capability=? ORDER BY c.created_at", (capability,)):
            a = dict(r)
            rep = reports.get(a["id"])
            a["observed"] = ({"decision": rep["decision"],
                              "deltas": json.loads(rep["deltas"]),
                              "collateral": json.loads(rep["collateral"])}
                             if rep else None)
            attempts.append(a)
        return {"capability": capability, "gaps": gaps,
                "attempts": attempts, "n_attempts": len(attempts),
                "basis": "recorded rows only — read-only problem view"}

    def rejected_hypotheses(self) -> set:
        """Hypothesis texts whose attempts were already rejected —
        the anti-repeat guard for any proposer."""
        return {r["hypothesis"] for r in self.op.db.execute(
            "SELECT hypothesis FROM improvement_candidates WHERE "
            "status='rejected'")}

    def prediction_calibration(self) -> dict:
        """SIM's predicted-vs-observed pairing: for every attempt
        with a delta report, pair expected_gain (predicted) against
        the realized primary delta (observed). n=0 until experiments
        actually run — the machinery, not a claim."""
        rows = self.op.db.execute(
            "SELECT c.expected_gain, d.deltas, g.capability FROM "
            "improvement_candidates c JOIN capability_gaps g ON "
            "g.id=c.gap_id JOIN delta_reports d ON "
            "d.candidate_id=c.id").fetchall()
        pairs = []
        for r in rows:
            deltas = json.loads(r["deltas"])
            if r["capability"] in deltas:
                pairs.append((r["expected_gain"] or 0.0,
                              deltas[r["capability"]]))
        n = len(pairs)
        out = {"n": n, "mean_expected": None, "mean_realized": None,
               "mean_abs_error": None}
        if n:
            out["mean_expected"] = round(
                sum(p for p, _ in pairs) / n, 4)
            out["mean_realized"] = round(
                sum(o for _, o in pairs) / n, 4)
            out["mean_abs_error"] = round(
                sum(abs(p - o) for p, o in pairs) / n, 4)
        return out
