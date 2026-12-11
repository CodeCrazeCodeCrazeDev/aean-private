"""Entrepreneurial calculations and a conservative shared decision gate.

Pain completeness is not verified demand. Opportunity scores/confidence,
experiment information gain and portfolio rankings are heuristics over supplied
inputs. Financial ratios stress-test assumptions; they do not measure a market.
Kill/pivot records are proposals and allocation is planning arithmetic.

tick()/assess_business() share the business policy with ResearchSystem. Neither
grants authority to build, spend, contact customers, train or deploy. Research
coordination, bounded execution and measured manual outcomes live respectively
in ResearchSystem, the operator kernel and FieldTrial. This module does not
demonstrate general entrepreneurial ability or automatically call every engine.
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
CREATE TABLE IF NOT EXISTS cashflow_checks(
  id INTEGER PRIMARY KEY, venture TEXT, cash_on_hand REAL,
  monthly_fixed_cost REAL, price REAL, inputs TEXT, months INTEGER,
  min_cash REAL, death_month INTEGER, survived INTEGER,
  created_at REAL);
"""

BUSINESS_MODELS = ["saas", "marketplace", "api", "service",
                   "licensing", "usage", "subscription",
                   "transaction_fee"]


class EntrepreneurEngine:
    def __init__(self, op, principal_id: str | None = None):
        self.op = op
        self.principal_id = principal_id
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

    def _vid_label(self, name: str) -> int | None:
        """A free-text venture label is tenant-bearing only when it
        resolves to exactly one existing venture — never auto-create
        one here (unlike ``venture_id()``), and ambiguous labels stay
        local rather than guessing an owner."""
        rows = self.op.db.execute(
            "SELECT id FROM ventures WHERE name=?", (name,)).fetchall()
        return rows[0]["id"] if len(rows) == 1 else None

    def _gate(self, name: str, action: str, needed: int = 1) -> None:
        vid = self._vid_label(name)
        if vid is not None:
            self.op.require_tenant_access(
                vid, self.principal_id, action, needed)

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
        self._gate(venture, "entrepreneur:pain")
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
            self.op.db.execute("UPDATE interview_sessions SET pain_id=? WHERE id=? AND status!='deleted'",(cur.lastrowid,session_id))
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
        vid = self._vid_label(venture)
        if vid is not None:
            self.op.require_tenant_read(vid, self.principal_id,
                                        "venture")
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
        self._gate(venture, "entrepreneur:score")
        for name, value in dict(market_size=market_size, pain_intensity=pain_intensity,
                                wtp=wtp, competition=competition, feasibility=feasibility,
                                capital_req=capital_req, time_to_revenue=time_to_revenue,
                                optionality=optionality, evidence_quality=evidence_quality).items():
            self._number(value, name, maximum=1)
        if not isinstance(unknowns, list) or any(not isinstance(u, str) or not u.strip() for u in unknowns):
            raise ValueError('unknowns must be a list of nonempty text items')
        self._check_session(venture,session_id)
        score = (market_size * .15 + pain_intensity * .2 +
                 wtp * .15 + (1 - competition) * .1 +
                 feasibility * .15 + optionality * .1 +
                 (1 - capital_req) * .1 + (1 - time_to_revenue) * .05)
        conf = min(0.95, evidence_quality * max(0, 1 - len(set(unknowns)) * 0.1))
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
            self.op.db.execute("UPDATE interview_sessions SET opportunity_id=? WHERE id=? AND status!='deleted'",(cur.lastrowid,session_id))
        self.op.db.commit()
        # score * confidence: a high-score guess < lower-score fact
        return {"id": cur.lastrowid, "score": round(score, 3),
                "confidence": round(conf, 3),
                "effective": round(score * conf, 3),
                "unknowns": unknowns, "confidence_basis": "heuristic_not_calibrated"}

    # ---------------- cheapest killer experiment ----------------
    def choose_experiment(self, candidates: list[dict]) -> dict:
        """Rank by (info_gain * can_kill) / cost. The experiment
        that most cheaply can FALSIFY wins — confirmation-seeking
        experiments are a waste."""
        if not isinstance(candidates, list):
            raise ValueError('candidates must be a list')
        # Validate the entire batch before ranking; caller data is never mutated.
        for c in candidates:
            if not isinstance(c, dict) or not isinstance(c.get('design'), str) or not c['design'].strip():
                raise ValueError('each experiment requires a design')
            self._number(c.get('cost'), 'cost')
            self._number(c.get('info_gain', 0), 'info_gain', maximum=1)
            self._number(c.get('can_kill', .5), 'can_kill', maximum=1)
        if not candidates:
            return {'chosen': None, 'value': None, 'ranked': [],
                    'reason': 'No eligible experiment; investigate or clarify first'}
        candidates = [dict(c) for c in candidates]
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

    @staticmethod
    def _number(value, name, maximum=None):
        if (isinstance(value, bool) or not isinstance(value, (int, float))
                or not math.isfinite(value) or value < 0 or (maximum is not None and value > maximum)):
            raise ValueError(f'{name} must be a finite number in [0, {maximum if maximum is not None else "infinity"}]')

    # ---------------- unit economics ----------------
    def unit_economics(self, venture: str, cac: float, ltv: float,
                       margin: float, payback_months: float,
                       churn: float) -> dict:
        """Hard gate: healthy base case AND surviving stress.
        Rejects invalid financials AND unknown ventures — schema
        unification, not vibes."""
        self._gate(venture, "entrepreneur:economics")
        for name, v in {"cac": cac, "ltv": ltv, "margin": margin,
                        "payback_months": payback_months,
                        "churn": churn}.items():
            if isinstance(v, bool) or not isinstance(v, (int, float)) or \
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
        combined_ratio = ltv * .75 / max(cac * 1.4, .01)
        stresses['combined'] = dict(survives=ltv * .75 > 2.5 * cac * 1.4 and churn * 1.5 < .12,
                                   ltv_cac=round(combined_ratio,2))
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

    # ---------------- cash-flow survival ----------------
    def cashflow_survival(self, venture: str, cash_on_hand: float,
                          monthly_fixed_cost: float, price: float,
                          new_customers_per_month: float, churn: float,
                          cac: float, collection_lag_months: int = 0,
                          refund_rate: float = 0.0,
                          support_cost_per_customer: float = 0.0,
                          implementation_cost_per_customer: float = 0.0,
                          sales_cycle_months: int = 0,
                          months: int = 24,
                          new_customers_curve: list | None = None) -> dict:
        """Lifetime economics can be healthy while the firm runs out
        of cash waiting to be paid. Monthly simulation: CAC and
        implementation cost hit at sale, collections land
        `collection_lag_months` later, support and fixed costs run
        continuously, churn shrinks the paying base. A 'dies' verdict
        overrides an 'ltv>cac' headline — the question is cash before
        collection, not the ratio."""
        self._gate(venture, "entrepreneur:cashflow")
        vals = dict(cash_on_hand=cash_on_hand,
                    monthly_fixed_cost=monthly_fixed_cost, price=price,
                    new_customers_per_month=new_customers_per_month,
                    churn=churn, cac=cac, refund_rate=refund_rate,
                    support_cost_per_customer=support_cost_per_customer,
                    implementation_cost_per_customer=
                    implementation_cost_per_customer)
        for name, v in vals.items():
            self._number(v, name)
        if churn > 1 or refund_rate > 1:
            raise ValueError('churn and refund_rate must be fractions')
        if not 0 <= months <= 360:
            raise ValueError('months must be 0..360')
        if new_customers_curve is not None:
            if not isinstance(new_customers_curve, list) or any(
                    isinstance(v, bool) or not isinstance(v, (int, float))
                    or not math.isfinite(v) or v < 0
                    for v in new_customers_curve):
                raise ValueError('new_customers_curve must be a list of finite nonnegatives')
        cash, active = cash_on_hand, 0.0
        hist = []          # active customer count per month
        min_cash, death_month = cash, None
        for m in range(months):
            if new_customers_curve is not None:
                src = m - sales_cycle_months
                sales = (new_customers_curve[src]
                         if 0 <= src < len(new_customers_curve) else 0.0)
            else:
                sales = (new_customers_per_month
                         if m >= sales_cycle_months else 0.0)
            spend = (monthly_fixed_cost + cac * sales
                     + implementation_cost_per_customer * sales
                     + support_cost_per_customer * active)
            active += sales - churn * active
            hist.append(active)
            lag_src = m - collection_lag_months
            revenue = (hist[lag_src] * price * (1 - refund_rate)
                       if lag_src >= 0 else 0.0)
            cash += revenue - spend
            if cash < min_cash:
                min_cash = cash
            if cash < 0 and death_month is None:
                death_month = m
        survived = death_month is None
        self.op.db.execute(
            "INSERT INTO cashflow_checks(venture,cash_on_hand,"
            "monthly_fixed_cost,price,inputs,months,min_cash,"
            "death_month,survived,created_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?)",
            (venture, cash_on_hand, monthly_fixed_cost, price,
             json.dumps(vals), months, min_cash, death_month,
             int(survived), self._now()))
        self.op.db.commit()
        return {"venture": venture, "survived": survived,
                "death_month": death_month, "min_cash": round(min_cash, 2),
                "ending_cash": round(cash, 2),
                "verdict": "survives" if survived
                else f"dies_month_{death_month}",
                "note": "cash timing simulation — LTV/CAC health is "
                        "not survival; collections lag kills"}

    def burn_check(self, venture: str, capital: float,
                   warn_fraction: float = 0.8) -> dict:
        """Sunk-cost watcher: cumulative spend vs declared capital.
        Past spend is not a reason to continue OR to kill — but
        crossing the threshold forces an explicit kill/pivot REVIEW
        instead of silently riding to zero. Returns a verdict the
        caller must act on, not a suggestion."""
        vid = self._vid_label(venture)
        if vid is not None:
            self.op.require_tenant_read(vid, self.principal_id,
                                        "venture")
        if capital <= 0:
            raise ValueError("capital must be positive")
        try:
            row = self.op.db.execute(
                "SELECT COALESCE(SUM(amount),0) s, COUNT(amount) n,"
                " COUNT(*) total FROM spend_ledger WHERE scope=?",
                (venture,)).fetchone()
            # SUM skips NULL amounts — a NULL row under-counts spend,
            # which must not read as low burn.
            unreadable = row["n"] != row["total"]
            spent = row["s"]
        except Exception as e:
            if "no such table" in str(e).lower():
                unreadable, spent = False, 0.0  # nothing burned yet
            else:
                unreadable, spent = True, None
        if unreadable:
            return {"venture": venture, "spent": spent,
                    "capital": capital, "burn_fraction": None,
                    "verdict": "review_required",
                    "reason": "spend ledger unreadable"}
        frac = spent / capital
        if frac >= 1.0:
            verdict = "kill_review_required"
        elif frac >= warn_fraction:
            verdict = "review_required"
        else:
            verdict = "ok"
        return {"venture": venture, "spent": spent,
                "capital": capital, "burn_fraction": round(frac, 4),
                "verdict": verdict}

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
        killed = self.op.db.execute(
            "UPDATE venture_graph SET status='killed',kill_reason=?"
            " WHERE id=? AND status!='killed'", (reason, vid))
        self.op.db.commit()
        if killed.rowcount != 1:
            raise PermissionError(f"venture {vid} is already killed")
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
        (capital_req + risk). Planning arithmetic only: no permission
        or actual capital is granted by this method."""
        if isinstance(capital,bool) or not isinstance(capital, (int, float)) or not math.isfinite(capital) or capital < 0:
            raise ValueError('capital must be finite and nonnegative')
        for v in ventures:
            for name in ('expected_value', 'confidence', 'optionality', 'capital_req', 'risk'):
                value = v.get(name, 0)
                if isinstance(value,bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
                    raise ValueError(f'{name} must be finite and nonnegative')
                if name in ('confidence','optionality') and value > 1:
                    raise ValueError(f'{name} must not exceed one')
            if 'eligible' in v and type(v['eligible']) is not bool:
                raise ValueError('eligibility must be a boolean')
        # Missing eligibility never becomes approval. Legacy callers must opt in
        # to an explicit reviewed planning candidate, separately from spending.
        ventures = [v for v in ventures if v.get('eligible') is True and v.get('expected_value',0) > 0
                    and v.get('confidence',0) > 0]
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
    def assess_business(self, venture: str, *, session_id=None, economics=None) -> dict:
        from .business_gates import assess_business
        vid = self._vid_label(venture)
        if vid is not None:
            self.op.require_tenant_read(vid, self.principal_id,
                                        "venture")
        return assess_business(self, venture, session_id=session_id, economics=economics)

    def tick(self, venture: str, *, session_id=None, economics=None) -> dict:
        """Same gates as ResearchSystem; a tick never grants build authority."""
        vid = self._vid_label(venture)
        if vid is not None:
            self.op.require_tenant_read(vid, self.principal_id,
                                        "venture")
        return self.assess_business(venture, session_id=session_id, economics=economics)

    def commercial_cycle(self, venture: str):
        """Reviewed business operations; never infer a new venture or authority."""
        from .commercial import CommercialCycle
        rows = self.op.db.execute('SELECT id FROM ventures WHERE name=?', (venture,)).fetchall()
        if len(rows) != 1:
            raise PermissionError('one existing, unambiguous venture required')
        vid = rows[0]['id']
        self.op.require_tenant_read(vid, self.principal_id, "venture")
        return CommercialCycle(self.op, vid,
                               principal_id=self.principal_id)
