"""EX-05: does a neural RESIDUAL over the persistence baseline beat
persistence alone on held-out next-state prediction?

  s_hat = s_t + r_theta(s_t, a_t)    vs    s_hat = s_t

Episode-level holdout. Metric: mean |error| over continuous obs fields.
This is the review's focused research question: can the neural system
learn economically meaningful patterns the baseline misses?
"""
import json, time, torch, torch.nn as nn, torch.nn.functional as F
torch.set_num_threads(1)
from env.economy import with_action

def collect(n, seed0):
    from training.wm_pretrain import collect_pairs
    eps = []
    for i in range(n):
        eps.append(collect_pairs(1, seed=seed0 * 1000 + i, horizon=18))
    return eps

def xy(pairs):
    X, Yd = [], []
    for c in pairs:
        X.append(with_action(c[0], c[1], c[2]).flatten().float())
        Yd.append((c[5].flatten().float() - c[0].flatten().float()))
    L = min(len(x) for x in X)
    X = torch.stack([x[:L] for x in X]); Yd = torch.stack([y[:L] for y in Yd])
    return X, Yd

def main():
    t0 = time.time()
    print("collecting episodes ...", flush=True)
    eps = collect(12, 0)
    tr = [p for ep in eps[:9] for p in ep]
    ho = [p for ep in eps[9:] for p in ep]
    Xtr, Dtr = xy(tr); Xho, Dho = xy(ho)
    mu, sd = Xtr.mean(0), Xtr.std(0).clamp_min(1e-4)
    Xtr_n = (Xtr - mu) / sd; Xho_n = (Xho - mu) / sd
    dmu, dsd = Dtr.mean(0), Dtr.std(0).clamp_min(1e-4)
    Dtr_n = (Dtr - dmu) / dsd

    # persistence baseline: residual = 0 -> error = |delta|
    base_err = Dho.abs().mean().item()

    # residual MLP: predict the delta
    torch.manual_seed(0)
    d_in = Xtr.shape[1]; d_out = Dtr.shape[1]
    res = nn.Sequential(nn.Linear(d_in, 128), nn.SiLU(),
                        nn.Linear(128, d_out))
    opt = torch.optim.AdamW(res.parameters(), lr=1e-3)
    res.train()
    for ep in range(5):
        idx = torch.randperm(len(Xtr))
        for i in range(0, len(Xtr), 64):
            b = idx[i:i+64]
            loss = F.mse_loss(res(Xtr_n[b]), Dtr_n[b])
            opt.zero_grad(); loss.backward(); opt.step()
    res.eval()
    with torch.no_grad():
        pred_n = res(Xho_n)
        pred = pred_n * dsd + dmu
        res_err = (Dho - pred).abs().mean().item()
    params = sum(p.numel() for p in res.parameters())

    improvement = base_err - res_err
    out = {"artifact": "ex05-residual-eval", "evidence_label":
           "[MEASURED synthetic-local]",
           "protocol": {"holdout": "episode-level (3 whole episodes)",
                        "metric": "mean |delta error| continuous obs fields",
                        "residual_params": params},
           "persistence_err": base_err, "residual_err": res_err,
           "improvement": improvement,
           "beats_baseline": improvement > 0.05,
           "wall_time_s": time.time() - t0}
    json.dump(out, open("data/ex05_residual_results.json", "w"), indent=1)
    print(json.dumps({k: out[k] for k in
                      ("persistence_err","residual_err","improvement",
                       "beats_baseline")}))

if __name__ == "__main__":
    main()
