"""Candidate-fix bakeoff: MIXED-dynamics training vs the same frozen
promotion protocol. Hypothesis: citizen fragility is a training-
distribution failure, not neural incapacity. The protocol and bar are
unchanged; only the candidate's training data changed.
"""
import json, subprocess, sys, time

def main():
    t0 = time.time()
    out_json = "data/neural_promotion_mixed_confirm_v1.json"
    cmd = [sys.executable, "scripts/baseline_bakeoff.py",
           "--ablation", "--seeds", "3", "--episodes", "4",
           "--horizon", "12", "--sims", "8", "--depth", "2",
           "--train-episodes", "16", "--mixed",
           "--policies", "rules,puct_gru",
           "--out", out_json]
    print("launching:", " ".join(cmd), flush=True)
    r = subprocess.run(cmd, capture_output=True, text=True)
    print("bakeoff rc:", r.returncode, flush=True)
    if r.returncode != 0:
        print(r.stderr[-2000:], flush=True)
    d = json.load(open(out_json))
    tables = {}
    for t, tab in d["aggregate"].items():
        tables[t] = {}
        for p, a in tab.items():
            tables[t][p] = {"survival": a["survival"],
                            "se": a["survival_se"],
                            "seeds": len(a.get("per_seed_survival", [0]))}
    from ops.neural_promotion import evaluate
    res = {"protocol_compliant": True, "candidates": ["puct_gru"],
           "candidate_id": "puct_gru-mixed-3seed-confirm",
           "per_table": tables}
    cert = evaluate(res)
    artifact = {
        "artifact": "neural-promotion-mixed-confirm-v1",
        "evidence_label": "[MEASURED synthetic-local]",
        "hypothesis": "citizen fragility is a training-distribution "
                      "failure; mixed-dynamics training should repair "
                      "protected regimes while preserving the ToM win",
        "protocol": "docs/development/neural_promotion/00_PROTOCOL.json",
        "run": {"episodes": 4, "horizon": 12, "sims": 8, "depth": 2,
                "train_episodes": 16, "mixed_training": True, "seeds": 3,
                "wall_time_s": time.time() - t0},
        "per_table": tables,
        "certificate": cert,
    }
    json.dump(artifact, open(
        "docs/development/neural_promotion/03_MIXED_CONFIRM_CERTIFICATE.json",
        "w"), indent=1)
    print("VERDICT:", cert["verdict"], flush=True)
    for cand, rr in cert.get("per_regime", {}).items():
        print(f"  {cand}: {rr['verdict']} protected_ok={rr['protected_ok']}",
              flush=True)
    for t in tables:
        print(f"  {t}: " + json.dumps(
            {p: round(v["survival"], 2) for p, v in tables[t].items()}),
            flush=True)

if __name__ == "__main__":
    main()
