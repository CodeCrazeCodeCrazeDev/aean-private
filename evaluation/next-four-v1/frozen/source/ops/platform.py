"""Platform Risk monitor (spec §7.8) — the most likely way a
distribution system goes to zero overnight is a platform ban.

There's no real channel here yet — this is the INTERFACE the
channel adapters feed: ingest health signals, derive standing,
throttle before a ban rather than after.

  register_channel() -> health_signal() -> standing() -> throttle()

Standing levels: clean -> warned -> throttled -> banned.
A 'reach dropped 40% without content changes' is a signal, not a
metric — the monitor reacts to standing degradation before the
platform acts.
"""
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS channels(
  id INTEGER PRIMARY KEY, platform TEXT, handle TEXT,
  standing TEXT DEFAULT 'clean', frequency_cap REAL DEFAULT 1.0,
  created_at REAL);
CREATE TABLE IF NOT EXISTS channel_signals(
  id INTEGER PRIMARY KEY, channel_id INTEGER, kind TEXT,
  value REAL, detail TEXT, created_at REAL);
"""

# signal kinds: warning, reach_drop, error_rate, verification_ask,
# ban_notice. Standing derives from the worst recent signal.
STANDING_ORDER = ["clean", "warned", "throttled", "banned"]
THROTTLE = {"clean": 1.0, "warned": 0.5, "throttled": 0.1,
            "banned": 0.0}


class PlatformRisk:
    def __init__(self, op):
        self.op = op
        self._last = 0.0
        op.db.executescript(SCHEMA)
        op.db.commit()

    def _now(self) -> float:
        t = max(time.time(), self._last + 0.001)
        self._last = t
        return t

    def register_channel(self, platform: str, handle: str,
                         frequency_cap: float = 1.0) -> int:
        cur = self.op.db.execute(
            "INSERT INTO channels(platform,handle,frequency_cap,"
            "created_at) VALUES(?,?,?,?)",
            (platform, handle, frequency_cap, self._now()))
        self.op.db.commit()
        return cur.lastrowid

    def health_signal(self, channel_id: int, kind: str,
                      value: float, detail: str = "") -> dict:
        """Ingest a signal: 'warning' (platform notice),
        'reach_drop' (fraction lost), 'error_rate', 'ban_notice'."""
        self.op.db.execute(
            "INSERT INTO channel_signals(channel_id,kind,value,"
            "detail,created_at) VALUES(?,?,?,?,?)",
            (channel_id, kind, value, detail, self._now()))
        standing = self._derive_standing(channel_id)
        self.op.db.execute(
            "UPDATE channels SET standing=? WHERE id=?",
            (standing, channel_id))
        self.op.db.commit()
        return {"channel": channel_id, "kind": kind,
                "standing": standing,
                "throttle": THROTTLE[standing]}

    def _derive_standing(self, cid: int) -> str:
        worst = "clean"
        for r in self.op.db.execute(
                "SELECT kind,value FROM channel_signals WHERE "
                "channel_id=? ORDER BY created_at DESC LIMIT 20",
                (cid,)).fetchall():
            if r["kind"] == "ban_notice":
                return "banned"
            if r["kind"] == "warning" or \
                    (r["kind"] == "reach_drop" and r["value"] > .5):
                worst = "throttled" if worst in (
                    "clean", "warned") or worst == "throttled" \
                    else worst
                worst = "throttled"
            elif r["kind"] == "reach_drop" and r["value"] > .2 \
                    and worst == "clean":
                worst = "warned"
            elif r["kind"] == "error_rate" and r["value"] > .05 \
                    and worst == "clean":
                worst = "warned"
        return worst

    def standing(self, channel_id: int) -> dict:
        c = self.op.db.execute(
            "SELECT * FROM channels WHERE id=?",
            (channel_id,)).fetchone()
        return {"platform": c["platform"], "handle": c["handle"],
                "standing": c["standing"],
                "throttle": THROTTLE[c["standing"]]}

    def diversification_health(self) -> dict:
        """One channel = one point of failure. A single channel
        carrying all volume is itself the risk."""
        rows = self.op.db.execute(
            "SELECT platform,standing FROM channels").fetchall()
        live = [r for r in rows if r["standing"] != "banned"]
        return {"channels": len(rows), "live": len(live),
                "fragile": len(live) <= 1,
                "note": "single-channel volume is a single point "
                        "of failure" if len(live) <= 1 else
                        "volume spread across channels"}
