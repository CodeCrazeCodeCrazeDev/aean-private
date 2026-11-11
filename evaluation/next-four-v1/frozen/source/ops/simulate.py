"""SCE-X — Simulation & Counterfactual Engine.

Not a backtester. The spec's distinction, enforced:

  P(Y | S)         — prediction: what happens under my policy
  P(Y | do(A), S)  — counterfactual: what would happen under a
                     DIFFERENT action, same underlying conditions

Counterfactual consistency is structural: paired (seed, axes)
guarantee the only thing that differs between runs is the
intervention — never 'a different convenient universe'.

What exists: env/economy.py already has snapshot/restore + paired
axes; baselines.py has policy zoo. This module is the decision-
grade layer on top:

  - INTERVENTION: compare(policies) runs do(policy_i) on identical
    worlds -> outcome DISTRIBUTIONS, not point estimates
  - SCENARIO CLASSES: base/stress/adversarial kept separate and
    labeled — stress numbers never launder into base expectations
  - ROBUSTNESS: robust_rank() picks the policy with the best
    WORST-CASE across scenario classes, not the best baseline —
    'fragile +1.4% vs robust +1.1%' is a real comparison
  - MODEL DISAGREEMENT: two transition models diverging raises
    uncertainty and can veto 'act now' -> WAIT/GATHER
  - ADAPTIVE BUDGET: disagreement allocates more simulations where
    it matters, not uniform Monte Carlo
  - INFO FIREWALL: check_leakage() refuses records with
    known_at > t — no future information in a counterfactual
  - PROVENANCE: every run stores seed/axes/scenario/policy/steps —
    simulations are auditable rows, not anecdotes
  - COUNTERFACTUAL DB + VALIDATION: predicted vs realized marked
    CONFIRMED/REFUTED — the simulator gets graded on its own claims
  - CALIBRATION: predicted P(survive) vs realized, binned — a
    miscalibrated simulator is caught
"""
import json
import math
import time

from env.economy import EconomyEnv, EconomyConfig
from env.generation import sample_axes
from env.trace import action_grid
import random

SCHEMA = """
CREATE TABLE IF NOT EXISTS simulations(
  id INTEGER PRIMARY KEY, scenario TEXT, policy TEXT,
  axes_json TEXT, seed INTEGER, steps INTEGER,
  p_survive REAL, mean_cash REAL, tail_p REAL,
  provenance TEXT, created_at REAL);
CREATE TABLE IF NOT EXISTS counterfactuals(
  id INTEGER PRIMARY KEY, sim_id INTEGER, intervention TEXT,
  predicted_p REAL, realized INTEGER, verdict TEXT,
  created_at REAL, validated_at REAL);
"""

# scenario classes: (label, config overrides, post-reset shocks)
SCENARIOS = {
    "base":        ({}, {}),
    "stress_cash": ({}, {"cash": 0.5}),           # halve cash
    "stress_regime": ({"horizon_months": 30}, {}),  # shorter runway
    "adv_tom":     ({"tom_competitors": 2}, {}),   # adaptive rivals
    "adv_citizens": ({"citizen_population": 24}, {}),  # agent demand
}
LABELS = {"base": "synthetic", "stress_cash": "synthetic",
          "stress_regime": "synthetic", "adv_tom": "adversarial",
          "adv_citizens": "adversarial"}


