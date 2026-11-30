"""PSE-X — Predictive Perception & State Estimation Fabric.

The spec's distinction, enforced: observation != state. A tick is
an observation; 'regime transitioning' is an estimated state with
a probability distribution over alternatives.

What exists: ops/sensing.py is a thin signal layer; belief/shift.py
detects regime shift. This module is the deep version:

  - OBSERVATIONS KEEP METADATA: source, event time vs arrival time,
    latency, quality, noise — never reduced to a bare value
  - QUALITY GATE: dup/outlier/stale flagged at ingest; low-quality
    observations are DOWNWEIGHTED, never silently trusted
  - SOURCE FUSION WITH DISAGREEMENT: two feeds that disagree don't
    average — reliability wins and the disagreement is recorded
    as a confidence hit
  - MULTI-HYPOTHESIS STATE: infer() keeps a posterior over state
    hypotheses; premature certainty is a failure
  - CONTRADICTION: sources pointing opposite ways lower state
    confidence — evidence contradiction is not evidence
  - PREDICTIVE PERCEPTION: state -> expected observation ->
    residual. Persistent unexplained residual = change point
  - UNKNOWN-STATE: if no hypothesis explains the observation, the
    answer is NOVEL — confidence drops, not forced classification
  - ACTIVE PERCEPTION: EVI ranks which source would most reduce
    uncertainty — asking is a decision
  - PROVENANCE + VERSIONING: every state estimate carries its
    evidence chain; old states are kept, not overwritten
"""
import json
import math
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS observations(
  id INTEGER PRIMARY KEY, source TEXT, kind TEXT, value REAL,
  ts_event REAL, ts_arrival REAL, latency_ms REAL, quality REAL,
  noise REAL DEFAULT 0.05, missingness REAL DEFAULT 0,
  provenance TEXT, flagged TEXT, created_at REAL);
