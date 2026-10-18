"""Assemble the 19-field bakeoff across all four seeds.

seed0: data/bakeoff_results19.json.partial (all 4 tables)
seed1: data/bakeoff_results19_s1.json.partial (3 tables) +
       data/bakeoff_results19_s1b.json.partial (shifted_both,
       flat_search+puct) + log values for the cheap policies
seeds2,3: data/bakeoff_results19_s23.json (.seeds[0], .seeds[1])
Writes data/bakeoff_results19.json with the 4-seed aggregate.
"""
import json
import statistics

s0 = json.load(open("data/bakeoff_results19.json.partial"))
s1 = json.load(open("data/bakeoff_results19_s1.json.partial"))
s1b = json.load(open("data/bakeoff_results19_s1b.json.partial"))
s23 = json.load(open("data/bakeoff_results19_s23.json"))

TABLES = ["in_distribution", "shifted_tom", "shifted_citizens",
          "shifted_both"]

# seed-1 shifted_both policies recovered from the run log (the process
# died mid-flat_search; these five had already printed)
S1_BOTH_LOG = {
    "random": {"survival_rate": 0.25, "mean_return": -0.19},
    "rules": {"survival_rate": 0.50, "mean_return": 0.26},
    "policy_argmax": {"survival_rate": 0.00, "mean_return": -1.00},
    "wm_greedy": {"survival_rate": 0.50, "mean_return": 0.10},
    "env_oracle": {"survival_rate": 0.75, "mean_return": 4.55},
}

seeds = [s0["seeds"][0], s1["seeds"][0],
         s23["seeds"][0], s23["seeds"][1]]
seeds[1]["shifted_both"] = dict(S1_BOTH_LOG)
for p, r in s1b["seeds"][0]["shifted_both"].items():
    seeds[1]["shifted_both"][p] = r

agg = {}
for t in TABLES:
    names = sorted({p for s in seeds for p in s.get(t, {})})
    rows = {}
    for p in names:
        recs = [s[t][p] for s in seeds if p in s.get(t, {})]
        if len(recs) < len(seeds):
            print(f"  WARN {t}/{p}: only {len(recs)} seeds")
        sv = [r["survival_rate"] for r in recs]
        rt = [r["mean_return"] for r in recs]
        dm = [r.get("mean_decision_ms", 0.0) for r in recs]
        deaths = {}
        for r in recs:
            for k, v in r.get("deaths", {}).items():
                deaths[k] = deaths.get(k, 0) + v
        n = len(sv)
        rows[p] = {
            "survival": statistics.mean(sv),
            "survival_se": (statistics.stdev(sv) / n ** 0.5
                            if n > 1 else 0.0),
            "return": statistics.mean(rt),
            "return_se": (statistics.stdev(rt) / n ** 0.5
                          if n > 1 else 0.0),
            "decision_ms": statistics.mean(dm),
            "deaths": deaths,
            "per_seed_survival": sv,
        }
    agg[t] = rows

out = {"run_config": {"seeds": 4, "episodes": 4, "horizon": 20,
                      "sims": 6, "depth": 2, "ablation": True,
                      "mixed": True, "obs_fields": 19},
       "seeds": seeds, "aggregate": agg}
with open("data/bakeoff_results19.json", "w", encoding="utf-8") as f:
    json.dump(out, f, indent=2, default=str)

ORDER = ["random", "rules", "policy_argmax", "wm_greedy",
         "flat_search", "puct", "env_oracle"]
for t in TABLES:
    print(f"\n=== {t} (n={len(seeds)} seeds) ===")
    for p in ORDER:
        a = agg[t].get(p)
        if not a:
            continue
        print(f"  {p:<14} surv {a['survival']:.2f} +- {a['survival_se']:.2f}"
              f"  ret {a['return']:+8.2f} +- {a['return_se']:.2f}"
              f"  ms {a['decision_ms']:.0f}  deaths {a['deaths']}")
