"""Venture domain layer on the operator kernel — the founder
workspace. The kernel stays task-agnostic (AgentOS); these tables are
where entrepreneur WORK happens:

contacts    — consented people, never scraped
offers      — falsifiable value props with predicted metric + deadline
experiments — preregistered: hypothesis, action, cost cap, stop rule
outcomes    — realized results with observed_at, linked to predictions
cash_ledger — every real spend/earn; balances reconcile to reality

record_outcome() files an OBSERVED report into the evidence pool —
it passes through the same external-verifier gate as any claim. The
operator's keyboard is a source; it is not exempt from verification.
"""
from __future__ import annotations

import json
import time
import math
from .domain_schema import ensure_domain_schema
from .composition_schema import ensure_pattern_schema

VENTURE_SCHEMA = """
CREATE TABLE IF NOT EXISTS contacts(
  id INTEGER PRIMARY KEY, venture_id INTEGER NOT NULL, name TEXT,
  channel TEXT, consent_source TEXT, status TEXT DEFAULT 'prospect',
  created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS offers(
  id INTEGER PRIMARY KEY, venture_id INTEGER NOT NULL, statement TEXT,
  predicted_metric REAL, deadline REAL, status TEXT DEFAULT 'draft',
  created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS experiments(
  id INTEGER PRIMARY KEY, venture_id INTEGER NOT NULL, offer_id INTEGER,
  task_id INTEGER, hypothesis TEXT NOT NULL, action TEXT NOT NULL,
  cost_cap REAL DEFAULT 0, baseline REAL, stop_rule TEXT,
  locked INTEGER DEFAULT 0,
  status TEXT DEFAULT 'preregistered', created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS outcomes(
  id INTEGER PRIMARY KEY, venture_id INTEGER NOT NULL,
  experiment_id INTEGER, metric TEXT NOT NULL, value REAL NOT NULL,
  observed_at REAL NOT NULL, source TEXT, report_id INTEGER, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS cash_ledger(
  id INTEGER PRIMARY KEY, venture_id INTEGER NOT NULL,
  amount REAL NOT NULL, reason TEXT, experiment_id INTEGER,
  recorded_by TEXT NOT NULL, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS opportunities(
  id INTEGER PRIMARY KEY, venture_id INTEGER NOT NULL,
  description TEXT NOT NULL, market_size_est REAL,
  competition TEXT, probability REAL DEFAULT 0,
  supporting_signals TEXT DEFAULT '[]',
  status TEXT DEFAULT 'sensed', created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS winning_patterns(
  id INTEGER PRIMARY KEY, venture_id INTEGER NOT NULL,
  pattern_type TEXT NOT NULL, segment TEXT, channel TEXT,
  feature_set TEXT DEFAULT '{}', outcome_metric REAL,
  sample_size INTEGER DEFAULT 0, confidence REAL DEFAULT 0,
  opportunity_id INTEGER, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS escalations(
  id INTEGER PRIMARY KEY, venture_id INTEGER NOT NULL,
  raised_by TEXT NOT NULL, kind TEXT NOT NULL,
  severity TEXT NOT NULL, detail TEXT, ref_id INTEGER,
  status TEXT DEFAULT 'open', created_at REAL NOT NULL);
"""


