"""Identity resolution — the same person across channels is one
customer, not N records (spec §7.10).

  observe(email|phone|handle|device) -> canonical customer_id
  Union-find merge: when two identifiers are seen together, the
  customers merge — 'search-trend signal', 'cold lead', and
  'buyer' are the same row, not three fragments.
  Merge is PROVENANCED — every join records which identifiers
  bridged it, so a bad merge is auditable/reversible.
"""
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS identities(
  id INTEGER PRIMARY KEY, customer_id INTEGER,
  kind TEXT, value TEXT, created_at REAL,
  UNIQUE(kind, value));
CREATE TABLE IF NOT EXISTS id_merges(
  id INTEGER PRIMARY KEY, from_cid INTEGER, to_cid INTEGER,
  via_kind TEXT, via_value TEXT, created_at REAL);
CREATE TABLE IF NOT EXISTS customer_seq(id INTEGER PRIMARY KEY);
"""


class IdentityResolver:
    def __init__(self, op):
        self.op = op
        self._last = 0.0
        op.db.executescript(SCHEMA)
        op.db.commit()

    def _now(self) -> float:
        t = max(time.time(), self._last + 0.001)
        self._last = t
        return t

    def _new_customer(self) -> int:
        cur = self.op.db.execute("INSERT INTO customer_seq "
                                 "DEFAULT VALUES")
        return cur.lastrowid

    def _find(self, kind: str, value: str) -> int | None:
        r = self.op.db.execute(
            "SELECT customer_id FROM identities WHERE kind=? AND "
            "value=?", (kind, value)).fetchone()
        return r["customer_id"] if r else None

    def observe(self, identifiers: list[dict]) -> int:
        """See a person via any set of identifiers. If any pair of
        them already map to different customers, the customers
        merge — that's the resolution."""
        hits = [self._find(i["kind"], i["value"])
                for i in identifiers]
        known = [c for c in hits if c is not None]
        cid = min(known) if known else self._new_customer()
        # merge any other customer_ids found
        for other in set(known) - {cid}:
            self.op.db.execute(
                "UPDATE identities SET customer_id=? WHERE "
                "customer_id=?", (cid, other))
            self.op.db.execute(
                "INSERT INTO id_merges(from_cid,to_cid,via_kind,"
                "via_value,created_at) VALUES(?,?,?,?,?)",
                (other, cid,
                 identifiers[0]["kind"],
                 identifiers[0]["value"], self._now()))
        for i in identifiers:
            if self._find(i["kind"], i["value"]) is None:
                self.op.db.execute(
                    "INSERT INTO identities(customer_id,kind,value,"
                    "created_at) VALUES(?,?,?,?)",
                    (cid, i["kind"], i["value"], self._now()))
        self.op.db.commit()
        return cid

    def resolve(self, kind: str, value: str) -> int | None:
        return self._find(kind, value)

    def merges(self) -> list[dict]:
        return [dict(r) for r in self.op.db.execute(
            "SELECT * FROM id_merges").fetchall()]

    def n_customers(self) -> int:
        return self.op.db.execute(
            "SELECT COUNT(DISTINCT customer_id) c FROM identities"
            ).fetchone()["c"]
