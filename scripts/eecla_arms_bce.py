"""EECLA mandatory comparison — arms B (retrieval), C (statistical),
E (parameter-efficient heads-only fine-tune). Reuses the same
collect/eval harness as eecla_learning_arms.py; appends results to
04_TRAINING_RESULTS.json under arms_bce."""
import json, time, torch, torch.nn.functional as F
torch.set_num_threads(1)
from env.economy import EconomyConfig, with_action
from training.wm_pretrain import collect_pairs
from training.ranker_pretrain import pretrain_ranker
from aean.ranker import make_ranker
from belief import RidgeTransition

def main():
    t0 = time.time()
    base = collect_pairs(8, seed=0, horizon=18)
    tr_b, ho_b = base[:-4], base[-4:]
    out = {"evidence_label": "[MEASURED synthetic-local]", "arms": {}}

    # B: nearest-neighbor retrieval baseline for reward prediction
    trX = torch.cat([with_action(c[0], c[1], c[2]).float().mean(0, keepdim=True)
                     for c in tr_b])
    trR = torch.tensor([c[3] for c in tr_b])
    hoX = torch.cat([with_action(c[0], c[1], c[2]).float().mean(0, keepdim=True)
                     for c in ho_b])
    hoR = torch.tensor([c[3] for c in ho_b])
    d = torch.cdist(hoX, trX)
    nn = d.argmin(1)
    b_err = (trR[nn] - hoR).abs().mean().item()
    out["arms"]["B_retrieval_1nn"] = {"reward_abs_err": b_err}

    # C: ridge on flattened obs+action features -> reward
    Xtr = torch.cat([with_action(c[0], c[1], c[2]).flatten(1).float()
                     for c in tr_b])
    Xho = torch.cat([with_action(c[0], c[1], c[2]).flatten(1).float()
                     for c in ho_b])
    Xtr = torch.cat([Xtr, torch.ones(len(tr_b), 1)], 1)
    Xho = torch.cat([Xho, torch.ones(len(ho_b), 1)], 1)
    lam = 1e-2
    W = torch.linalg.solve(Xtr.T @ Xtr + lam * torch.eye(Xtr.shape[1]),
                           Xtr.T @ trR)
    c_err = (Xho @ W - hoR).abs().mean().item()
    out["arms"]["C_ridge_statistical"] = {"reward_abs_err": c_err}

    # E: parameter-efficient — freeze GRU backbone, train heads only
    rk = make_ranker("gru")
    pretrain_ranker(rk, tr_b, epochs=3)
    cit = collect_pairs(8, seed=1, horizon=18,
                        cfg=EconomyConfig(citizen_population=64))
    tr_c = cit[:-4]
    named = {n: p for n, p in rk.named_parameters()}
    head_params = [p for n, p in rk.named_parameters()
                   if any(k in n for k in ("value", "reward", "pol",
                                           "unc", "head"))]
    frozen = [n for n in named if not any(
        k in n for k in ("value", "reward", "pol", "unc", "head"))]
    for n in frozen:
        named[n].requires_grad_(False)
    # held-out base reward loss before fine-tune
    def eval_rew(model, pairs):
        model.eval()
        with torch.no_grad():
            rew = torch.tensor([c[3] for c in pairs],
                               dtype=torch.float32)
            inp = torch.cat([with_action(c[0], c[1], c[2])
                             for c in pairs])
            return F.l1_loss(model(inp)["reward_pred"], rew).item()
    base_before = eval_rew(rk, ho_b)
    n_train = sum(p.numel() for p in rk.parameters() if p.requires_grad)
    n_total = sum(p.numel() for p in rk.parameters())
    pretrain_ranker(rk, tr_c, epochs=3)   # only unfrozen heads move
    base_after = eval_rew(rk, ho_b)
    out["arms"]["E_param_efficient_heads_only"] = {
        "trainable_frac": n_train / n_total,
        "base_reward_before": base_before,
        "base_reward_after_continual": base_after,
        "forgetting": base_after - base_before,
        "note": "heads-only fine-tune on citizens pairs"}
    out["wall_time_s"] = time.time() - t0
    r = json.load(open(
        "docs/development/experience_learning/04_TRAINING_RESULTS.json"))
    r["arms"].update({k: v for k, v in out["arms"].items()})
    json.dump(r, open(
        "docs/development/experience_learning/04_TRAINING_RESULTS.json",
        "w"), indent=1)
    print(json.dumps(out["arms"], default=str)[:900])

if __name__ == "__main__":
    main()
