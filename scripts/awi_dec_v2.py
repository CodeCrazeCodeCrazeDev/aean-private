"""awi-dec-v2: cross-ontology decision value — economy settle lag.

awi-dec-v1 showed mechanism detection has decision value in the
warehouse ontology. The AWI program's core claim is that the
scan+compose methodology transfers across ontologies (v23/v24
bounded the transfer for DETECTION). This protocol runs the same
paired decision-value question in the economy ontology:

  hidden mechanism: settle_delay_months — billed revenue enters the
  receivables pipeline and lands as cash D months later; the firm
  observes billed revenue + ledger cash, never the pipeline.

  decision channel: scripted_founder proposes spend fractions
  (BUILD/BUY/SPEND = cash*p[0], HIRE = team*p[0]*salary*6). The env's
  survival gate force-WAITs any proposal leaving post_cash below
  runway_floor*burn. A mechanism-blind arm sizes spends with an
  assumed settle lag of 0; the aware arm detects D from its own
  accumulated transitions (scan_settle_lag, the economy-native
  detector — v24: each ontology keeps its own detector) and caps
  spends so post_cash >= (D_hat + runway_floor) * burn.

  Under D=0 the two arms are identical (control cell -> delta ~0).
  Under D>0 the blind arm's unchanged proposals hit the gate more
  often (wasted months) while the aware arm's right-sized spends
  land and compound into quality/revenue.

Paired arms on identical env seeds + identical axes draws; the
policy-internal rng is also seeded identically so any divergence in
trajectories is attributable to the arm difference, not the world.

Predeclared falsifiers (registered before results):
  * SUPPORTED iff pooled mean paired reward delta > 0 AND delta > 0
    on >= 2/3 of non-control cells (d2/d4/d6).
  * control_d0: |mean delta| <= 0.02 — reserve sizing must be free
    when the nominal prior is right.
  * Secondary: gated-proposal rate (blind should exceed aware on
    D>0 cells), death rate, first-detection lag vs true D.

Usage (repo root):
  PYTHONPATH=. python scripts/awi_dec_v2.py --smoke
  PYTHONPATH=. python scripts/awi_dec_v2.py
"""
import argparse
import json
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from awi.constructor import scan_settle_lag
from env.economy import EconomyConfig, EconomyEnv
from env.generation import sample_axes
from env.trajectories import scripted_founder

PROTOCOL = "awi-dec-v2"
SPEND_ACTIONS = (1, 2, 6)
PROPOSE_SPEND = (1, 2, 3, 6)


class Arm:
    def __init__(self, aware: bool, cfg: EconomyConfig,
                 warm_eps: int, pol_seed: int):
        self.aware = aware
        self.cfg = cfg
        self.warm_eps = warm_eps
        self.rng = random.Random(pol_seed)
        self.ep = -1
        self.d_hat = 0
        self.records = []
        self.rev_seq = []
        self.first_lag = None
        self.n_gated = 0
        self.n_spend = 0

    def new_episode(self):
        self.ep += 1
        self.rev_seq = []
        if self.aware and self.ep >= self.warm_eps:
            self._detect()

    def _detect(self):
        prop = scan_settle_lag(self.records)
        if self.first_lag is None:
            self.first_lag = prop.lag if prop.decided != "reject" else 0
        if prop.decided != "reject":
            self.d_hat = prop.lag

    def _reserve(self, s) -> float:
        d = self.d_hat if self.aware else 0
        return (d + self.cfg.runway_floor_months) * max(s.burn, 1e-3)

    def decide(self, env: EconomyEnv):
        a, p = scripted_founder(env.state, self.rng)
        if a in SPEND_ACTIONS:
            s = env.state
            cap = max(0.0, s.cash - self._reserve(s))
            p = [min(p[0], cap / max(s.cash, 1e-9))] + p[1:]
        elif a == 3:
            s = env.state
            cap = max(0.0, s.cash - self._reserve(s))
            unit = max(s.team * self.cfg.salary_per_head * 6, 1e-9)
            p = [min(p[0], cap / unit)] + p[1:]
        return a, p

    def observe(self, rec: dict):
        self.rev_seq.append(rec["revenue"])
        self.records.append({
            "t": rec["t"], "rev_seq": list(self.rev_seq),
            "cash_t": rec["cash_t"], "cash_next": rec["cash_next"],
            "burn_next": rec["burn_next"], "spend": rec["spend"],
            "action": rec["action"], "gated": rec["gated"]})
        if rec["action"] in PROPOSE_SPEND:
            self.n_spend += 1
            self.n_gated += int(rec["gated"])


