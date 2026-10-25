"""AI-EOS Core — the shared revenue substrate.

The spec's contract rules made structural:

  ATTRIBUTION CHAIN: every object crossing a layer boundary
    carries its originating _ids — opportunity_id -> narrative_id
    -> visual_id -> lead_id -> deal_id. attribute() walks the
    whole chain back; 'why did this deal close' answers to the
    signal that started it, not the last thing that touched it.

  WINNING PATTERN STORE: failed experiments stored with EQUAL
    weight to wins — a segment that didn't respond is exactly as
    valuable as one that did. Patterns need significance (min
    sample) before they're reusable — a 3-impression 'winner' is
    noise, not a pattern.

  RECONCILIATION: 'signed' != 'collected'. Deals flag
    closed-but-unpaid — every downstream CAC/LTV number is
    fictional until money reconciles.

  COST-TO-SERVE: tag_cost() meters every agent call by
    engine/layer/ref; net_return() subtracts system cost from
    gross — an experiment with good gross return but expensive
    compute scores net, not gross.

  SATURATION: the cheap-opportunity trap — when N systems pursue
    the same signal, expected value decays. opportunity value *
    saturation_discount(n_pursuers).

  CONSENT: outreach compliance is a first-class field on leads,
    not an afterthought — consent=False blocks sales contact.

The three engines (ADE/ARE/AVIE) need real channels/payments that
this environment can't honestly provide — this module is the
substrate they'd run on: objects, attribution, memory, money,
cost. Everything here is a mechanism, not a mock.
"""
import json
import time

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
    def __init__(self, op):
        self.op = op
        self._last = 0.0
        op.db.executescript(SCHEMA)
        op.db.commit()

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
        cur = self.op.db.execute(
            "INSERT INTO deals(lead_id,expected_amount,created_at) "
            "VALUES(?,?,?)", (lead_id, expected, self._now()))
        self.op.db.commit()
        return cur.lastrowid

    def reconcile(self, deal_id: int, received: float) -> dict:
        """'Signed' != 'collected'. A deal that closed but never
        got paid is flagged — the numbers downstream depend on it."""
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
        MIN_PATTERN_SAMPLE it's an anecdote, not a pattern."""
        if sample_size < MIN_PATTERN_SAMPLE:
            return {"stored": False,
                    "reason": f"n={sample_size} < "
                              f"{MIN_PATTERN_SAMPLE} — anecdote, "
                              "not pattern"}
        cur = self.op.db.execute(
            "INSERT INTO winning_patterns(kind,segment,channel,"
            "feature_set,outcome_metric,sample_size,confidence,"
            "sign,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
            (kind, segment, channel, json.dumps(feature_set),
             outcome_metric, sample_size, confidence,
             1 if won else -1, self._now()))
        self.op.db.commit()
        return {"stored": True, "id": cur.lastrowid,
                "sign": "win" if won else "loss"}

    def patterns_for(self, segment: str,
                     channel: str | None = None) -> list[dict]:
        q = ("SELECT * FROM winning_patterns WHERE segment=?")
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
        lid = self.emit("lead", fields, refs, venture)
        return {"lead_id": lid, "consent": consent,
                "contactable": bool(consent),
                "block": "cannot contact without consent"
                if not consent else None}
