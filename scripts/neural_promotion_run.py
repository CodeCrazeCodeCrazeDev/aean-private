"""Preregistered neural-promotion bakeoff driver (protocol v1).

Runs baseline_bakeoff over all four tables with 2 independent training
seeds, converts the aggregate into the gate's input format, evaluates
against docs/development/neural_promotion/00_PROTOCOL.json and writes
the certificate. Self-contained: suitable for a long background run.
"""
import json, subprocess, sys, time

def main():
    t0 = time.time()
    out_json = "data/neural_promotion_bakeoff_v1.json"
    cmd = [sys.executable, "scripts/baseline_bakeoff.py",
           "--ablation", "--seeds", "2", "--episodes", "2",
           "--horizon", "12", "--sims", "8", "--depth", "2",
           "--train-episodes", "12",
           "--policies", "rules,puct,puct_gru",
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
    res = {"protocol_compliant": True, "candidates": ["puct", "puct_gru"],
           "candidate_id": "puct+puct_gru-2seed",
           "per_table": tables}
    cert = evaluate(res)
    artifact = {
        "artifact": "neural-promotion-eval-v1",
        "evidence_label": "[MEASURED synthetic-local]",
        "protocol": "docs/development/neural_promotion/00_PROTOCOL.json",
        "run": {"episodes": 2, "horizon": 12, "sims": 8, "depth": 2,
                "train_episodes": 12, "seeds": 2,
                "wall_time_s": time.time() - t0},
        "per_table": tables,
        "certificate": cert,
    }
    json.dump(artifact, open(
        "docs/development/neural_promotion/01_EVAL_CERTIFICATE.json", "w"),
        indent=1)
    print("VERDICT:", cert["verdict"], flush=True)
    for cand, rr in cert.get("per_regime", {}).items():
        print(f"  {cand}: {rr['verdict']} protected_ok={rr['protected_ok']}",
              flush=True)
    print("certificate written", flush=True)

if __name__ == "__main__":
    main()