def run_arm(cfg: EconomyConfig, aware: bool, seed: int,
            episodes: int, warm_eps: int):
    env = EconomyEnv(EconomyConfig(**{**vars(cfg), "seed": seed}))
    arm = Arm(aware, cfg, warm_eps, pol_seed=seed * 31 + 7)
    axes_rng = random.Random(seed)
    totals, deaths, gated_rate = [], 0, 0.0
    for _ in range(episodes):
        env.reset(axes=sample_axes(axes_rng))
        arm.new_episode()
        total = 0.0
        for t in range(cfg.horizon_months):
            a, p = arm.decide(env)
            cash_t = env.state.cash
            _, r, done, info = env.step(a, p)
            arm.observe({
                "t": t, "revenue": env.state.revenue,
                "cash_t": cash_t, "cash_next": env.state.cash,
                "burn_next": env.state.burn,
                "spend": (cash_t * p[0] if a in SPEND_ACTIONS
                          and not info.get("gated") else 0.0),
                "action": a, "gated": bool(info.get("gated"))})
            total += r
            if done:
                break
        deaths += int(env.state.cash <= 0)
        totals.append(total)
    gated_rate = (arm.n_gated / arm.n_spend) if arm.n_spend else 0.0
    return totals, arm.first_lag, deaths, gated_rate


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--seeds", type=int, nargs="+",
                    default=[2101, 2202, 2303])
    ap.add_argument("--episodes", type=int, default=10)
    ap.add_argument("--warm-eps", type=int, default=3)
    ap.add_argument("--horizon", type=int, default=24)
    ap.add_argument("--out", default="data/awi_dec_v2.json")
    args = ap.parse_args()
    if args.smoke:
        args.seeds = [2101]
        args.episodes = 5

    cells = {f"d{D}": EconomyConfig(horizon_months=args.horizon,
                                    settle_delay_months=D)
             for D in (0, 2, 4, 6)}
    cells["control_d0"] = cells.pop("d0")

    t0 = time.time()
    report = {"protocol": PROTOCOL, "args": vars(args), "cells": {}}
    for lab, cfg in cells.items():
        cell = {"true_D": cfg.settle_delay_months, "seeds": {},
                "mean_delta": 0.0}
        per_cell = []
        for seed in args.seeds:
            b_rew, _, b_dead, b_gate = run_arm(
                cfg, False, seed, args.episodes, args.warm_eps)
            a_rew, lag, a_dead, a_gate = run_arm(
                cfg, True, seed, args.episodes, args.warm_eps)
            delta = [x - y for x, y in zip(a_rew, b_rew)]
            d = sum(delta) / len(delta)
            per_cell.append(d)
            cell["seeds"][seed] = {
                "mean_delta": d,
                "blind": sum(b_rew) / len(b_rew),
                "aware": sum(a_rew) / len(a_rew),
                "det_lag": lag, "deaths": [b_dead, a_dead],
                "gated_rate": [round(b_gate, 3), round(a_gate, 3)]}
            print(f"[{lab} s{seed}] delta={d:+.3f} "
                  f"(blind {cell['seeds'][seed]['blind']:.2f} "
                  f"aware {cell['seeds'][seed]['aware']:.2f}) "
                  f"D_hat={lag} gate {b_gate:.2f}->{a_gate:.2f} "
                  f"deaths {b_dead}->{a_dead}")
        cell["mean_delta"] = sum(per_cell) / len(per_cell)
        report["cells"][lab] = cell

    non_ctrl = [c["mean_delta"] for lab, c in report["cells"].items()
                if lab != "control_d0"]
    pooled = sum(non_ctrl) / len(non_ctrl)
    n_pos = sum(1 for d in non_ctrl if d > 0)
    report["score"] = {
        "pooled_mean_delta_noncontrol": pooled,
        "noncontrol_cells_positive": f"{n_pos}/3",
        "control_d0_delta": report["cells"]["control_d0"]
                            ["mean_delta"],
        "verdict": ("SUPPORTED"
                    if pooled > 0 and n_pos >= 2
                    else "DECISION_VALUE_NOT_SUPPORTED")}
    report["wall_seconds"] = time.time() - t0
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(f"saved {args.out} ({time.time()-t0:.0f}s) "
          f"pooled={pooled:+.3f} pos={n_pos}/3 "
          f"ctrl={report['cells']['control_d0']['mean_delta']:+.3f} "
          f"verdict={report['score']['verdict']}")


if __name__ == "__main__":
    main()
