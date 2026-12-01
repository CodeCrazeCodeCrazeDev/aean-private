"""EECLA corrected A-E evaluation.

Fixes the methodological flaws in the exploratory arms run:
- holdout is EPISODE-LEVEL (whole episodes, not trailing transitions)
- one consistent metric: held-out reward L1 for every arm
- ranker checkpoint sha256 recorded (lineage, not just loss)
- train/citizen episodes use distinct seeds per episode

SUPERSEDES the exploratory numbers in 04_TRAINING_RESULTS.json arms B/C/E.
"""
import hashlib, json, time, torch, torch.nn.functional as F
torch.set_num_threads(1)
from env.economy import EconomyConfig, with_action
from training.wm_pretrain import collect_pairs
from training.ranker_pretrain import pretrain_ranker
from aean.ranker import make_ranker

def collect_episodes(n, seed0, horizon=18, cfg=None):
    """list of episode-grouped pair lists, distinct seed per episode"""
    eps = []
    for i in range(n):
        eps.append(collect_pairs(1, seed=seed0 * 1000 + i,
                                 horizon=horizon, cfg=cfg))
    return eps

def feats(pairs):
    X = torch.cat([with_action(c[0], c[1], c[2]).flatten(1).float()
                   for c in pairs])
    return torch.cat([X, torch.ones(len(pairs), 1)], 1)

def rewards(pairs):
    return torch.tensor([c[3] for c in pairs], dtype=torch.float32)

def eval_rew_l1(model, pairs):
    model.eval()
    with torch.no_grad():
        inp = torch.cat([with_action(c[0], c[1], c[2]) for c in pairs])
        return F.l1_loss(model(inp)["reward_pred"], rewards(pairs)).item()

def main():
    t0 = time.time()
    print("collecting base episodes (12 train / 4 holdout) ...", flush=True)
    eps_b = collect_episodes(16, seed0=0)
    print("collecting citizen episodes ...", flush=True)
    eps_c = collect_episodes(8, seed0=1,
                             cfg=EconomyConfig(citizen_population=64))
    tr_b = [p for ep in eps_b[:12] for p in ep]
    ho_b = [p for ep in eps_b[12:] for p in ep]
    tr_c = [p for ep in eps_c for p in ep]
    out = {"evidence_label": "[MEASURED synthetic-local]",
           "protocol": {"holdout": "episode-level, 4 whole episodes",
                        "metric": "reward L1, same for all arms",
                        "train_episodes": 12, "horizon": 18},
           "arms": {}, "ts": time.time()}

    Rtr, Rho = rewards(tr_b), rewards(ho_b)
    Xtr, Xho = feats(tr_b), feats(ho_b)

    out["arms"]["A_zero_predictor"] = {"reward_l1": Rho.abs().mean().item()}

    d = torch.cdist(Xho, Xtr)  # 1NN distances
    out["arms"]["B_retrieval_1nn"] = {
        "reward_l1": (Rtr[d.argmin(1)] - Rho).abs().mean().item()}

    # standardize features so ridge is well-conditioned
    mu, sd = Xtr.mean(0), Xtr.std(0).clamp_min(1e-6)
    Xtr = (Xtr - mu) / sd; Xho = (Xho - mu) / sd
    lam = 1.0
    W = torch.linalg.solve(Xtr.T @ Xtr + lam * torch.eye(Xtr.shape[1]),
                           Xtr.T @ Rtr)
    out["arms"]["C_ridge"] = {"reward_l1": (Xho @ W - Rho).abs().mean().item()}

    rk = make_ranker("gru")
    pretrain_ranker(rk, tr_b, epochs=3)
    d_l1 = eval_rew_l1(rk, ho_b)
    d_sha = hashlib.sha256(
        torch.save(rk.state_dict(), "/tmp/_rk.pt") or
        open("/tmp/_rk.pt", "rb").read()).hexdigest() if False else None
    torch.save(rk.state_dict(), "/tmp/eecla_rk_base.pt")
    d_sha = hashlib.sha256(open("/tmp/eecla_rk_base.pt","rb").read()).hexdigest()
    out["arms"]["D_full_ranker"] = {"reward_l1": d_l1, "ckpt_sha256": d_sha[:16]}

    # E: heads-only continual fine-tune on citizens
    named = dict(rk.named_parameters())
    heads = tuple(k for k in named if any(
        s in k for s in ("value", "reward", "pol", "unc", "head")))
    for k in named:
        named[k].requires_grad_(k in heads)
    base_before = eval_rew_l1(rk, ho_b)
    pretrain_ranker(rk, tr_c, epochs=3)
    base_after = eval_rew_l1(rk, ho_b)
    torch.save(rk.state_dict(), "/tmp/eecla_rk_heads.pt")
    e_sha = hashlib.sha256(open("/tmp/eecla_rk_heads.pt","rb").read()).hexdigest()
    n_tr = sum(p.numel() for p in rk.parameters() if p.requires_grad)
    n_all = sum(p.numel() for p in rk.parameters())
    out["arms"]["E_heads_only_continual"] = {
        "trainable_frac": n_tr / n_all,
        "base_l1_before": base_before, "base_l1_after": base_after,
        "forgetting": base_after - base_before, "ckpt_sha256": e_sha[:16]}

    out["wall_time_s"] = time.time() - t0
    json.dump(out, open(
        "docs/development/experience_learning/04_TRAINING_RESULTS.json","w"),
        indent=1)
    print(json.dumps({k: v for k, v in out["arms"].items()}, default=str)[:900])

if __name__ == "__main__":
    main()
