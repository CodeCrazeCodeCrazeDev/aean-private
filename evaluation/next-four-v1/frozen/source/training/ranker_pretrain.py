"""E3 ranker pretraining: same supervision the big model's heads get,
minus the world-model state loss. Pairs are (obs, a, params, r, done,
next_obs) from collect_pairs(_mixed).

Objectives:
  reward:      MSE(r_head(obs,a,p), r)
  value:       TD bootstrap  V(obs) -> r + gamma*V(next)*(1-done)
  policy:      BC cross-entropy on the recorded action type
  uncertainty: MSE on the realized absolute reward error
               (self-calibration without a state head to score against)
"""
import random
import torch
import torch.nn.functional as F

from env.economy import with_action


def pretrain_ranker(ranker, pairs, epochs: int = 3, batch: int = 64,
                    lr: float = 1e-3, gamma: float = 0.95) -> dict:
    ranker.train()
    opt = torch.optim.AdamW(ranker.parameters(), lr=lr)
    rng = random.Random(0)
    hist = {k: [] for k in ("value", "reward", "policy", "unc")}
    for _ in range(epochs):
        rng.shuffle(pairs)
        totals = dict.fromkeys(hist, 0.0)
        cnt = 0
        for i in range(0, len(pairs), batch):
            chunk = pairs[i:i + batch]
            B = len(chunk)
            cnt += B
            inp = torch.cat([with_action(c[0], c[1], c[2]) for c in chunk])
            nxt = torch.cat([c[5] for c in chunk])
            rew = torch.tensor([c[3] for c in chunk], dtype=torch.float32)
            done = torch.tensor([c[4] for c in chunk],
                                dtype=torch.float32)
            acts = torch.tensor([c[1] for c in chunk], dtype=torch.long)

            out = ranker(inp)
            with torch.no_grad():
                v_next = ranker(nxt)["value"]
            v_tgt = rew + gamma * v_next * (1.0 - done)
            l_val = F.mse_loss(out["value"], v_tgt)
            l_rew = F.mse_loss(out["reward_pred"], rew)
            l_pol = F.cross_entropy(out["action_logits"], acts)
            with torch.no_grad():
                unc_tgt = (out["reward_pred"] - rew).abs()
            l_unc = F.mse_loss(out["uncertainty"], unc_tgt)

            loss = l_val + l_rew + l_pol + l_unc
            opt.zero_grad()
            loss.backward()
            opt.step()
            totals["value"] += l_val.item() * B
            totals["reward"] += l_rew.item() * B
            totals["policy"] += l_pol.item() * B
            totals["unc"] += l_unc.item() * B
        for k in hist:
            hist[k].append(totals[k] / max(cnt, 1))
    return {k + "_loss_history": v for k, v in hist.items()}


def pretrain_ranker_pairwise(ranker, pairs, cf, epochs: int = 3,
                             batch: int = 64, lr: float = 1e-3,
                             gamma: float = 0.95,
                             rank_weight: float = 1.0,
                             eps: float = 1e-4) -> dict:
    """pretrain_ranker + pairwise ordering supervision, jointly in one
    loop. cf = counterfactual pairs (obs, a1,p1,r1, a2,p2,r2) from
    collect_cf_pairs. The audit measured the reward head's pairwise
    sign-accuracy at 0.29-0.42 -- below chance on exactly the decisions
    where it diverges from rules. Single-branch MSE cannot teach
    ordering; this adds a logistic loss on sign(r2 - r1) directly:

    l_rank = mean softplus(-(pred2 - pred1) * sign(r2 - r1)), masked on
    near-ties (|r2 - r1| < eps) which carry no ordering signal."""
    ranker.train()
    opt = torch.optim.AdamW(ranker.parameters(), lr=lr)
    rng = random.Random(0)
    hist = {k: [] for k in ("value", "reward", "policy", "unc", "rank")}
    for _ in range(epochs):
        rng.shuffle(pairs)
        rng.shuffle(cf)
        totals = dict.fromkeys(hist, 0.0)
        cnt = 0
        for i in range(0, len(pairs), batch):
            chunk = pairs[i:i + batch]
            B = len(chunk)
            cnt += B
            inp = torch.cat([with_action(c[0], c[1], c[2]) for c in chunk])
            nxt = torch.cat([c[5] for c in chunk])
            rew = torch.tensor([c[3] for c in chunk], dtype=torch.float32)
            done = torch.tensor([c[4] for c in chunk],
                                dtype=torch.float32)
            acts = torch.tensor([c[1] for c in chunk], dtype=torch.long)

            out = ranker(inp)
            with torch.no_grad():
                v_next = ranker(nxt)["value"]
            v_tgt = rew + gamma * v_next * (1.0 - done)
            l_val = F.mse_loss(out["value"], v_tgt)
            l_rew = F.mse_loss(out["reward_pred"], rew)
            l_pol = F.cross_entropy(out["action_logits"], acts)
            with torch.no_grad():
                unc_tgt = (out["reward_pred"] - rew).abs()
            l_unc = F.mse_loss(out["uncertainty"], unc_tgt)

            loss = l_val + l_rew + l_pol + l_unc
            l_rank = torch.tensor(0.0)
            if cf:
                # cf is ~n_alt x len(pairs): scale the index so the cf
                # list is covered once per pair-epoch, in stride order
                ci = (i * len(cf) // max(len(pairs), 1)) % len(cf)
                cchunk = cf[ci:ci + B]
                i1 = torch.cat([with_action(c[0], c[1], c[2])
                                for c in cchunk])
                i2 = torch.cat([with_action(c[0], c[4], c[5])
                                for c in cchunk])
                # cf tuple: (obs, a1,p1,r1, a2,p2,r2 [,d_ret])
                # d_ret (multi-step paired return delta) when present,
                # else the 1-step reward delta r2 - r1.
                sgn = torch.tensor(
                    [1.0 if (c[7] if len(c) > 7 else c[6] - c[3]) > eps
                     else -1.0
                     if (c[7] if len(c) > 7 else c[6] - c[3]) < -eps
                     else 0.0
                     for c in cchunk], dtype=torch.float32)
                d_pred = (ranker(i2)["reward_pred"]
                          - ranker(i1)["reward_pred"])
                mask = sgn != 0
                if mask.any():
                    l_rank = (F.softplus(-d_pred * sgn) * mask
                              ).sum() / mask.sum()
                    loss = loss + rank_weight * l_rank
            opt.zero_grad()
            loss.backward()
            opt.step()
            totals["value"] += l_val.item() * B
            totals["reward"] += l_rew.item() * B
            totals["policy"] += l_pol.item() * B
            totals["unc"] += l_unc.item() * B
            totals["rank"] += float(l_rank.detach()) * B
        for k in hist:
            hist[k].append(totals[k] / max(cnt, 1))
    return {k + "_loss_history": v for k, v in hist.items()}
