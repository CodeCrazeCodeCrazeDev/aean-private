"""awi-mech-v23: cross-ontology detector transfer.

H-E3 claims mechanism detection is ontology-general, but the
evidence is two detector families each proven on ONE ontology:
economy's scan_settle_lag (residual identity) vs warehouse's window
matching. This runs the window-matcher on economy records via
economy_flow_pairs: O=rev_seq (billed revenue = the order), A=
derived inflow (cash_next-cash_t+burn+spend — holey: skip/gated
transitions give no inflow).

Cells: economy settle lag D in {2,3,5} + a no-lag control; the
economy detector runs as the reference. Seeds 10-12 (v2's train
seeds — same untouched-evidence convention).
"""
import argparse
import json
import random
import time

from awi.collect import collect_records
from awi.constructor import scan_settle_lag
from awi.pipeline import economy_flow_pairs, scan_delivery_window
from env.economy import EconomyConfig

PROTOCOL = "awi-mech-v23"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--horizon", type=int, default=20)
    ap.add_argument("--train-seeds", type=int, nargs="+",
                    default=[10, 11, 12])
    ap.add_argument("--episodes", type=int, default=16)
    ap.add_argument("--out", default="data/awi_mech_v23.json")
    args = ap.parse_args()
    if args.smoke:
        args.train_seeds = [10]
        args.episodes = 6

    t0 = time.time()
    cells = {"d2": 2, "d3": 3, "d5": 5, "nolag": 1}
    # founder = scripted policy (RAISE/KILL/gated months -> arrival
    # holes); wait = clean channel (no skip actions -> complete A)
    policies = {"founder": None, "wait": (lambda env: (10, [0.0]*4))}
    report = {"protocol": PROTOCOL, "args": vars(args), "seeds": {}}
    for tseed in args.train_seeds:
        rows = {}
        for lab, D in cells.items():
            cfg = EconomyConfig(horizon_months=args.horizon,
                                settle_delay_months=D)
            cell = {"true_D": D}
            for pname, pol in policies.items():
                recs = collect_records(
                    args.episodes, seed=tseed * 1000 + 6000,
                    horizon=args.horizon, cfg=cfg, policy_fn=pol,
                    explore_frac=0.0 if pol else 0.5)
                ref = scan_settle_lag(recs)
                eps = economy_flow_pairs(recs)
                holes = sum(1 for ep in eps
                            for a in ep["A"] if a == 0.0)
                prop, j_hat, grid = scan_delivery_window(eps,
                                                       max_jitter=3)
                cell[pname] = {
                    "ref": {"lag": ref.lag, "decided": ref.decided},
                    "win": {"d": prop.lag, "j": j_hat,
                            "decided": prop.decided,
                            "err": prop.err},
                    "holes": holes,
                    "n_t": sum(len(ep["A"]) for ep in eps)}
                print(f"[t{tseed} {lab} {pname}] holes={holes} "
                      f"ref={ref.lag}/{ref.decided} "
                      f"win=({prop.lag},{j_hat})/{prop.decided} "
                      f"err={prop.err:.3f}")
            rows[lab] = cell
        report["seeds"][tseed] = rows
    report["wall_seconds"] = time.time() - t0
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(f"saved {args.out} ({time.time()-t0:.0f}s)")


if __name__ == "__main__":
    main()