CREATE TABLE IF NOT EXISTS sources(
  name TEXT PRIMARY KEY, reliability REAL DEFAULT 0.9,
  mean_latency_ms REAL DEFAULT 0, failures INTEGER DEFAULT 0,
  obs_n INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS state_beliefs(
  id INTEGER PRIMARY KEY, kind TEXT, hypothesis TEXT,
  probability REAL, evidence TEXT, confidence REAL,
  created_at REAL, superseded_by INTEGER);
CREATE TABLE IF NOT EXISTS residuals(
  id INTEGER PRIMARY KEY, kind TEXT, predicted REAL,
  observed REAL, residual REAL, explained INTEGER,
  created_at REAL);
CREATE TABLE IF NOT EXISTS change_points(
  id INTEGER PRIMARY KEY, kind TEXT, from_h TEXT, to_h TEXT,
  confidence REAL, evidence TEXT, created_at REAL);
CREATE TABLE IF NOT EXISTS anomalies(
  id INTEGER PRIMARY KEY, kind TEXT, value REAL,
  classification TEXT, confidence REAL, created_at REAL);
"""

# consecutive unexplained residuals before a change point fires
CHANGEPOINT_N = 4
# posterior peak below this = we don't know what state we're in
NOVEL_STATE_THRESHOLD = 0.45


class PerceptionFabric:
    def __init__(self, op):
        self.op = op
        self._last = 0.0
        self._cur_source = ""
        op.db.executescript(SCHEMA)
        cols = {r['name'] for r in op.db.execute('PRAGMA table_info(observations)')}
        for name in ('event_id','origin_id','units','subject','currency',
                     'period','corrects_id','owner_id'):
            if name not in cols: op.db.execute(f'ALTER TABLE observations ADD COLUMN {name} TEXT')
        op.db.commit()

    def _now(self) -> float:
        t = max(time.time(), self._last + 0.001)
        self._last = t
        return t

    # ---------------- ingestion ----------------
    def observe(self, source: str, kind: str, value: float | None,
                ts_event: float | None = None, quality: float = 1.0,
                noise: float = 0.05, provenance: str = "", *,
                event_id: str | None = None, origin_id: str | None = None,
                units: str | None = None,
                subject: str | None = None, currency: str | None = None,
                period: str | None = None, corrects_id: str | None = None,
                owner_id: str | None = None) -> int:
        """Never stores a bare value — every observation carries
        source, event time, arrival time, latency, quality."""
        now = self._now()
        if value is not None and (isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value)):
            raise ValueError('value must be finite or explicitly unknown')
        if not 0 <= quality <= 1 or not math.isfinite(quality):
            raise ValueError('quality must be between zero and one')
        te = ts_event if ts_event is not None else time.time()
        latency = max(0.0, (now - te) * 1000)
        self._cur_source = source
        flags = self._quality_gate(kind, value, te, now)
        if event_id is not None and self.op.db.execute(
                'SELECT 1 FROM observations WHERE source=? AND kind=? AND event_id=?', (source,kind,event_id)).fetchone():
            flags.append('duplicate')
        if origin_id is not None and self.op.db.execute(
                'SELECT 1 FROM observations WHERE origin_id=? AND source!=?', (origin_id, source)).fetchone():
            flags.append('copied_evidence')
        self.op.db.execute(
            "INSERT INTO sources(name,reliability,obs_n) "
            "VALUES(?,?,1) ON CONFLICT(name) DO UPDATE SET "
            "obs_n=obs_n+1", (source, 0.9))
        cur = self.op.db.execute(
            "INSERT INTO observations(source,kind,value,ts_event,"
            "ts_arrival,latency_ms,quality,noise,provenance,"
            "flagged,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (source, kind, value, te, now, latency, quality,
             noise, provenance, ",".join(flags), now))
        self.op.db.commit()
        self.op.db.execute('UPDATE observations SET event_id=?,origin_id=?,units=?,missingness=?,subject=?,currency=?,period=?,corrects_id=?,owner_id=? WHERE id=?',
                          (event_id,origin_id,units,int(value is None),
                           subject,currency,period,corrects_id,owner_id,
                           cur.lastrowid))
        self.op.db.commit()
        return cur.lastrowid

    def _quality_gate(self, kind: str, value: float,
                      ts_event: float, now: float) -> list[str]:
        flags = []
        if value is None:
            return ['missing']
        # outlier vs recent history
        hist = [r["value"] for r in self.op.db.execute(
            "SELECT value FROM observations WHERE kind=? AND value IS NOT NULL ORDER BY "
            "ts_event DESC LIMIT 30", (kind,)).fetchall()]
        if len(hist) >= 5:
            m = sum(hist) / len(hist)
            sd = math.sqrt(sum((v - m) ** 2 for v in hist) /
                           len(hist)) or 1e-6
            if abs(value - m) > 4 * sd:
                flags.append("outlier")
        if now - ts_event > 60:
            flags.append("stale")
        return flags

    # ---------------- source fusion ----------------
    def fuse(self, kind: str) -> dict:
        """Sources disagreeing on the same kind: reliability-weighted
        fusion + the disagreement itself lowers confidence — it is
        evidence of corruption or regime break, not noise."""
        rows = self.op.db.execute(
            "SELECT o.*, s.reliability FROM observations o JOIN "
            "sources s ON s.name=o.source WHERE o.kind=? AND "
            "o.id IN (SELECT MAX(id) FROM observations WHERE "
            "kind=? GROUP BY source)", (kind, kind)).fetchall()
        # Freshness changes after ingestion, including while a process sleeps.
        rows = [r for r in rows if r['value'] is not None and r['quality'] > 0
                and r['ts_event'] <= time.time() and time.time()-r['ts_event'] <= 60
                and not {'stale','duplicate'} & set(r['flagged'].split(','))]
        if not rows:
            return {"kind": kind, "value": None, 'confidence': 0, 'sources': 0}
        units = {r['units'] for r in rows}
        if len(units) > 1:
            return {'kind':kind,'value':None,'confidence':0,'reason':'incompatible or unknown units'}
        origins = {}
        for r in rows: origins.setdefault(r['origin_id'] or ('source:'+r['source']), r)
        rows = list(origins.values())
        ws = sum(r["reliability"] * r["quality"] for r in rows)
        if ws <= 0:
            return {'kind':kind,'value':None,'confidence':0,'sources':0,'reason':'no usable source weight'}
        val = sum(r["value"] * r["reliability"] * r["quality"]
                  for r in rows) / ws
        vals = [r["value"] for r in rows]
        spread = (max(vals) - min(vals)) if len(vals) > 1 else 0
        scale = abs(sum(vals) / len(vals)) or 1.0
        disagree = spread / scale
        conf = max(0, 1.0 - disagree * 3) * min(1, ws / len(rows))
        return {"kind": kind, "value": round(val, 5),
                "sources": len(rows), "spread": round(spread, 5),
                "disagreement": round(disagree, 4),
                "confidence": round(conf, 3), 'units':next(iter(units)),
                'confidence_basis':'uncalibrated heuristic; origins are reported, not verified'}

    # ---------------- latent state inference ----------------
    def infer_state(self, kind: str, hypotheses: list[str],
                    likelihood: dict[str, float],
                    evidence: str = "") -> dict:
        """Bayesian update over a hypothesis set. Likelihood is
        P(observation | hypothesis) for the CURRENT evidence.
        Keeps the full posterior — never collapses to argmax."""
        prior = self._current_beliefs(kind)
        post = {}
        for h in hypotheses:
            p = prior.get(h, 1.0 / len(hypotheses))
            post[h] = p * max(likelihood.get(h, 1e-6), 1e-6)
        total = sum(post.values()) or 1.0
        post = {h: v / total for h, v in post.items()}
        peak = max(post.values())
        novel = peak < NOVEL_STATE_THRESHOLD
        conf = peak if not novel else peak * 0.5
        for h, p in post.items():
            self.op.db.execute(
                "INSERT INTO state_beliefs(kind,hypothesis,"
                "probability,evidence,confidence,created_at) "
                "VALUES(?,?,?,?,?,?)",
                (kind, h, p, evidence, conf, self._now()))
        self.op.db.commit()
        out = {"kind": kind, "posterior":
               {k: round(v, 3) for k, v in post.items()},
               "peak": round(peak, 3),
               "confidence": round(conf, 3)}
        if novel:
            out["state"] = "NOVEL"
            out["meaning"] = ("no hypothesis explains the evidence "
                              "— reduce confidence, gather "
                              "information, don't force a label")
        else:
            out["state"] = max(post, key=post.get)
        return out

    def _current_beliefs(self, kind: str) -> dict:
        rows = self.op.db.execute(
            "SELECT hypothesis,probability FROM state_beliefs WHERE "
            "id IN (SELECT MAX(id) FROM state_beliefs WHERE kind=? "
            "GROUP BY hypothesis)", (kind,)).fetchall()
        return {r["hypothesis"]: r["probability"] for r in rows}

    # ---------------- predictive perception ----------------
    def check_residual(self, kind: str, predicted: float,
                       observed: float, tolerance: float = 0.5) -> dict:
        """State hypothesis -> expected observation -> residual.
        Persistent unexplained residual = the world changed."""
        res = observed - predicted
        explained = abs(res) <= tolerance
        self.op.db.execute(
            "INSERT INTO residuals(kind,predicted,observed,"
            "residual,explained,created_at) VALUES(?,?,?,?,?,?)",
            (kind, predicted, observed, res, int(explained),
             self._now()))
        self.op.db.commit()
        out = {"residual": round(res, 4), "explained": explained}
        if not explained:
            # count the unexplained streak
            streak = 0
            for r in self.op.db.execute(
                    "SELECT explained FROM residuals WHERE kind=? "
                    "ORDER BY created_at DESC",
                    (kind,)).fetchall():
                if r["explained"]:
                    break
                streak += 1
            out["unexplained_streak"] = streak
            if streak >= CHANGEPOINT_N:
                out["change_point"] = True
                self.op.db.execute(
                    "INSERT INTO change_points(kind,confidence,"
                    "created_at) VALUES(?,?,?)",
                    (kind, min(0.95, 0.5 + streak * 0.1),
                     self._now()))
                self.op.db.commit()
        return out

    # ---------------- active perception ----------------
    def active_perception(self, candidates: list[dict]) -> dict:
        """EVI-ranked information acquisition: what observation
        would most reduce uncertainty per cost?"""
        scored = []
        for c in candidates:
            gain = c.get("information_gain", 0)
            cost = (c.get("latency_cost", 0) +
                    c.get("compute_cost", 0) +
                    c.get("data_cost", 0)) or 0.01
            scored.append({"source": c["source"], "evi": gain,
                           "cost": cost,
                           "ratio": round(gain / cost, 3)})
        scored.sort(key=lambda x: -x["ratio"])
        best = scored[0] if scored else None
        return {"acquire": best["source"] if best else None,
                "ranked": scored}

    # ---------------- state vector ----------------
    def state_vector(self) -> dict:
        """Canonical snapshot: latent beliefs + confidence +
        anomalies + provenance. This is what cognition consumes —
        never raw observations."""
        kinds = [r["kind"] for r in self.op.db.execute(
            "SELECT DISTINCT kind FROM state_beliefs").fetchall()]
        latent = {}
        for k in kinds:
            latent[k] = self._current_beliefs(k)
        anomalies = [dict(r) for r in self.op.db.execute(
            "SELECT * FROM anomalies ORDER BY created_at DESC "
            "LIMIT 10").fetchall()]
        cps = [dict(r) for r in self.op.db.execute(
            "SELECT * FROM change_points ORDER BY created_at DESC "
            "LIMIT 5").fetchall()]
        return {"latent": latent, "anomalies": anomalies,
                "change_points": cps,
                "version": self._now(),
                "note": "beliefs are distributions — downstream "
                        "consumes the full posterior"}