class Venture:
    def __init__(self, op, venture_id: int,
                 principal_id: str | None = None):
        self.op, self.vid = op, venture_id
        self.principal_id = principal_id
        if not op.db.execute('SELECT 1 FROM ventures WHERE id=?',(venture_id,)).fetchone():
            raise ValueError('unknown venture')
        ensure_domain_schema(op)
        ensure_pattern_schema(op)
        op.db.executescript(VENTURE_SCHEMA)
        if 'report_id' not in {r['name'] for r in op.db.execute('PRAGMA table_info(outcomes)')}:
            op.db.execute('ALTER TABLE outcomes ADD COLUMN report_id INTEGER')
        cols = {r["name"] for r in op.db.execute(
            "PRAGMA table_info(experiments)")}
        if "locked" not in cols:
            op.db.execute(
                "ALTER TABLE experiments ADD COLUMN locked INTEGER "
                "DEFAULT 0")
        op.db.commit()

    def _gate(self, action: str, needed: int = 1,
              actor: str | None = None) -> None:
        self.op.require_tenant_access(
            self.vid, actor or self.principal_id, action, needed)

    # ---------- contacts / offers / experiments ----------

    def add_contact(self, name: str, channel: str,
                    consent_source: str) -> int:
        """DEPRECATED — stores raw name/channel in kernel state.
        Production contacts go through ops.contacts.ContactBook
        (alias + sha256, consent ledger). Kept for legacy tests;
        do not call from new code — real PII belongs in
        data/private/, never the shared db."""
        self._gate("venture:contact")
        if not isinstance(consent_source,str) or not consent_source.strip():
            raise ValueError('contact requires a consent source')
        with self.op._tx("contact_added", "contact", None, None,
                         venture_id=self.vid,
                         consent_source=consent_source):
            cur = self.op.db.execute(
                "INSERT INTO contacts(venture_id,name,channel,"
                "consent_source,created_at) VALUES(?,?,?,?,?)",
                (self.vid, name, channel, consent_source, time.time()))
        return cur.lastrowid

    def add_offer(self, statement: str, predicted_metric: float,
                  deadline: float) -> int:
        self._gate("venture:offer")
        with self.op._tx("offer_added", "offer", None, None,
                         venture_id=self.vid):
            cur = self.op.db.execute(
                "INSERT INTO offers(venture_id,statement,predicted_metric,"
                "deadline,created_at) VALUES(?,?,?,?,?)",
                (self.vid, statement, predicted_metric, deadline,
                 time.time()))
        return cur.lastrowid

    def open_experiment(self, hypothesis: str, action: str,
                        cost_cap: float = 0.0, baseline: float = None,
                        stop_rule: str = "",
                        offer_id: int | None = None,
                        interview_session_id: str | None = None) -> int:
        """Preregister an experiment AND its task in one step — the
        task carries the hypothesis so the audit trail links them."""
        self._gate("venture:experiment")
        self.op._nonnegative(cost_cap,'experiment cost cap')
        if baseline is not None and not math.isfinite(baseline):
            raise ValueError('baseline must be finite')
        if cost_cap > 0 and (baseline is None or not stop_rule.strip()):
            raise ValueError(
                'a budget-bearing experiment requires a baseline and '
                'a stop rule — uncapped-by-omission spend is how '
                'experiments become liabilities')
        if offer_id is not None:
            self._owned('offers',offer_id)
        if interview_session_id is not None:
            session=self.op.db.execute('SELECT * FROM interview_sessions WHERE id=?',(interview_session_id,)).fetchone()
            if session is None or session['venture_id']!=self.vid or session['status']!='confirmed' or not session['eligible']:
                raise PermissionError('experiment requires this venture\'s confirmed interview')
            if baseline is None or not stop_rule.strip():
                raise ValueError('customer experiment requires a baseline and stop rule')
        tid = self.op.spawn_task(
            self.vid, f"experiment:{action}",
            payload={"hypothesis": hypothesis, "stop_rule": stop_rule},
            budget_cap=cost_cap, actor=self.principal_id)
        with self.op._tx("experiment_opened", "experiment", None,
                         None, venture_id=self.vid, task_id=tid,
                         action=action):
            cur = self.op.db.execute(
                "INSERT INTO experiments(venture_id,offer_id,task_id,"
                "hypothesis,action,cost_cap,baseline,stop_rule,created_at,interview_session_id)"
                " VALUES(?,?,?,?,?,?,?,?,?,?)",
                (self.vid, offer_id, tid, hypothesis, action, cost_cap,
                 baseline, stop_rule, time.time(),interview_session_id))
        return cur.lastrowid

    # ---------- AI-EOS contract objects ----------

    def add_opportunity(self, description: str, probability: float,
                        market_size_est: float | None = None,
                        competition: str = "",
                        supporting_signals: list | None = None) -> int:
        """Sensed demand. Advances to 'corroborated' only when >=2
        independent signals back it — the AI-EOS anti-noise rule."""
        self._gate("venture:opportunity")
        with self.op._tx("opportunity_added", "opportunity", None,
                         None, venture_id=self.vid):
            cur = self.op.db.execute(
                "INSERT INTO opportunities(venture_id,description,"
                "market_size_est,competition,probability,"
                "supporting_signals,created_at) VALUES(?,?,?,?,?,?,?)",
                (self.vid, description, market_size_est, competition,
                 probability, json.dumps(supporting_signals or []),
                 time.time()))
        return cur.lastrowid

    def corroborate_opportunity(self, opportunity_id: int,
                                threshold: float = 0.7) -> bool:
        """Advance iff probability >= threshold AND >=2 independent
        signals — the AI-EOS 'don't chase a single spike' rule."""
        self._gate("venture:opportunity")
        self._owned('opportunities',opportunity_id)
        r = self.op.db.execute(
            "SELECT probability,supporting_signals FROM opportunities "
            "WHERE id=?", (opportunity_id,)).fetchone()
        ok = (r["probability"] >= threshold and
              len(json.loads(r["supporting_signals"])) >= 2)
        if ok:
            with self.op._tx("opportunity_corroborated",
                             "opportunity", opportunity_id, None):
                changed = self.op.db.execute(
                    "UPDATE opportunities SET status='corroborated' "
                    "WHERE id=? AND status!='corroborated'",
                    (opportunity_id,))
                if changed.rowcount != 1:
                    raise PermissionError(
                        'opportunity already corroborated or moved')
        return ok

    def record_pattern(self, pattern_type: str, outcome_metric: float,
                       sample_size: int, segment: str = "",
                       channel: str = "", feature_set: dict | None = None,
                       confidence: float = 0.0,
                       opportunity_id: int | None = None,
                       min_samples: int = 20) -> int | None:
        """Store past a sample floor; this is not a significance test
        and does not itself establish a pattern, truth or customer benefit."""
        self._gate("venture:pattern")
        if sample_size < min_samples:
            return None
        if opportunity_id is not None:
            self._owned('opportunities',opportunity_id)
        with self.op._tx("pattern_recorded", "winning_pattern", None,
                         None, venture_id=self.vid,
                         pattern_type=pattern_type):
            cur = self.op.db.execute(
                "INSERT INTO winning_patterns(venture_id,pattern_type,"
                "segment,channel,feature_set,outcome_metric,sample_size,"
                "confidence,opportunity_id,created_at,record_family,metric_value)"
                " VALUES(?,?,?,?,?,?,?,?,?,?,'venture',?)",
                (self.vid, pattern_type, segment, channel,
                 json.dumps(feature_set or {}), outcome_metric,
                 sample_size, confidence, opportunity_id, time.time(), outcome_metric))
        return cur.lastrowid

    # ---------- escalation queue (7.12: one queue, severity tiers) ----------

    SEVERITY = ("auto_approve", "same_day", "immediate_stop")

    def escalate(self, raised_by: str, kind: str, severity: str,
                 detail: str = "", ref_id: int | None = None) -> int:
        self._gate("venture:escalate", actor=raised_by)
        return self._escalate_insert(raised_by, kind, severity, detail,
                                   ref_id)

    def _escalate_insert(self, raised_by: str, kind: str,
                         severity: str, detail: str = "",
                         ref_id: int | None = None) -> int:
        """Insert behind an already-authorized caller — `escalate`
        (actor gate) or `drain_escalations` (principal gate, where the
        raised_by agent may not hold venture membership)."""
        if severity not in self.SEVERITY:
            raise ValueError(f"severity must be one of {self.SEVERITY}")
        with self.op._tx("escalation_raised", "escalation", None,
                         raised_by, venture_id=self.vid,
                         escalation_kind=kind, severity=severity):
            cur = self.op.db.execute(
                "INSERT INTO escalations(venture_id,raised_by,kind,"
                "severity,detail,ref_id,created_at)"
                " VALUES(?,?,?,?,?,?,?)",
                (self.vid, raised_by, kind, severity, detail, ref_id,
                 time.time()))
        return cur.lastrowid

    def escalation_queue(self, status: str = "open") -> list[dict]:
        self.op.require_tenant_read(self.vid, self.principal_id,
                                    "venture")
        return [dict(r) for r in self.op.db.execute(
            "SELECT * FROM escalations WHERE venture_id=? AND status=?"
            " ORDER BY CASE severity WHEN 'immediate_stop' THEN 0 "
            "WHEN 'same_day' THEN 1 ELSE 2 END, created_at",
            (self.vid, status))]

    def _event_venture(self, e: dict) -> int | None:
        """Resolve a denial event's owning venture via its entity —
        the global event log is not venture-scoped, so a per-venture
        drain must attribute each row before queueing it."""
        if e["entity"] == "venture":
            return e["entity_id"]
        if e["entity"] == "task":
            t = self.op.db.execute(
                "SELECT venture_id FROM tasks WHERE id=?",
                (e["entity_id"],)).fetchone()
            return t["venture_id"] if t else None
        if e["entity"] == "report":
            r = self.op.db.execute(
                "SELECT venture_id FROM reports WHERE id=?",
                (e["entity_id"],)).fetchone()
            return r["venture_id"] if r else None
        return None

    def drain_escalations(self) -> int:
        """Sweep permission_denied / budget_denied / rejected-verification
        events into the queue — one place for the human to look.
        Returns how many new rows were queued."""
        self._gate("venture:escalate")
        kinds = {"permission_denied": "same_day",
                 "budget_denied": "same_day",
                 "tenant_access_denied": "immediate_stop",
                 "self_verify_denied": "immediate_stop",
                 "unregistered_verifier_denied": "immediate_stop"}
        n = 0
        for e in self.op.event_log():
            if e["kind"] not in kinds:
                continue
            # a denial belonging to another venture must not enter
            # this queue; unattributable events stay global-only
            if self._event_venture(e) != self.vid:
                continue
            exists = self.op.db.execute(
                "SELECT 1 FROM escalations WHERE kind=? AND ref_id=?",
                (e["kind"], e["id"])).fetchone()
            if not exists:
                self._escalate_insert(e["agent_id"] or "system",
                                      e["kind"], kinds[e["kind"]],
                                      e["data"], e["id"])
                n += 1
        return n

    def lock_experiment(self, experiment_id: int,
                        by: str = "operator") -> None:
        """Immutable contract rule: once locked, the preregistered
        hypothesis/baseline/stop-rule cannot be rewritten to make the
        experiment pass."""
        self._gate("experiment:lock", actor=by)
        self._owned('experiments',experiment_id)
        if not isinstance(by,str) or not by.strip(): raise ValueError('reviewer is required')
        with self.op._tx("experiment_locked", "experiment",
                         experiment_id, by):
            self.op.db.execute(
                "UPDATE experiments SET locked=1,reviewed_by=?,reviewed_at=? WHERE id=?",
                (by,time.time(),experiment_id))

    def amend_experiment(self, experiment_id: int, **fields) -> None:
        """Refuses on a locked experiment — a preregistered contract
        is not a document you edit after seeing the result."""
        self._gate("venture:experiment")
        self._owned('experiments',experiment_id)
        locked = self.op.db.execute(
            "SELECT locked FROM experiments WHERE id=?",
            (experiment_id,)).fetchone()["locked"]
        if locked:
            raise PermissionError(
                f"experiment {experiment_id} is locked — preregistration "
                f"cannot be rewritten")
        allowed = {"hypothesis", "action", "cost_cap", "baseline",
                   "stop_rule"}
        bad = set(fields) - allowed
        if bad:
            raise ValueError(f"cannot amend fields {bad}")
        if 'cost_cap' in fields: self.op._nonnegative(fields['cost_cap'],'cost cap')
        if 'baseline' in fields and fields['baseline'] is not None and not math.isfinite(fields['baseline']):
            raise ValueError('baseline must be finite')
        with self.op._tx("experiment_amended", "experiment",
                         experiment_id, None,
                         fields=sorted(fields.keys())):
            for k, v in fields.items():
                self.op.db.execute(
                    f"UPDATE experiments SET {k}=? WHERE id=?",
                    (v, experiment_id))

    # ---------- outcomes: the prediction -> realized loop ----------

    def _owned(self,table,row_id):
        if table not in ('experiments','offers','opportunities'):
            raise ValueError('unsupported ownership table')
        row=self.op.db.execute(f'SELECT * FROM {table} WHERE id=?',(row_id,)).fetchone()
        if row is None: raise ValueError(f'unknown {table} record')
        if row['venture_id']!=self.vid: raise PermissionError('record belongs to another venture')
        return row

    def record_outcome(self, experiment_id: int, metric: str,
                       value: float, observed_at: float,
                       source: str, by: str = "operator") -> dict:
        """Log a REAL result and file it as observed evidence. Returns
        the outcome id, the report id, and the delta vs the
        experiment's baseline (None if no baseline was preregistered)."""
        self._gate("venture:outcome", actor=by)
        exp=self._owned('experiments',experiment_id)
        if not isinstance(source,str) or not source.strip():
            raise ValueError('outcome requires a source')
        if not metric.strip() or not math.isfinite(value) or not math.isfinite(observed_at):
            raise ValueError('outcome requires a metric, finite value and timestamp')
        if exp['interview_session_id'] and (not exp['locked'] or not exp['reviewed_by']):
            raise PermissionError('customer experiment requires operator review before outcomes')
        if exp['interview_session_id']:
            session=self.op.db.execute('SELECT status,eligible FROM interview_sessions WHERE id=? AND venture_id=?',
                                       (exp['interview_session_id'],self.vid)).fetchone()
            if not session or session['status']!='confirmed' or not session['eligible']:
                raise PermissionError('interview consent is no longer active')
        with self.op._tx('outcome_recorded','experiment',experiment_id,by,source=source):
            rid=self.op._insert_report(self.vid,by,f'{metric} = {value} (source: {source})',
                                       'observed',known_at=observed_at,task_id=exp['task_id'],
                                       opportunity_id=exp['offer_id'])
            oid=self.op.db.execute(
                'INSERT INTO outcomes(venture_id,experiment_id,metric,value,observed_at,source,report_id,created_at) VALUES(?,?,?,?,?,?,?,?)',
                (self.vid,experiment_id,metric,value,observed_at,source,rid,time.time())).lastrowid
        delta=value-exp['baseline'] if exp['baseline'] is not None else None
        return {"outcome_id": oid, "report_id": rid, "delta": delta}

    # ---------- cash ----------

    def cash(self, amount: float, reason: str, by: str,
             experiment_id: int | None = None) -> int:
        self._gate("venture:cash", actor=by)
        if not math.isfinite(amount): raise ValueError('cash amount must be finite')
        if experiment_id is not None: self._owned('experiments',experiment_id)
        with self.op._tx("cash_recorded", "cash_ledger", None, by,
                         venture_id=self.vid, amount=amount,
                         experiment_id=experiment_id):
            cur = self.op.db.execute(
                "INSERT INTO cash_ledger(venture_id,amount,reason,"
                "experiment_id,recorded_by,created_at)"
                " VALUES(?,?,?,?,?,?)",
                (self.vid, amount, reason, experiment_id, by, time.time()))
        return cur.lastrowid

    def balance(self) -> float:
        self.op.require_tenant_read(self.vid, self.principal_id,
                                    "venture")
        r = self.op.db.execute(
            "SELECT COALESCE(SUM(amount),0) AS b FROM cash_ledger "
            "WHERE venture_id=?", (self.vid,)).fetchone()
        return r["b"]

    # ---------- status board ----------

    def board(self) -> dict:
        self.op.require_tenant_read(self.vid, self.principal_id,
                                    "venture")
        q = lambda t: [dict(r) for r in self.op.db.execute(
            f"SELECT * FROM {t} WHERE venture_id=?", (self.vid,))]
        return {"contacts": q("contacts"), "offers": q("offers"),
                "experiments": q("experiments"),
                "outcomes": q("outcomes"),
                "opportunities": q("opportunities"),
                "winning_patterns": q("winning_patterns"),
                "escalations_open": self.escalation_queue(),
                "cash_balance": self.balance()}
