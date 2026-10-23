"""Merge E1 (puct vs deterministic-transition variants) across the four
seeds from however many fragment files exist. Non-destructive: fabricates
nothing, reports coverage gaps, refuses to average incomplete tables.

Fragments:
  data/e1_results.json.partial      seeds 0,1 (s1: first 3 tables)
  data/e1_results_s1b.json          seed 1 shifted_both
  data/e1_results_s23.json.partial  seed 2 in_distribution
  data/e1_results_s2_rest.json*     seed 2 remaining tables
  data/e1_results_s3.json*          seed 3

    PYTHONPATH=. python scripts/merge_e1.py [--out data/e1_merged.json]
"""
import argparse, glob, json, os, statistics, sys

TABLES = ["in_distribution", "shifted_tom", "shifted_citizens",
          "shifted_both"]
# fragment file -> {seed_id: entry_index_in_that_file}
# (each run's seeds list starts at its --seed-start value)
FRAGMENTS = [
    ("data/e1_results.json.partial", {0: 0, 1: 1}),
    ("data/e1_results_s1b.json", {1: 0}),
    ("data/e1_results_s23.json.partial", {2: 0, 3: 1}),
    ("data/e1_results_s2_rest.json", {2: 0}),
    ("data/e1_results_s2_rest.json.partial", {2: 0}),
    ("data/e1_results_s2both.json", {2: 0}),
    ("data/e1_results_s2both.json.partial", {2: 0}),
    ("data/e1_results_s23b.json", {2: 0, 3: 1}),
    ("data/e1_results_s23b.json.partial", {2: 0, 3: 1}),
    ("data/e1_results_s3.json", {3: 0}),
    ("data/e1_results_s3.json.partial", {3: 0}),
]


def load_fragments():
    seeds = {0: {}, 1: {}, 2: {}, 3: {}}
    source = {}
    for path, mapping in FRAGMENTS:
        if not os.path.exists(path):
            continue
        try:
            d = json.load(open(path))
        except json.JSONDecodeError:
            print(f"  WARN unreadable (truncated?): {path}")
            continue
        entry_to_seed = {v: k for k, v in mapping.items()}
        for entry_i, s in enumerate(d.get("seeds", [])):
            if entry_i not in entry_to_seed:
                continue
            sid = entry_to_seed[entry_i]
            for t in TABLES:
                if t in s and isinstance(s[t], dict) and s[t]:
                    # later fragments overwrite only if they add policies
                    existing = seeds[sid].get(t, {})
                    merged = {**existing, **s[t]}
                    if len(merged) > len(existing):
                        source[(sid, t)] = path
                    seeds[sid][t] = merged
        print(f"  loaded {path}")
    return seeds, source


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    seeds, source = load_fragments()

    # coverage report
    print("\ncoverage:")
    for sid in sorted(seeds):
        line = f"  seed {sid}: "
        for t in TABLES:
            n = len(seeds[sid].get(t, {}))
            line += f"{t.split('_')[-1]}:{n}  "
        print(line)

    merged = {"run_config": {"seeds": 4, "episodes": 4, "horizon": 20,
                             "sims": 6, "depth": 2, "mixed": True,
                             "policies": ["rules", "puct", "puct_persist",
                                          "puct_ridge", "env_oracle"]},
              "seeds": [], "aggregate": {}, "source": {},
              "incomplete": []}
    agg = {}
    for t in TABLES:
        rows = {}
        available = [sid for sid in seeds if len(seeds[sid].get(t, {}))
                     >= 4]           # require most policies present
        merged_seeds = [seeds[sid] for sid in available]
        if len(available) < 4:
            merged["incomplete"].append(
                {"table": t, "seeds_present": available})
        for p in ["rules", "env_oracle", "puct", "puct_persist",
                  "puct_ridge"]:
            recs = [s[t][p] for s in merged_seeds if p in s.get(t, {})]
            if not recs:
                continue
            sv = [r["survival_rate"] for r in recs]
            rt = [r["mean_return"] for r in recs]
            n = len(sv)
            rows[p] = {
                "survival": statistics.mean(sv),
                "survival_se": statistics.stdev(sv) / n ** 0.5
                if n > 1 else 0.0,
                "return": statistics.mean(rt),
                "return_se": statistics.stdev(rt) / n ** 0.5
                if n > 1 else 0.0,
                "n_seeds": n,
                "per_seed_survival": sv,
            }
        agg[t] = rows
    merged["aggregate"] = agg
    merged["seeds"] = [seeds[sid] for sid in sorted(seeds)]
    merged["source"] = {f"{k[0]}/{k[1]}": v for k, v in source.items()}

    for t in TABLES:
        inc = "  [INCOMPLETE]" if any(
            i["table"] == t for i in merged["incomplete"]) else ""
        print(f"\n=== {t}{inc} ===")
        for p, a in agg[t].items():
            print(f"  {p:<13} surv {a['survival']:.2f} +- "
                  f"{a['survival_se']:.2f} (n={a['n_seeds']})"
                  f"  ret {a['return']:+8.2f}")

    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(merged, f, indent=2, default=str)
        print(f"\n-> {args.out}")


if __name__ == "__main__":
    main()
