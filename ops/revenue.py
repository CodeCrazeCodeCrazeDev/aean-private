"""Legacy revenue attribution records and supplied-value calculations.

Reference chains describe provenance, not why a sale happened. Pattern sample
floors are not statistical significance tests; confidence/saturation are supplied
or heuristic. Legacy deal totals lack currency and receipt verification and
must not be treated as actual collected revenue. CommercialCycle provides the
scoped, currency-preserving, source-reviewed manual workflow. This module sends
no messages or payments and grants no authority.
"""
import json
import time
import math
from .composition_schema import ensure_pattern_schema

SCHEMA = """
CREATE TABLE IF NOT EXISTS flow_objects(
  id INTEGER PRIMARY KEY, kind TEXT, ref_ids TEXT, fields TEXT,
  venture TEXT, created_at REAL);
CREATE TABLE IF NOT EXISTS winning_patterns(
  id INTEGER PRIMARY KEY, kind TEXT, segment TEXT, channel TEXT,
  feature_set TEXT, outcome_metric TEXT, sample_size INTEGER,
  confidence REAL, sign INTEGER, created_at REAL);
CREATE TABLE IF NOT EXISTS deals(
  id INTEGER PRIMARY KEY, lead_id INTEGER, expected_amount REAL,
  received_amount REAL, reconciled INTEGER DEFAULT 0,
  created_at REAL);
CREATE TABLE IF NOT EXISTS cost_ledger(
  id INTEGER PRIMARY KEY, engine TEXT, layer TEXT, ref_id INTEGER,
  token_cost REAL, dollar_cost REAL, created_at REAL);
"""

# object kinds that may reference upstream kinds — the attribution
# DAG; an object can't cite a parent that doesn't exist
KIND_ORDER = ["signal", "opportunity", "narrative", "brief",
              "visual", "variant", "campaign", "lead", "deal",
              "payment", "pattern"]
MIN_PATTERN_SAMPLE = 20   # below this, a 'pattern' is anecdote


