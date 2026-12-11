"""awi-mech-v24: MASKED window-matching — does a validity mask on the
derived arrival channel repair cross-ontology transfer under the
HOLEY founder policy? (v23 showed unmasked matching fails closed +
one phantom-jitter flag.)

Protocol (predeclared in RESEARCH_DECISION_LOG):
- Economy cells d2/d3/d5/nolag x seeds 10-12, BOTH policies.
- masked scan vs unmasked scan vs scan_settle_lag reference.
Verdicts:
  MASK_REPAIRS  — masked scan promotes at true lag under founder,
                  no false promote on nolag.
  MASK_INSUFFICIENT — defers/wrong under founder (mask fraction too
                  large) -> economy keeps its own detector.
"""
import argparse, json, time
from awi.collect import collect_records
from awi.constructor import scan_settle_lag
from awi.pipeline import (economy_flow_pairs, scan_delivery_window,
                          scan_delivery_window_masked)
from env.economy import EconomyConfig

PROTOCOL = "awi-mech-v24"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episodes", type=int, default=6)
    ap.add_argument("--horizon", type=int, default=20)
    ap.add_argument("--train-seeds", type=int, nargs="+",
                    default=[10, 11, 12])
    ap.add_argument("--smoke", action="store_true")
    args = ap.parse_args()
    if args.smoke:
        args.train_seeds, args.episodes = [10], 4

    t0 = time.time()
    cells = {"d2": 2, "d3": 3, "d5": 5, "nolag": 1}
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
                masked = scan_delivery_window_masked(eps,
                                                     max_jitter=3)
                unmask = scan_delivery_window(eps, max_jitter=3)
                mp, mj, msc, _ = masked
                up, uj, _ = unmask
                cell[pname] = {
                    "ref": {"lag": ref.lag, "decided": ref.decided},
                    "masked": {"d": mp.lag, "j": mj,
                               "decided": mp.decided,
                               "err": mp.err,
                               "scored": msc},
                    "unmasked": {"d": up.lag, "j": uj,
                                 "decided": up.decided,
                                 "err": up.err}}
                print(f"[t{tseed} {lab} {pname}] ref={ref.lag}/"
                      f"{ref.decided} "
                      f"mask=({mp.lag},{mj})/{mp.decided}"
                      f" e={mp.err:.3f} n={msc:.0f} | "
                      f"unmask=({up.lag},{uj})/{up.decided}")
            rows[lab] = cell
        report["seeds"][tseed] = rows

    # verdict: masked scan promotes at true lag under founder on
    # >=2/3 lagged cells and never false-promotes nolag
    ok, false_p = 0, 0
    for tseed in args.train_seeds:
        for lab in ("d2", "d3", "d5"):
            m = report["seeds"][tseed][lab]["founder"]["masked"]
            if (m["decided"] == "promote"
                    and m["d"] == report["seeds"][tseed][lab]
                    ["true_D"]):
                ok += 1
        m = report["seeds"][tseed]["nolag"]["founder"]["masked"]
        if m["decided"] == "promote" and m["d"] != 1:
            false_p += 1
    verdict = ("MASK_REPAIRS" if ok >= 6 and false_p == 0
               else "MASK_INSUFFICIENT")
    report["verdict"] = verdict
    report["masked_exact_promotes"] = ok
    report["false_promotes"] = false_p
    out = f"data/{PROTOCOL}.json"
    json.dump(report, open(out, "w"), indent=1)
    print(f"verdict={verdict} exact={ok}/9 false={false_p} "
          f"({time.time()-t0:.0f}s) -> {out}")


if __name__ == "__main__":
    main()
