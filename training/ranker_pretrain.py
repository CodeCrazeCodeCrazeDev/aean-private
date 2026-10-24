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
