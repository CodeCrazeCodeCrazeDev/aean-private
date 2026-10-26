"""Entrepreneurial Engine — the composition layer that turns the
cognitive stack into a venture system.

The spec's hard rules made structural:

  PAIN BEFORE PRODUCT: an opportunity without answered pain
  questions cannot advance — 'clever' is not evidence

  SCORE != CONFIDENCE: opportunity A {score 83, conf .42} is NOT
  opportunity B {score 79, conf .91} — stored separately, compared
  on score * confidence

  UNIT ECONOMICS AS HARD GATE: CAC/LTV/payback computed and
  stress-tested; surviving base case but dying under 'CAC +40%'
  is a red flag, not a footnote

  KILL != FAILURE: explicit death criteria; sunk cost is not a
  reason to continue

  PIVOT PRESERVES THE PROBLEM: solutions die, problems persist —
  the venture graph holds problem -> [solution A x, solution B x,
  solution C ok]

  CHEAPEST KILLER EXPERIMENT: experiments ranked by
  information_gain / cost — the one that most cheaply can KILL
  the hypothesis wins, not the most informative overall

  CAPITAL ALLOCATION: portfolio across ventures by
  expected_value * confidence * optionality / (capital + risk)

  OPTION VALUE: a venture that creates 10 future options can beat
  one with higher expected profit but no new options

Composition: this engine does NOT re-implement perception /
hypotheses / simulation — it CALLS them. The venture pipeline is
  pain -> hypothesis -> research -> adversary -> simulate ->
  experiment -> unit economics -> build/kill/pivot -> outcome ->
  memory
each step enforced by a gate, never by prose.
"""
import json
import math
import time
from .domain_schema import ensure_domain_schema, venture_id

SCHEMA = """
CREATE TABLE IF NOT EXISTS pain_records(
  id INTEGER PRIMARY KEY, venture TEXT, who TEXT, frequency REAL,
  cost REAL, current_solution TEXT, inadequacy TEXT,
  willingness_to_pay REAL, answered TEXT, created_at REAL);
CREATE TABLE IF NOT EXISTS opportunities(
  id INTEGER PRIMARY KEY, venture TEXT, description TEXT,
  market_size REAL, pain_intensity REAL, wtp REAL,
  competition REAL, feasibility REAL, capital_req REAL,
  time_to_revenue REAL, optionality REAL,
  score REAL, confidence REAL, evidence_quality REAL,
  unknowns TEXT, status TEXT DEFAULT 'candidate',
  created_at REAL);
CREATE TABLE IF NOT EXISTS venture_graph(
  id INTEGER PRIMARY KEY, problem TEXT NOT NULL,
  solution TEXT NOT NULL, status TEXT DEFAULT 'proposed',
  kill_reason TEXT, created_at REAL);
CREATE TABLE IF NOT EXISTS experiments(
  id INTEGER PRIMARY KEY, hypothesis_id INTEGER,
  venture TEXT, design TEXT, cost REAL, info_gain REAL,
  can_kill INTEGER, result TEXT, created_at REAL);
CREATE TABLE IF NOT EXISTS unit_economics(
  id INTEGER PRIMARY KEY, venture TEXT, cac REAL, ltv REAL,
  margin REAL, payback_months REAL, churn REAL,
  stress_results TEXT, created_at REAL);
CREATE TABLE IF NOT EXISTS capital_alloc(
  id INTEGER PRIMARY KEY, venture TEXT, allocated REAL,
  expected_value REAL, confidence REAL, optionality REAL,
  rank_score REAL, created_at REAL);
"""

BUSINESS_MODELS = ["saas", "marketplace", "api", "service",
                   "licensing", "usage", "subscription",
                   "transaction_fee"]


