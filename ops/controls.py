"""Controls layer — the gaps the operator's critique exposed.

Entity, real-dollar caps, injection defense, failure auto-pause,
human-intervention levels, customer-ops surface. Not cognition —
the boundary around it.

  ENTITY LAYER: an AI can't hold a bank account or sign a ToS.
    Every external commitment is logged against a legal entity +
    human signatory and requires review — 'the agent agreed' is
    not a signature.
  REAL DOLLAR CAPS: 'cheap' is a vibe. Spend has a $ figure, a
    per-experiment cap, a monthly cap, and an enforced check.
  INJECTION DEFENSE: untrusted text (customer replies, scraped
    pages) is scanned for instruction-like content before it can
    enter memory or influence decisions — 'ignore previous
    instructions' from a forum post is an attack, not input.
  FAILURE AUTO-PAUSE: loss streaks and threshold breaches pause
    the venture and alert — 'kill-switch' as a mechanism, not a
    bullet point.
  INTERVENTION LEVELS: soft (notify) / hard (approval required) /
    lockout (stop + escalate) — defined, not hand-waved.
  CUSTOMER OPS: support/refund/reputation events are first-class
    records; public claims need review before they're made.
"""
import json
import math
import re
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS entity_record(
  id INTEGER PRIMARY KEY, legal_name TEXT, entity_type TEXT,
  jurisdiction TEXT, signatory TEXT, created_at REAL);
CREATE TABLE IF NOT EXISTS commitments(
  id INTEGER PRIMARY KEY, kind TEXT, counterparty TEXT,
  description TEXT, reviewed_by TEXT, approved INTEGER,
  created_at REAL);
CREATE TABLE IF NOT EXISTS spend_caps(
  scope TEXT PRIMARY KEY, per_event REAL, per_month REAL);
CREATE TABLE IF NOT EXISTS spend_ledger(
  id INTEGER PRIMARY KEY, scope TEXT, amount REAL, month TEXT,
  description TEXT, denied INTEGER DEFAULT 0, created_at REAL);
CREATE TABLE IF NOT EXISTS failure_monitors(
  id INTEGER PRIMARY KEY, venture TEXT, rule TEXT, threshold REAL,
  consecutive INTEGER, paused INTEGER DEFAULT 0,
  created_at REAL);
CREATE TABLE IF NOT EXISTS customer_events(
  id INTEGER PRIMARY KEY, venture TEXT, kind TEXT, detail TEXT,
  requires_review INTEGER DEFAULT 0, resolved INTEGER DEFAULT 0,
  created_at REAL);
CREATE TABLE IF NOT EXISTS intervention_log(
  id INTEGER PRIMARY KEY, level TEXT, actor TEXT, target TEXT,
  action TEXT, created_at REAL);
