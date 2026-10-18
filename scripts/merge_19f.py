"""Assemble the 19-field bakeoff from partial files + the s1 log.

seed0: data/bakeoff_results19.json.partial (all 4 tables)
seed1: data/bakeoff_results19_s1.json.partial (3 tables) +
       data/bakeoff_results19_s1b.json.partial (shifted_both,
       flat_search+puct) + log values for the cheap policies
Writes data/bakeoff_results19.json as if the run had completed.
"""
import json
import statistics

s0 = json.load(open("data/bakeoff_results19.json.partial"))
s1 = json.load(open("data/bakeoff_results19_s1.json.partial"))
s1b = json.load(open("data/bakeoff_results19_s1b.json.partial"))

TABLES = ["in_distribution", "shifted_tom", "shifted_citizens",
          "shifted_both"]

# seed-1 shifted_both policies recovered from the run log (table died
# mid-flat_search; these five policies had already printed)
S1_BOTH_LOG = {
    "random": {"survival_rate": 0.25, "mean_return": -0.19},
    "rules": {"survival_rate": 0.50, "mean_return": 0.26},
    "policy_argmax": {"survival_rate": 0.00, "mean_return": -1.00},
    "wm_greedy": {"survival_rate": 0.50, "mean_return": 0.10},
    "env_oracle": {"survival_rate": 0.75, "mean_return": 4.55},
}

seed0 = s0["seeds"][0]
seed1 = s1["seeds"][0]
seed1["shifted_both"] = dict(S1_BOTH_LOG)
for p, r in s1b["seeds"][0]["shifted_both"].items():
    seed1["shifted_both"][p] = r

agg = {}
for t in TABLES:
    names = sorted(set(seed0[t]) | set(seed1[t]))
    rows = {}
    for p in names:
        a = seed0[t].get(p)
        b = seed1[t].get(p)
        if a is None or b is None:
            continue
        sv = [a["survival_rate"], b["survival_rate"]]
        rt = [a["mean_return"], b["mean_return"]]
        deaths = {}
        for r in (a, b):
            for k, v in r.get("deaths", {}).items():
                deaths[k] = deaths.get(k, 0) + v
        rows[p] = {
            "survival": statistics.mean(sv),
            "survival_se": statistics.stdev(sv) / 2 ** 0.5,
            "return": statistics.mean(rt),
            "return_se": statistics.stdev(rt) / 2 ** 0.5,
            "deaths": deaths,
            "per_seed_survival": sv,
        }
    agg[t] = rows

out = {"run_config": s0.get("run_config", {}), "seeds": [seed0, seed1],
       "aggregate": agg}
with open("data/bakeoff_results19.json", "w", encoding="utf-8") as f:
    json.dump(out, f, indent=2, default=str)

for t in TABLES:
    print(f"\n=== {t} ===")
    for p, a in agg[t].items():
        print(f"  {p:<14} surv {a['survival']:.2f} +- {a['survival_se']:.2f}"
              f"  ret {a['return']:+8.2f} +- {a['return_se']:.2f}"
              f"  deaths {a['deaths']}")