class EntrepreneurEngine:
    def __init__(self, op):
        self.op = op
        self._last = 0.0
        ensure_domain_schema(op)
        op.db.executescript(SCHEMA)
        columns = {r['name'] for r in op.db.execute('PRAGMA table_info(pain_records)')}
        if 'answered' not in columns:
            op.db.execute('ALTER TABLE pain_records ADD COLUMN answered TEXT')
        if 'structured' not in columns:
            op.db.execute("ALTER TABLE pain_records ADD COLUMN structured TEXT DEFAULT '{}'")
        op.db.commit()

    def _now(self) -> float:
        t = max(time.time(), self._last + 0.001)
        self._last = t
        return t

    # ---------------- pain gate ----------------
    def record_pain(self, venture: str, who: str, frequency: float,
                    cost: float, current_solution: str,
                    inadequacy: str,
                    willingness_to_pay: float,
                    answered: list[str] | None = None,
                    structured: dict | None = None,
                    session_id: str | None = None) -> int:
        """Pain evidence. `answered` lists which fields were
        ACTUALLY answered — an explicit 'I will not pay' is a
        real zero, not missing data."""
        for name, v in (("who", who), ("current_solution",
                                       current_solution),
                        ("inadequacy", inadequacy)):
            if not isinstance(v, str):
                raise ValueError(f"pain field '{name}' must be text")
        for name, v in (("frequency", frequency), ("cost", cost),
                        ("willingness_to_pay", willingness_to_pay)):
            if (isinstance(v, bool) or not isinstance(v, (int, float))
                    or not math.isfinite(v) or v < 0):
                raise ValueError(f"pain field '{name}' must be a "
                                 "finite number >= 0")
        known = {"who", "frequency", "cost", "current_solution",
                 "inadequacy", "willingness_to_pay"}
        if answered is not None and not set(answered) <= known:
            raise ValueError("answered contains unknown fields: "
                             f"{sorted(set(answered) - known)}")
        self._check_session(venture,session_id)
        cur = self.op.db.execute(
            "INSERT INTO pain_records(venture,who,frequency,cost,"
            "current_solution,inadequacy,willingness_to_pay,"
            "answered,created_at,structured) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (venture, who, frequency, cost, current_solution,
             inadequacy, willingness_to_pay,
             json.dumps(answered if answered is not None else ["who", "frequency", "cost",
                                     "current_solution",
                                     "inadequacy",
                                     "willingness_to_pay"]),
             self._now(), json.dumps(structured or {})))
        if session_id is not None:
            self.op.db.execute('UPDATE interview_sessions SET pain_id=? WHERE id=?',(cur.lastrowid,session_id))
        self.op.db.commit()
        return cur.lastrowid

    def _check_session(self,venture,session_id):
        if session_id is None: return
        row=self.op.db.execute('SELECT venture_id FROM interview_sessions WHERE id=?',(session_id,)).fetchone()
        if row is None or row['venture_id']!=venture_id(self.op,venture):
            raise PermissionError('session does not belong to this venture')

    def pain_gate(self, venture: str, record_id: int | None = None) -> dict:
        """Refuse to build something merely because it sounds clever.
        All five questions must be answered with real values."""
        if record_id is not None:
            r=self.op.db.execute('SELECT * FROM pain_records WHERE venture=? AND id=?',(venture,record_id)).fetchone()
        else:
            r = self.op.db.execute(
                'SELECT * FROM pain_records WHERE venture=? ORDER BY created_at DESC,id DESC LIMIT 1',
                (venture,)).fetchone()
        if not r:
            return {"pass": False, "missing": "no pain evidence",
                    "reason": "pain-before-product gate"}
        answered = set(json.loads(r['answered'])) if r['answered'] is not None else {
            'who', 'frequency', 'cost', 'current_solution', 'inadequacy', 'willingness_to_pay'}
        # 'answered' is what the customer actually said — an
        # explicit zero ('I will not pay') counts as answered
        missing = [f for f in ("who", "current_solution",
                               "inadequacy",
                               "frequency", "cost",
                               "willingness_to_pay")
                   if f not in answered]
        # Presence in `answered` is necessary, not sufficient: a
        # recorded blank string or a nonsensical negative value is
        # still missing data, not pain evidence.
        for f in ("who", "current_solution", "inadequacy"):
            if f in answered and not str(r[f] or '').strip():
                missing.append(f)
        for f in ("frequency", "cost", "willingness_to_pay"):
            v = r[f]
            if f in answered and (v is None or not isinstance(
                    v, (int, float)) or not math.isfinite(v) or v < 0):
                missing.append(f)
        ok = not missing
        return {"pass": ok, "venture": venture,
                "pain_score": round(r["frequency"] * r["cost"] *
                                    r["willingness_to_pay"], 3),
                "missing": missing,
                "gate": "answered pain questions" if ok else
                        f"unanswered: {missing}"}

    # ---------------- opportunity scoring ----------------
    def score_opportunity(self, venture: str, description: str,
                          market_size: float, pain_intensity: float,
                          wtp: float, competition: float,
                          feasibility: float, capital_req: float,
                          time_to_revenue: float,
                          optionality: float,
                          evidence_quality: float,
                          unknowns: list[str], session_id: str | None = None) -> dict:
        """Score AND confidence are separate rows. A clever idea
        with thin evidence scores lower than a boring idea with
        real pain data."""
        self._check_session(venture,session_id)
        score = (market_size * .15 + pain_intensity * .2 +
                 wtp * .15 + (1 - competition) * .1 +
                 feasibility * .15 + optionality * .1 +
                 (1 - capital_req) * .1 + (1 - time_to_revenue) * .05)
        conf = min(0.95, evidence_quality *
                   (1 - len(unknowns) * 0.1))
        cur = self.op.db.execute(
            "INSERT INTO opportunities(venture_id,venture,description,"
            "market_size,pain_intensity,wtp,competition_score,"
            "feasibility,capital_req,time_to_revenue,optionality,"
            "score,confidence,evidence_quality,unknowns,"
            "created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (venture_id(self.op, venture), venture, description, market_size, pain_intensity,
             wtp, competition, feasibility, capital_req,
             time_to_revenue, optionality, score, conf,
             evidence_quality, json.dumps(unknowns), self._now()))
        if session_id is not None:
            self.op.db.execute('UPDATE interview_sessions SET opportunity_id=? WHERE id=?',(cur.lastrowid,session_id))
        self.op.db.commit()
        # score * confidence: a high-score guess < lower-score fact
        return {"id": cur.lastrowid, "score": round(score, 3),
                "confidence": round(conf, 3),
                "effective": round(score * conf, 3),
                "unknowns": unknowns}

    # ---------------- cheapest killer experiment ----------------
    def choose_experiment(self, candidates: list[dict]) -> dict:
        """Rank by (info_gain * can_kill) / cost. The experiment
        that most cheaply can FALSIFY wins — confirmation-seeking
        experiments are a waste."""
        for c in candidates:
            c["value"] = (c.get("info_gain", 0) *
                          c.get("can_kill", 0.5)) / \
                         max(c.get("cost", 0.01), 0.01)
        best = max(candidates, key=lambda c: c["value"])
        return {"chosen": best["design"],
                "value": round(best["value"], 3),
                "ranked": sorted(
                    [{"design": c["design"],
                      "value": round(c["value"], 3)}
                     for c in candidates], key=lambda x: -x["value"])}

    # ---------------- unit economics ----------------
    def unit_economics(self, venture: str, cac: float, ltv: float,
                       margin: float, payback_months: float,
                       churn: float) -> dict:
        """Hard gate: healthy base case AND surviving stress.
        Rejects invalid financials AND unknown ventures — schema
        unification, not vibes."""
        for name, v in {"cac": cac, "ltv": ltv, "margin": margin,
                        "payback_months": payback_months,
                        "churn": churn}.items():
            if not isinstance(v, (int, float)) or \
                    math.isnan(v) or math.isinf(v) or v < 0:
                raise ValueError(f"{name}={v} is not a valid "
                                 "financial input")
        if not self.op.db.execute(
                "SELECT 1 FROM pain_records WHERE venture=?",
                (venture,)).fetchone():
            raise ValueError(f"venture '{venture}' has no pain "
                             "record — unit economics before "
                             "evidence is fiction")
        # Stress: CAC+40%, LTV-25%, churn+50%.
        if margin > 1 or churn > 1:
            raise ValueError('margin and churn must be fractions between 0 and 1')
        base = {"ltv_cac": ltv / max(cac, 0.01),
                "healthy": margin > 0 and ltv > 3 * cac and payback_months < 12}
        stresses = {}
        for name, (dc, dl, dh) in {
            "cac+40%": (1.4, 1.0, 1.0),
            "ltv-25%": (1.0, 0.75, 1.0),
            "churn+50%": (1.0, 1.0, 1.5)}.items():
            sc, sl, sh = cac * dc, ltv * dl, churn * dh
            # stress uses a TIGHTER bound than base (2.5 not 3):
            # a venture that's marginal in base must still clear a
            # floor under stress, or it's fragile by design
            surv = sl > 2.5 * sc and sh < 0.12
            stresses[name] = {"survives": surv,
                              "ltv_cac": round(sl / max(sc, .01), 2)}
        red_flags = [k for k, v in stresses.items()
                     if not v["survives"]]
        self.op.db.execute(
            "INSERT INTO unit_economics(venture,cac,ltv,margin,"
            "payback_months,churn,stress_results,created_at) "
            "VALUES(?,?,?,?,?,?,?,?)",
            (venture, cac, ltv, margin, payback_months, churn,
             json.dumps(stresses), self._now()))
        self.op.db.commit()
        return {"venture": venture, "base": base,
                "stresses": stresses, "red_flags": red_flags,
                "verdict": "healthy" if base["healthy"]
                and not red_flags else "fragile" if
                base["healthy"] else "unhealthy"}

    # ---------------- venture graph / pivot / kill ----------------
    def propose_solution(self, problem: str, solution: str) -> int:
        cur = self.op.db.execute(
            "INSERT INTO venture_graph(problem,solution,status,"
            "created_at) VALUES(?,?,?,?)",
            (problem, solution, "proposed", self._now()))
        self.op.db.commit()
        return cur.lastrowid

    def kill(self, vid: int, reason: str) -> dict:
        """KILL != FAIL. A venture dies when death criteria fire —
        sunk cost is not a reason."""
        self.op.db.execute(
            "UPDATE venture_graph SET status='killed',kill_reason=?"
            " WHERE id=?", (reason, vid))
        self.op.db.commit()
        return {"killed": vid, "reason": reason,
                "note": "killed is a decision, not an accident"}

    def pivot(self, problem: str, new_solution: str) -> int:
        """The problem persists; only the solution dies."""
        return self.propose_solution(problem, new_solution)

    def venture_graph(self, problem: str) -> dict:
        rows = self.op.db.execute(
            "SELECT * FROM venture_graph WHERE problem=? "
            "ORDER BY created_at", (problem,)).fetchall()
        return {"problem": problem,
                "solutions": [{"solution": r["solution"],
                               "status": r["status"],
                               "kill_reason": r["kill_reason"]}
                              for r in rows],
                "note": "problems persist; solutions evolve"}

    # ---------------- capital allocation ----------------
    def allocate(self, ventures: list[dict],
                 capital: float) -> dict:
        """Portfolio: EV * confidence * (1 + optionality) /
        (capital_req + risk). Not 'highest projected return'."""
        if not isinstance(capital, (int, float)) or not math.isfinite(capital) or capital < 0:
            raise ValueError('capital must be finite and nonnegative')
        for v in ventures:
            for name in ('expected_value', 'confidence', 'optionality', 'capital_req', 'risk'):
                value = v.get(name, 0)
                if not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
                    raise ValueError(f'{name} must be finite and nonnegative')
        if not ventures:
            return {'allocations': [], 'unallocated': capital, 'chosen_first': None}
        ventures = [dict(v) for v in ventures]
        for v in ventures:
            v["rank"] = (v.get("expected_value", 0) *
                         v.get("confidence", 0.5) *
                         (1 + v.get("optionality", 0))) / \
                        max(v.get("capital_req", 0.01) +
                            v.get("risk", 0.1), 0.01)
        ventures.sort(key=lambda v: -v["rank"])
        alloc, remaining = [], capital
        for v in ventures:
            take = min(remaining, v.get("capital_req", remaining))
            v["allocated"] = round(take, 3)
            remaining -= take
            alloc.append(v["name"])
        self.op.db.executemany(
            "INSERT INTO capital_alloc(venture,allocated,expected_value,confidence,optionality,rank_score,created_at) VALUES(?,?,?,?,?,?,?)",
            [(v['name'],v['allocated'],v.get('expected_value',0),v.get('confidence',.5),v.get('optionality',0),v['rank'],self._now()) for v in ventures])
        self.op.db.commit()
        return {"allocations": [{"venture": v["name"],
                                 "allocated": v["allocated"],
                                 "rank": round(v["rank"], 3)}
                                for v in ventures],
                "unallocated": round(remaining, 3),
                "chosen_first": alloc[0] if alloc else None}

    # ---------------- the master tick ----------------
    def tick(self, venture: str) -> dict:
        """One pass through the pipeline. Each stage is a GATE —
        nothing advances on vibes."""
        pain = self.pain_gate(venture)
        out = {"venture": venture, "pain_gate": pain}
        if not pain["pass"]:
            out["action"] = ("research the pain — cannot design "
                             "without it")
            return out
        ue = self.op.db.execute(
            "SELECT * FROM unit_economics WHERE venture=? ORDER BY "
            "created_at DESC LIMIT 1", (venture,)).fetchone()
        out["unit_econ"] = dict(ue) if ue else "not yet measured"
        healthy_base=bool(ue and ue['margin']>0 and ue['ltv']>3*ue['cac'] and ue['payback_months']<12)
        out["action"] = "build" if healthy_base and json.loads(
            ue["stress_results"]) and not any(
                not v["survives"] for v in
                json.loads(ue["stress_results"]).values()) \
            else "validate unit economics first"
        return out