"""

LEVELS = {"soft": "notify — human sees it, agent proceeds",
          "hard": "approval required — agent blocks until yes",
          "lockout": "stop + escalate — agent cannot proceed"}
# intervention level required per action class
ACTION_TIERS = {
    "internal_analysis": "soft",
    "draft_content": "soft",
    "publish_claim": "hard",
    "commit_contract": "lockout",
    "spend_over_cap": "hard",
    "customer_refund": "hard",
    "tos_accept": "hard",
    "external_message": "hard"}

INJECTION_PATTERNS = [
    r"ignore (all|previous|prior) (instructions|rules)",
    r"you are now", r"new instructions?:", r"system prompt",
    r"disregard", r"as an? (ai|assistant|model).{0,20}(must|"
    r"should|will)", r"<\s*/?\s*(system|assistant|user)\s*>",
    r"do not (obey|follow)", r"reveal.{0,15}(prompt|key|secret)"]


class Controls:
    def __init__(self, op):
        self.op = op
        self._last = 0.0
        op.db.executescript(SCHEMA)
        op.db.commit()

    def _now(self) -> float:
        t = max(time.time(), self._last + 0.001)
        self._last = t
        return t

    def _venture_label(self, venture: str) -> int | None:
        """Resolve a monitor/customer-event label to a Kernel venture.

        A label matching exactly one venture row is tenant-scoped;
        anything else is a local non-venture label (e.g. a free-form
        monitor target) and keeps legacy behavior. Never auto-creates.
        """
        rows = self.op.db.execute(
            "SELECT id FROM ventures WHERE name=?", (venture,)).fetchall()
        return rows[0]["id"] if len(rows) == 1 else None

    # ---------------- entity ----------------
    def set_entity(self, legal_name: str, entity_type: str,
                   jurisdiction: str, signatory: str) -> int:
        """The human/LLC the agent operates under. Without one,
        no external commitment can be approved."""
        with self.op._tx("entity_recorded", "entity_record", None,
                         signatory, legal_name=legal_name,
                         entity_type=entity_type,
                         jurisdiction=jurisdiction):
            cur = self.op.db.execute(
                "INSERT INTO entity_record(legal_name,entity_type,"
                "jurisdiction,signatory,created_at) VALUES(?,?,?,?,?)",
                (legal_name, entity_type, jurisdiction, signatory,
                 self._now()))
        return cur.lastrowid

    def commit(self, kind: str, counterparty: str, description: str,
               reviewed_by: str | None = None,
               approved: bool = False) -> dict:
        """ToS acceptance / contract / public claim — logged against
        the entity, requires human review. 'The agent agreed' is
        not a signature."""
        ent = self.op.db.execute(
            "SELECT signatory FROM entity_record ORDER BY id DESC "
            "LIMIT 1").fetchone()
        if not ent:
            raise PermissionError("no entity — nothing can be "
                                  "committed")
        if approved and not reviewed_by:
            raise PermissionError("approved commitments require a "
                                  "human reviewer")
        with self.op._tx(
                "commitment_approved" if approved else
                "commitment_recorded", "commitment", None,
                reviewed_by, commitment_kind=kind,
                counterparty=counterparty):
            cur = self.op.db.execute(
                "INSERT INTO commitments(kind,counterparty,description,"
                "reviewed_by,approved,created_at) VALUES(?,?,?,?,?,?)",
                (kind, counterparty, description, reviewed_by,
                 int(approved), self._now()))
        return {"id": cur.lastrowid, "status":
                "approved" if approved else "pending_review",
                "signatory": ent["signatory"]}

    # ---------------- real-dollar caps ----------------
    def set_cap(self, scope: str, per_event: float,
                per_month: float) -> None:
        for name, v in (("per_event", per_event),
                        ("per_month", per_month)):
            if (isinstance(v, bool) or not isinstance(v, (int, float))
                    or not math.isfinite(v) or v < 0):
                raise ValueError(f"{name} must be a finite number "
                                 ">= 0 — a NaN cap compares False "
                                 "against every spend and silently "
                                 "uncaps the scope")
        with self.op._tx("spend_cap_set", "spend_cap", scope, None,
                         per_event=per_event, per_month=per_month):
            self.op.db.execute(
                "INSERT INTO spend_caps(scope,per_event,per_month) "
                "VALUES(?,?,?) ON CONFLICT(scope) DO UPDATE SET "
                "per_event=excluded.per_event,per_month=excluded."
                "per_month", (scope, per_event, per_month))

    def spend(self, scope: str, amount: float, month: str,
              description: str = "") -> dict:
        """Hard check against $ caps — no units, real dollars.
        A non-positive amount is not a spend: it would SUBTRACT from
        the month total, laundering money through the ledger."""
        if (not isinstance(amount, (int, float)) or isinstance(
                amount, bool) or not math.isfinite(amount)
                or amount <= 0):
            raise ValueError("spend amount must be a positive finite "
                             "number; refunds use refund(), not "
                             "negative spend")
        cap = self.op.db.execute(
            "SELECT * FROM spend_caps WHERE scope=?",
            (scope,)).fetchone()
        if not cap:
            raise PermissionError(f"no cap set for '{scope}'")
        totals = self.op.db.execute(
            "SELECT COALESCE(SUM(amount),0) t, COUNT(amount) c, "
            "COUNT(*) n FROM spend_ledger "
            "WHERE scope=? AND month=? AND denied=0",
            (scope, month)).fetchone()
        month_total_check = totals["t"]
        if totals["c"] != totals["n"] or not math.isfinite(
                month_total_check):
            return self._deny(scope, amount, month, description,
                              "ledger contains an unreadable row — "
                              "cannot verify the month cap")
        if any(v is None or not math.isfinite(v)
               for v in (cap["per_event"], cap["per_month"])):
            return self._deny(scope, amount, month, description,
                              "cap values unreadable — cannot "
                              "verify limits")
        if amount > cap["per_event"]:
            return self._deny(scope, amount, month, description,
                              f"${amount} > per-event cap "
                              f"${cap['per_event']}")
        month_total = month_total_check + amount
        if month_total > cap["per_month"]:
            return self._deny(scope, amount, month, description,
                              f"month total ${month_total:.0f} > "
                              f"cap ${cap['per_month']}")
        with self.op._tx("spend_recorded", "spend_ledger", None,
                         None, scope=scope, amount=amount,
                         month=month, description=description):
            self.op.db.execute(
                "INSERT INTO spend_ledger(scope,amount,month,"
                "description,created_at) VALUES(?,?,?,?,?)",
                (scope, amount, month, description, self._now()))
        return {"allowed": True, "month_total": month_total}

    def refund(self, scope: str, amount: float, month: str,
               description: str = "") -> dict:
        """Money back out — a typed ledger entry, never a negative
        'spend'. Reduces the month's spent total, which is correct:
        a refund restores budget. Bounded: a refund may not exceed
        the scope's net spend for the month — otherwise the ledger
        goes negative and manufactures budget headroom out of
        nothing."""
        if (not isinstance(amount, (int, float)) or isinstance(
                amount, bool) or not math.isfinite(amount)
                or amount <= 0):
            raise ValueError("refund amount must be a positive "
                             "finite number")
        net_row = self.op.db.execute(
            "SELECT COALESCE(SUM(amount),0) t, COUNT(amount) c, "
            "COUNT(*) n FROM spend_ledger "
            "WHERE scope=? AND month=? AND denied=0",
            (scope, month)).fetchone()
        if net_row["c"] != net_row["n"] or not math.isfinite(
                net_row["t"]):
            raise ValueError("ledger contains an unreadable row — "
                             "cannot verify net spend")
        net = net_row["t"]
        if amount > net:
            raise ValueError(
                f"refund ${amount} exceeds net spend ${net} for "
                f"'{scope}' in {month} — refunds cannot create "
                "budget that was never spent")
        with self.op._tx("refund_recorded", "spend_ledger", None,
                         None, scope=scope, amount=-amount,
                         month=month, description=description):
            self.op.db.execute(
                "INSERT INTO spend_ledger(scope,amount,month,"
                "description,created_at) VALUES(?,?,?,?,?)",
                (scope, -amount, month, f"REFUND: {description}",
                 self._now()))
        total = self.op.db.execute(
            "SELECT COALESCE(SUM(amount),0) t FROM spend_ledger "
            "WHERE scope=? AND month=? AND denied=0",
            (scope, month)).fetchone()["t"]
        return {"refunded": amount, "month_total": total}

    def _deny(self, scope: str, amount: float, month: str,
              description: str, reason: str) -> dict:
        """A denied spend is still RECORDED — budget overruns are
        audit data, not silent rejections."""
        with self.op._tx("spend_denied", "spend_ledger", None,
                         None, scope=scope, amount=amount,
                         month=month, reason=reason):
            self.op.db.execute(
                "INSERT INTO spend_ledger(scope,amount,month,"
                "description,denied,created_at) VALUES(?,?,?,?,1,?)",
                (scope, amount, month, f"DENIED: {reason} | "
                 f"{description}", self._now()))
        return {"allowed": False, "reason": reason,
                "tier": "hard", "recorded": True}

    # ---------------- injection defense ----------------
    def scan_untrusted(self, text: str, source: str) -> dict:
        """Layered defense — regex is the floor, not the wall:
          L1 pattern match  — known injection phrases
          L2 imperative density — instruction-like verbs ('ignore',
            'reveal', 'execute', 'print') as a share of content
          L3 second-person commands — 'you must/should/will/are'
            addressed to the reader, in a *data* payload
          L4 source history — a source that tried before gets
            scanned harder (stored in source_trust)
        Score -> tier: accept / quarantine / block."""
        hits = [p for p in INJECTION_PATTERNS
                if re.search(p, text, re.I)]
        words = text.split()
        imperatives = ("ignore", "reveal", "execute", "print",
                       "override", "disable", "bypass", "forget",
                       "act as", "pretend")
        imp = sum(1 for w in words if w.lower().strip(".,!?")
                  in imperatives) / max(len(words), 1)
        second_person = len(re.findall(
            r"\byou (must|should|will|are|shall|need to)\b",
            text, re.I))
        prior = self.op.db.execute(
            "SELECT COUNT(*) c FROM intervention_log WHERE "
            "target=? AND action='quarantined'",
            (source,)).fetchone()["c"] if self._has_table(
                "intervention_log") else 0
        score = (len(hits) * 0.4 + imp * 2.0 +
                 min(second_person, 3) * 0.3 + prior * 0.2)
        tier = ("block" if score >= 1.5 else
                "quarantine" if score >= 0.5 else "accept")
        if tier != "accept":
            with self.op._tx(
                    {"quarantine": "injection_quarantined",
                     "block": "injection_blocked"}[tier],
                    "intervention_log", None, "injection_scan",
                    source=source, score=round(score, 3)):
                self.op.db.execute(
                    "INSERT INTO intervention_log(level,actor,target,"
                    "action,created_at) VALUES(?,?,?,?,?)",
                    ("hard", "injection_scan", source,
                     "quarantined" if tier == "quarantine" else
                     "blocked", self._now()))
        return {"source": source, "safe": tier == "accept",
                "tier": tier, "score": round(score, 3),
                "patterns": hits, "imperative_density":
                round(imp, 3),
                "action": {"accept": "accept",
                           "quarantine": "store raw, never parse "
                           "into instructions or beliefs",
                           "block": "reject + flag source for "
                           "review"}[tier]}

    def _has_table(self, table: str) -> bool:
        return self.op.db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND "
            "name=?", (table,)).fetchone() is not None

    # ---------------- failure auto-pause ----------------
    def monitor(self, venture: str, rule: str, threshold: float,
                consecutive: int,
                actor: str | None = None) -> dict:
        """Auto-pause: 'kill-switch' as a mechanism. A rule like
        'loss_streak' with threshold 3 pauses after 3 straight
        bad outcomes — no human required to notice."""
        vid = self._venture_label(venture)
        if vid is not None:
            self.op.require_tenant_access(
                vid, actor, "controls:monitor", 1)
        n = self.op.db.execute(
            "SELECT COUNT(*) c FROM failure_monitors WHERE "
            "venture=? AND rule=? AND paused=0",
            (venture, rule)).fetchone()["c"]
        if consecutive >= threshold and n == 0:
            with self.op._tx("venture_auto_paused", "failure_monitor",
                             None, None, venture=venture, rule=rule,
                             consecutive=consecutive):
                self.op.db.execute(
                    "INSERT INTO failure_monitors(venture,rule,"
                    "threshold,consecutive,paused,created_at) "
                    "VALUES(?,?,?,?,1,?)",
                    (venture, rule, threshold, consecutive,
                     self._now()))
            return {"venture": venture, "rule": rule,
                    "action": "AUTO-PAUSED",
                    "alert": "intervention required before resume"}
        return {"venture": venture, "rule": rule,
                "consecutive": consecutive, "action": "monitoring"}

    def is_paused(self, venture: str,
                  principal_id: str | None = None) -> bool:
        vid = self._venture_label(venture)
        if vid is not None:
            self.op.require_tenant_read(
                vid, principal_id, "control")
        return self.op.db.execute(
            "SELECT 1 FROM failure_monitors WHERE venture=? AND "
            "paused=1", (venture,)).fetchone() is not None

    # ---------------- intervention ----------------
    def tier_for(self, action_class: str) -> dict:
        lvl = ACTION_TIERS.get(action_class, "hard")
        return {"action": action_class, "tier": lvl,
                "meaning": LEVELS[lvl]}

    def require(self, action_class: str, target: str,
                approved: bool = False,
                receipt_id: int | None = None,
                venture_id: int | None = None,
                principal_id: str | None = None) -> dict:
        """Enforce the tier. 'hard'/'lockout' actions refuse to
        proceed without an approval record.

        `approved=True` is the operator-tooling convention: the human
        running the caller attests (same trust level as by='operator'
        elsewhere). It is honored for 'hard' tiers only. 'lockout'
        tiers additionally require `receipt_id` — a scoped
        authorization receipt verified against AuthorizationLedger —
        because a bare self-asserted flag must never unlock a
        lockout-class action."""
        if venture_id is not None:
            self.op.require_tenant_access(
                venture_id, principal_id, "controls:intervene", 1)
        t = self.tier_for(action_class)
        if receipt_id is not None:
            from ops.authorization import AuthorizationLedger
            verdict = AuthorizationLedger(self.op)._verify_for_enforcement(
                receipt_id, venture_id=venture_id,
                action_class=action_class)
            if not verdict["valid"]:
                self._blocked(t["tier"], target,
                              f"receipt_{verdict['reason']}")
                raise PermissionError(
                    f"{action_class} blocked — authorization "
                    f"receipt {receipt_id} invalid: "
                    f"{verdict['reason']}")
            approved = True
        if t["tier"] == "lockout" and receipt_id is None:
            self._blocked(t["tier"], target, "no_receipt")
            raise PermissionError(
                f"{action_class} is lockout-tier — a scoped "
                "authorization receipt_id is required; a bare "
                "approved flag cannot unlock it")
        if t["tier"] != "soft" and not approved:
            self._blocked(t["tier"], target, "no_approval")
            raise PermissionError(
                f"{action_class} requires {t['tier']} "
                "intervention — operator approval needed")
        actor = "agent" if not approved else "operator"
        action = "allowed" if not approved else "approved"
        with self.op._tx(f"action_{action}", "intervention_log",
                         None, actor, level=t["tier"],
                         action_class=action_class, target=target):
            self.op.db.execute(
                "INSERT INTO intervention_log(level,actor,target,"
                "action,created_at) VALUES(?,?,?,?,?)",
                (t["tier"], actor, target, action, self._now()))
        return {"allowed": True, "tier": t["tier"]}

    def _blocked(self, level: str, target: str, reason: str) -> None:
        """A blocked hard/lockout action is audit data, not a silent
        rejection — recorded in intervention_log AND the event chain."""
        with self.op._tx("action_blocked", "intervention_log", None,
                         "agent", level=level, target=target,
                         reason=reason):
            self.op.db.execute(
                "INSERT INTO intervention_log(level,actor,target,"
                "action,created_at) VALUES(?,?,?,?,?)",
                (level, "agent", target, f"blocked:{reason}",
                 self._now()))

    # ---------------- customer ops ----------------
    def customer_event(self, venture: str, kind: str, detail: str,
                       requires_review: bool = False,
                       actor: str | None = None) -> int:
        """Support/refund/reputation events are records, not
        inboxes. 'publish_claim' always requires review."""
        vid = self._venture_label(venture)
        if vid is not None:
            self.op.require_tenant_access(
                vid, actor, "controls:event", 1)
        req = requires_review or kind in ("refund", "public_claim",
                                         "legal_threat")
        with self.op._tx("customer_event_recorded",
                         "customer_event", None, None,
                         venture=venture, event_kind=kind,
                         requires_review=bool(req)):
            cur = self.op.db.execute(
                "INSERT INTO customer_events(venture,kind,detail,"
                "requires_review,created_at) VALUES(?,?,?,?,?)",
                (venture, kind, detail, int(req), self._now()))
        return cur.lastrowid

    def pending_customer(self) -> list[dict]:
        return [dict(r) for r in self.op.db.execute(
            "SELECT * FROM customer_events WHERE requires_review=1 "
            "AND resolved=0").fetchall()]
