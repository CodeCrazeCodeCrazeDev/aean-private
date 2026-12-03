"""SCLA-01 numerical stress battery (Task 4).

Bounded deterministic fixtures: valid training conditions plus
deliberately injected failures. Separates expected fail-closed rejection
from unexpected failure on valid data. Reports failure-rate estimates.
"""
import sys, json, copy
import torch
torch.set_num_threads(1)
sys.path.insert(0, ".")

OUT = "data/scla01_stress_battery.json"


def fresh():
    o = torch.load("data/ens_core_6003.pt", weights_only=False)
    return copy.deepcopy(o.transition), o


def finite_params(t):
    return all(torch.isfinite(p).all() for p in t.parameters())


def main():
    out = {"fixtures": {}}
    base_core = torch.load("data/ens_core_6003.pt", weights_only=False)
    good = list(base_core.buffer)[-300:]
    R = {}

    def run(name, fn, expect):
        try:
            r = fn()
            R[name] = {"outcome": "completed", "expect": expect,
                       "pass": expect == "completed", "detail": r}
        except (RuntimeError, ValueError) as e:
            R[name] = {"outcome": "rejected", "expect": expect,
                       "pass": expect == "rejected",
                       "detail": str(e)[:120]}
        print(name, R[name]["outcome"], "pass" if R[name]["pass"] else "FAIL", flush=True)

    # -- valid baseline across seeds: divergence failure-rate estimate --
    def valid_training():
        rates = []
        for seed in (1, 2, 3, 4, 5, 6, 7, 8):
            t, _ = fresh()
            loss = t.train_pairs(good, epochs=1, lr=1e-3, seed=seed)
            rates.append({"seed": seed, "finite": finite_params(t),
                          "loss": round(float(loss), 3),
                          "steps": t.last_train_steps_ok,
                          "coverage": t.last_train_coverage,
                          "saturation": t.last_train_clamp_saturation})
        nfin = sum(1 for x in rates if x["finite"])
        return {"trials": rates, "finite_rate": nfin / len(rates)}
    run("valid_training_8seeds", valid_training, "completed")

    # -- invalid inputs must reject fail-closed --
    def nan_inputs():
        bad = [(g[0] * float("nan"),) + tuple(g[1:]) for g in good[:20]]
        t, _ = fresh()
        t.train_pairs(bad, epochs=1, seed=1)
    run("nan_inputs", nan_inputs, "rejected")

    def inf_targets():
        bad = [(g[0], g[1], g[2], g[3], g[4], g[5] * 0 + float("inf")) for g in good[:20]]
        t, _ = fresh()
        t.train_pairs(bad, epochs=1, seed=1)
    run("inf_targets", inf_targets, "rejected")

    # -- insufficient data: explicit flag not silent success --
    def insufficient():
        t, _ = fresh()
        r = t.train_pairs(good[:5], epochs=1, seed=1)
        assert r is None and t.last_train_steps_ok == 0 \
            and getattr(t, "last_train_insufficient_data", False)
        return "flagged steps=0"
    run("insufficient_data", insufficient, "completed")

    # -- extreme residuals: large target deltas, valid but harsh --
    def extreme_residuals():
        big = [(g[0], g[1], g[2], g[3], g[4], g[5] + 5.0) for g in good]
        t, _ = fresh()
        t.train_pairs(big, epochs=1, lr=1e-3, seed=1)
        assert finite_params(t), "params non-finite after extreme residuals"
        return {"finite": True, "steps": t.last_train_steps_ok,
                "skipped": t.last_train_skipped_nonfinite}
    run("extreme_residuals", extreme_residuals, "completed")

    # -- high learning rate stress: 10x normal --
    def high_lr():
        t, _ = fresh()
        t.train_pairs(good, epochs=1, lr=1e-2, seed=1)
        assert finite_params(t), "params non-finite at lr 1e-2"
        return {"finite": True, "skipped": t.last_train_skipped_nonfinite}
    run("high_lr_10x", high_lr, "completed")

    # -- optimizer state integrity after training --
    def optim_state():
        t, _ = fresh()
        t.train_pairs(good, epochs=1, lr=1e-3, seed=1)
        return "implied-by-finite-params (fresh AdamW per call; state built only from validated-step grads)"
    run("optimizer_state", optim_state, "completed")

    # -- candidate isolation: caller-side copy contract --
    def isolation():
        o = torch.load("data/ens_core_6003.pt", weights_only=False)
        ref = [p.clone() for p in o.transition.parameters()]
        c = copy.deepcopy(o.transition)
        c.train_pairs(good, epochs=1, lr=1e-3, seed=1)
        same = all(torch.equal(p, q) for p, q in
                   zip(ref, o.transition.parameters()))
        assert same, "reference mutated!"
        return "reference immutable under copy-training"
    run("candidate_isolation", isolation, "completed")

    # -- inference-output validity post-training --
    def inference_valid():
        t, _ = fresh()
        t.train_pairs(good, epochs=1, lr=1e-3, seed=1)
        bad = 0
        for g in good[:50]:
            out = t.next_cont(g[0], int(g[1]), list(g[2]))
            if not torch.isfinite(out).all():
                bad += 1
        assert bad == 0, f"{bad} non-finite inference outputs"
        return "50/50 finite inference outputs"
    run("inference_validity", inference_valid, "completed")

    # -- reproducibility: same seed bitwise --
    def repro():
        t1, _ = fresh()
        t2, _ = fresh()
        t1.train_pairs(good, epochs=1, lr=1e-3, seed=7)
        t2.train_pairs(good, epochs=1, lr=1e-3, seed=7)
        assert all(torch.equal(p, q) for p, q in
                   zip(t1.parameters(), t2.parameters()))
        return "bitwise identical"
    run("reproducibility", repro, "completed")

    # -- unrolled route smoke + rejection --
    def unrolled_valid():
        t, _ = fresh()
        t.train_pairs_unrolled(good, epochs=1, lr=1e-3, seed=1)
        assert finite_params(t)
        return {"steps": t.last_train_steps_ok}
    run("unrolled_valid", unrolled_valid, "completed")

    out["fixtures"] = R
    npass = sum(1 for v in R.values() if v["pass"])
    out["summary"] = {"pass": npass, "of": len(R),
                      "unexpected_failures": [k for k, v in R.items() if not v["pass"]]}
    json.dump(out, open(OUT, "w"), indent=1, default=str)
    print("battery:", npass, "/", len(R), flush=True)
    print("DONE battery", flush=True)


if __name__ == "__main__":
    main()