class RevenueGraph:
    def __init__(self, op, principal_id=None):
        self.op = op
        self.principal_id = principal_id
        self._last = 0.0
        ensure_pattern_schema(op)
        op.db.executescript(SCHEMA)
        op.db.commit()

    def _vid_label(self, label):
        """Resolve a free-text venture label to exactly one venture id —
        never auto-create; zero or multiple matches stay local."""
        if not label:
            return None
        rows = self.op.db.execute(
            'SELECT id FROM ventures WHERE name=?', (label,)).fetchall()
        return rows[0]['id'] if len(rows) == 1 else None

    def _now(self) -> float:
        t = max(time.time(), self._last + 0.001)
        self._last = t
        return t

    # ---------------- typed objects with ref-chains ----------------
    def emit(self, kind: str, fields: dict,
             refs: list[int] | None = None,
             venture: str = "") -> int:
        """Emit an object that cites its parents. A lead can't
        reference a narrative that doesn't exist — the chain is
        enforced at write time."""
        vid = self._vid_label(venture)
        if vid is not None:
            self.op.require_tenant_access(
                vid, self.principal_id, "revenue:emit", 1)
        refs = refs or []
        for r in refs:
            p = self.op.db.execute(
                "SELECT venture FROM flow_objects WHERE id=?",
                (r,)).fetchone()
            if not p:
                raise ValueError(f"ref {r} does not exist — "
                                 "attribution chain would break")
            if venture and p["venture"] and                     p["venture"] != venture:
                raise ValueError(
                    f"ref {r} belongs to venture "
                    f"'{p['venture']}', not '{venture}' — "
                    "cross-venture attribution is a leak")
        if kind not in KIND_ORDER:
            raise ValueError(f"unknown kind '{kind}'")
        cur = self.op.db.execute(
            "INSERT INTO flow_objects(kind,ref_ids,fields,venture,"
            "created_at) VALUES(?,?,?,?,?)",
            (kind, json.dumps(refs), json.dumps(fields), venture,
             self._now()))
        self.op.db.commit()
        return cur.lastrowid

    def attribute(self, obj_id: int) -> dict:
        """Walk the chain back to the originating signal. 'Why did
        this deal close' answers to the whole chain, not the last
        touch."""
        chain = []
        cur = obj_id
        seen = set()
        while cur and cur not in seen:
            seen.add(cur)
            r = self.op.db.execute(
                "SELECT * FROM flow_objects WHERE id=?",
                (cur,)).fetchone()
            if not r:
                break
            chain.append({"id": r["id"], "kind": r["kind"],
                          "fields": json.loads(r["fields"])})
            refs = json.loads(r["ref_ids"])
            cur = refs[0] if refs else None
        return {"object": obj_id, "chain": chain,
                "depth": len(chain),
                "origin": chain[-1] if chain else None}

    # ---------------- deals & reconciliation ----------------
    def close_deal(self, lead_id: int, expected: float) -> int:
        self._amount(expected, 'expected amount')
        lead = self.op.db.execute('SELECT kind FROM flow_objects WHERE id=?', (lead_id,)).fetchone()
        if not lead or lead['kind'] != 'lead':
            raise ValueError('deal requires an existing lead')
        cur = self.op.db.execute(
            "INSERT INTO deals(lead_id,expected_amount,created_at) "
            "VALUES(?,?,?)", (lead_id, expected, self._now()))
        self.op.db.commit()
        return cur.lastrowid

    def reconcile(self, deal_id: int, received: float) -> dict:
        """'Signed' != 'collected'. A deal that closed but never
        got paid is flagged — the numbers downstream depend on it."""
        self._amount(received, 'received amount')
        if not self.op.db.execute('SELECT 1 FROM deals WHERE id=?', (deal_id,)).fetchone():
            raise ValueError('unknown deal')
        self.op.db.execute(
            "UPDATE deals SET received_amount=?,reconciled=1 "
            "WHERE id=?", (received, deal_id))
        self.op.db.commit()
        d = self.op.db.execute("SELECT * FROM deals WHERE id=?",
                             (deal_id,)).fetchone()
        gap = d["expected_amount"] - received
        return {"deal": deal_id, "gap": round(gap, 2),
                "status": "clean" if abs(gap) < 0.01 else
                "GAP — signed but not fully collected"}

    @staticmethod
    def _amount(value, name):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
            raise ValueError(f'{name} must be finite and nonnegative')

    def unreconciled(self) -> list[dict]:
        return [dict(r) for r in self.op.db.execute(
            "SELECT * FROM deals WHERE reconciled=0").fetchall()]

    # ---------------- pattern store ----------------
    def record_pattern(self, kind: str, segment: str, channel: str,
                       feature_set: dict, outcome_metric: str,
                       sample_size: int, won: bool,
                       confidence: float) -> dict:
        """Failures stored with equal weight to wins — 'sign=-1'
        is a negative pattern, equally retrievable. Below
        MIN_PATTERN_SAMPLE it is retained as no reusable pattern. The
        threshold alone does not establish significance or truth."""
        if type(sample_size) is not int or sample_size < 0 or type(won) is not bool:
            raise ValueError('sample count and win/loss flag must be explicit')
        self._amount(confidence, 'confidence')
        if confidence > 1:
            raise ValueError('confidence must be in [0,1]')
        if sample_size < MIN_PATTERN_SAMPLE:
            return {"stored": False,
                    "reason": f"n={sample_size} < "
                              f"{MIN_PATTERN_SAMPLE} — anecdote, "
                              "not pattern"}
        cur = self.op.db.execute(
            "INSERT INTO winning_patterns(kind,segment,channel,"
            "feature_set,outcome_metric,sample_size,confidence,"
            "sign,created_at,record_family,metric_name) VALUES(?,?,?,?,?,?,?,?,?,'revenue',?)",
            (kind, segment, channel, json.dumps(feature_set),
             outcome_metric, sample_size, confidence,
             1 if won else -1, self._now(), outcome_metric))
        self.op.db.commit()
        return {"stored": True, "id": cur.lastrowid,
                "sign": "win" if won else "loss"}

    def patterns_for(self, segment: str,
                     channel: str | None = None) -> list[dict]:
        q = ("SELECT * FROM winning_patterns WHERE record_family='revenue' AND segment=?")
        args = [segment]
        if channel:
            q += " AND channel=?"; args.append(channel)
        return [dict(r) for r in self.op.db.execute(
            q + " ORDER BY confidence DESC", args).fetchall()]

    # ---------------- cost-to-serve ----------------
    def tag_cost(self, engine: str, layer: str, ref_id: int,
                 token_cost: float, dollar_cost: float) -> None:
        """Every agent call is metered — cost-per-lead is known,
        not assumed."""
        self._amount(token_cost, 'token cost'); self._amount(dollar_cost, 'dollar cost')
        self.op.db.execute(
            "INSERT INTO cost_ledger(engine,layer,ref_id,"
            "token_cost,dollar_cost,created_at) VALUES(?,?,?,?,?,?)",
            (engine, layer, ref_id, token_cost, dollar_cost,
             self._now()))
        self.op.db.commit()

    def net_return(self, obj_id: int, gross: float) -> dict:
        """Expected return minus the cost of producing it — a
        campaign with good gross but expensive compute scores net."""
        costs = self.op.db.execute(
            "SELECT SUM(dollar_cost) c FROM cost_ledger WHERE "
            "ref_id=?", (obj_id,)).fetchone()["c"] or 0.0
        return {"ref": obj_id, "gross": gross,
                "system_cost": round(costs, 2),
                "net": round(gross - costs, 2),
                "note": "net, not gross — this is what allocation "
                        "should optimize"}

    # ---------------- saturation ----------------
    def saturation_discount(self, n_pursuers: int) -> float:
        """The cheap-opportunity trap: when N systems chase the
        same signal, expected value decays. 1 pursuer -> 1.0,
        10 -> ~0.5."""
        return round(1.0 / (1.0 + 0.1 * max(0, n_pursuers - 1)), 3)

    # ---------------- consent ----------------
    def lead(self, fields: dict, refs: list[int],
             venture: str = "") -> dict:
        """Leads carry consent — outreach without it is a
        compliance violation, not a lead."""
        consent = fields.get("consent", False)
        if type(consent) is not bool:
            raise ValueError('consent must be an explicit boolean; text is not authorization')
        lid = self.emit("lead", fields, refs, venture)
        return {"lead_id": lid, "consent": consent,
                "contactable": bool(consent),
                "block": "cannot contact without consent"
                if not consent else None}