class SimulationEngine:
    """Counterfactual engine over EconomyEnv. A 'policy' is any
    callable env -> (action_idx, params)."""

    def __init__(self, op):
        self.op = op
        self._last = 0.0
        op.db.executescript(SCHEMA)
        op.db.commit()

    def _now(self) -> float:
        t = max(time.time(), self._last + 0.001)
        self._last = t
        return t

    # ---------------- core: do(A) on paired worlds ----------------
    def _run(self, axes, policy, seed: int, cfg_over: dict,
             shocks: dict, horizon: int) -> dict:
        """One rollout. Paired (seed, axes) => same world; only the
        intervention differs. Shocks applied post-reset — labeled
        scenario, never hidden."""
        cfg = EconomyConfig(seed=seed, **cfg_over)
        env = EconomyEnv(cfg)
        env.reset(axes)
        s = env.state
        for k, mult in shocks.items():
            setattr(s, k, getattr(s, k) * mult)
        alive = True
        for _ in range(horizon):
            a, p = policy(env)
            obs, r, done, info = env.step(a, p)
            if done:
                alive = env.state.cash > 0 and \
                    info.get("death", "survived") == "survived"
                break
        return {"survived": alive, "cash": env.state.cash,
                "month": env.state.month}

    def compare(self, policies: dict, axes=None, seed: int = 0,
                scenario: str = "base", horizon: int = 12,
                runs: int = 4) -> dict:
        """do(policy_i) on IDENTICAL worlds -> distribution per
        intervention. Same (axes, seed) per policy; the only thing
        that changes is the action sequence."""
        if axes is None:
            rng = random.Random(seed)
            axes = sample_axes(rng)
        cfg_over, shocks = SCENARIOS[scenario]
        out = {}
        for name, pol in policies.items():
            res = [self._run(axes, pol, seed + i, cfg_over, shocks,
                             horizon) for i in range(runs)]
            surv = [r["survived"] for r in res]
            cash = [r["cash"] for r in res]
            p_surv = sum(surv) / len(surv)
            mean_cash = sum(cash) / len(cash)
            tail = sum(1 for c in cash if c < 0.5) / len(cash)
            out[name] = {"p_survive": round(p_surv, 3),
                         "mean_cash": round(mean_cash, 3),
                         "tail_p": round(tail, 3),
                         "scenario": scenario,
                         "label": LABELS[scenario]}
            self._record(scenario, name, axes, seed, horizon,
                         out[name])
        self.op.db.commit()
        return out

    # ---------------- robustness ----------------
    def robust_rank(self, policies: dict, scenarios: list[str],
                    seed: int = 0, horizon: int = 12) -> list[dict]:
        """Rank by worst-case across scenario classes — fragile
        high-EV beats nothing when stress kills it."""
        rows = []
        for name, pol in policies.items():
            worst, detail = 1.0, {}
            for sc in scenarios:
                rng = random.Random(seed)
                ax = sample_axes(rng)
                r = self.compare({name: pol}, axes=ax, seed=seed,
                                 scenario=sc, horizon=horizon,
                                 runs=3)
                detail[sc] = r[name]
                worst = min(worst, r[name]["p_survive"])
            rows.append({"policy": name, "worst_case": worst,
                         "by_scenario": detail})
        rows.sort(key=lambda x: -x["worst_case"])
        return rows

    # ---------------- model disagreement ----------------
    def disagreement(self, fn_a, fn_b, obs_list) -> float:
        """Two transition models on the same observations. Mean
        |a-b| — divergence IS the uncertainty signal."""
        diffs = [abs(fn_a(o) - fn_b(o)) for o in obs_list]
        return sum(diffs) / len(diffs) if diffs else 0.0

    def adaptive_budget(self, disagreement: float) -> dict:
        """Compute follows decision uncertainty: agreement -> cheap,
        disagreement -> expensive or 'gather more evidence'."""
        if disagreement > 0.5:
            return {"sims": 64, "recommendation": "gather_info",
                    "reason": "models disagree — extra sims may "
                              "not resolve a model error"}
        if disagreement > 0.2:
            return {"sims": 32, "recommendation": "simulate_more"}
        return {"sims": 8, "recommendation": "act"}

    # ---------------- information firewall ----------------
    def check_leakage(self, records: list[dict],
                      decision_t: float) -> dict:
        """No record with known_at > t may enter a simulation. The
        #1 source of fake performance."""
        import math
        leaks = [r for r in records
                 if isinstance(r.get('known_at'), bool)
                 or not isinstance(r.get('known_at'), (int, float))
                 or not math.isfinite(r['known_at']) or r['known_at'] > decision_t]
        return {"ok": not leaks, "leaks": len(leaks),
                "t": decision_t,
                "note": "future data in a counterfactual is "
                        "cheating, not foresight"}

    # ---------------- provenance ----------------
    def _record(self, scenario: str, policy: str, axes, seed: int,
                steps: int, result: dict) -> None:
        prov = json.dumps({"axes": str(axes), "engine": "SCE-X",
                           "scenario": scenario,
                           "label": LABELS[scenario]})
        cur = self.op.db.execute(
            "INSERT INTO simulations(scenario,policy,axes_json,"
            "seed,steps,p_survive,mean_cash,tail_p,provenance,"
            "created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (scenario, policy, str(axes), seed, steps,
             result["p_survive"], result["mean_cash"],
             result["tail_p"], prov, self._now()))
        self._last_sim = cur.lastrowid

    # ---------------- counterfactual DB ----------------
    def log_counterfactual(self, intervention: str,
                           predicted_p: float) -> int:
        """Predicted outcome under do(intervention), for later
        grading against reality."""
        if isinstance(predicted_p,bool) or not isinstance(predicted_p,(int,float)) or not math.isfinite(predicted_p) or not 0 <= predicted_p <= 1:
            raise ValueError('forecast probability must be finite and within zero and one')
        cur = self.op.db.execute(
            "INSERT INTO counterfactuals(sim_id,intervention,"
            "predicted_p,created_at) VALUES(?,?,?,?)",
            (self._last_sim, intervention, predicted_p,
             self._now()))
        self.op.db.commit()
        return cur.lastrowid

    def validate_counterfactual(self, cf_id: int,
                                realized: bool) -> dict:
        """The simulator gets graded. CONFIRMED if predicted>0.5
        matches the realized direction."""
        cf = self.op.db.execute(
            "SELECT * FROM counterfactuals WHERE id=?",
            (cf_id,)).fetchone()
        if type(realized) is not bool:
            raise ValueError('observed label must be an explicit boolean')
        if cf is None or cf['realized'] is not None:
            raise PermissionError('unknown or already labelled counterfactual')
        verdict = ("CONFIRMED" if
                   (cf["predicted_p"] > 0.5) == bool(realized)
                   else "REFUTED")
        self.op.db.execute(
            "UPDATE counterfactuals SET realized=?,verdict=?,"
            "validated_at=? WHERE id=?",
            (int(realized), verdict, self._now(), cf_id))
        self.op.db.commit()
        return {"cf": cf_id, "verdict": verdict}

    # ---------------- calibration ----------------
    def calibration(self) -> dict:
        """Across validated counterfactuals: does predicted_p match
        realized rate? A simulator that says 90% and is wrong half
        the time is caught here."""
        rows = self.op.db.execute(
            "SELECT predicted_p, realized FROM counterfactuals "
            "WHERE realized IS NOT NULL").fetchall()
        if not rows:
            return {"n": 0}
        said = sum(r["predicted_p"] for r in rows) / len(rows)
        got = sum(r["realized"] for r in rows) / len(rows)
        bins = []
        for i in range(5):
            cell = [r for r in rows if i / 5 <= r['predicted_p'] < (i + 1) / 5
                    or (i == 4 and r['predicted_p'] == 1)]
            if cell:
                bins.append(dict(n=len(cell), gap=abs(sum(r['predicted_p'] - r['realized'] for r in cell) / len(cell))))
        ece = sum(b['n'] * b['gap'] for b in bins) / len(rows)
        return {"n": len(rows), "said": round(said, 3),
                "realized": round(got, 3),
                "gap": round(said - got, 3),
                'ece': ece, 'bins': bins,
                'brier': sum((r['predicted_p']-r['realized'])**2 for r in rows)/len(rows),
                'basis': 'recorded counterfactual labels; not independent real-world validation',
                "verdict": "miscalibrated" if ece > 0.2 else "calibrated"}

    # ---------------- EVI ----------------
    def decide_posture(self, disagreement: float,
                       info_cost: float = 0.05,
                       info_gain: float = 0.3) -> dict:
        """Sometimes the right answer isn't A or B — it's 'get more
        information first'."""
        if disagreement > 0.4 and info_gain > info_cost:
            return {"posture": "WAIT",
                    "reason": "model disagreement high — EVI "
                              f"{info_gain:.2f} > cost "
                              f"{info_cost:.2f}"}
        return {"posture": "ACT",
                "reason": "models agree enough to decide"}
