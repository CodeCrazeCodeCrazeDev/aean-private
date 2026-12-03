"""Phase-4 contract supplement: action-effect prediction error + variance
calibration on held-out transitions; peak RAM probe. Cheap, no episodes."""
import sys, json, time
import torch
torch.set_num_threads(1)
sys.path.insert(0, ".")

def main():
    import numpy as np
    out = {}
    for seed, label in ((6001, "E_instance_6001"), (6003, "F_instance_6003")):
        core = torch.load(f"data/ens_core_{seed}.pt", weights_only=False)
        buf = list(core.buffer)
        # holdout split: last 20% of buffer transitions as prediction targets
        n = len(buf)
        test = buf[int(n*0.8):]
        errs, vars_, cal_rows = [], [], []
        for (o, a, p, r, d, nx) in test[:400]:
            try:
                with torch.no_grad():
                    pred = core.transition.next_cont(o, int(a), list(p))
                    err = (pred.flatten() - nx.flatten()).abs()
                    errs.append(float(err.mean()))
                    if hasattr(core.transition, "_mean_var"):
                        x = core.transition._input(o, int(a), list(p)).unsqueeze(0)
                        mean, logvar = core.transition._mean_var(x)
                        v = float(logvar.exp().mean())
                        vars_.append(v)
                        cal_rows.append((v, float(err.mean())))
            except Exception:
                pass
        rec = {"n": len(errs),
               "mae_per_field": sum(errs)/max(1,len(errs))}
        if vars_:
            # calibration: correlation between predicted variance and realized error
            vs = np.array([c[0] for c in cal_rows]); es = np.array([c[1] for c in cal_rows])
            if vs.std() > 1e-9 and es.std() > 1e-9:
                rec["variance_error_corr"] = float(np.corrcoef(vs, es)[0,1])
            else:
                rec["variance_error_corr"] = None
            rec["mean_pred_variance"] = float(vs.mean())
        out[label] = rec
        print(label, json.dumps(rec), flush=True)
    # peak RAM probe: evaluate one distributional episode, sample RSS
    import os, threading
    peak = [0]
    stop = [False]
    def poll():
        while not stop[0]:
            try:
                with open(f"/proc/{os.getpid()}/status") as f:
                    for line in f:
                        if line.startswith("VmRSS"):
                            kb = int(line.split()[1])
                            peak[0] = max(peak[0], kb)
            except Exception:
                pass
            time.sleep(0.2)
    core = torch.load("data/ens_core_6003.pt", weights_only=False)
    core.distributional_imagination = True
    from eval.baselines import draw_axes, run_episode
    from env.economy import EconomyEnv, EconomyConfig
    th = threading.Thread(target=poll, daemon=True)
    th.start()
    env = EconomyEnv(EconomyConfig(seed=8123))
    axes = draw_axes(1, 99)
    run_episode(env, axes[0], lambda e: core.decide(e, n_sims=8, depth=2), 24)
    stop[0] = True
    out["peak_ram_probe"] = {"rss_mb_during_episode": round(peak[0]/1024, 1)}
    print("ram:", out["peak_ram_probe"], flush=True)
    json.dump(out, open("data/phase4_supplement.json", "w"), indent=1)
    print("DONE supplement", flush=True)

if __name__ == "__main__":
    main()
