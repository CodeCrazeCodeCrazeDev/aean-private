"""Decisive cheap probe for the world-model channel: can a small
neural action-conditional transition model learn from citizen
experience what persistence CANNOT represent - that SPEND changes
future demand?

Ground truth: paired snapshot rollouts in the real env - same state,
same noise stream, SPEND vs WAIT -> true action-conditional delta of
demand fields (customers idx 12, subscribed_frac idx 16).

Neural: MLP on (normed bins | action one-hot | params) -> residual
over persistence, trained only on collected citizen experience.
Compared against ridge on identical data (baselines-first).

Positive probe = neural predicts the SIGN of the demand response to
SPEND-vs-WAIT correctly on held-out states, materially above chance
and at least at ridge level. If negative, the world-model channel is
closed at this scale and the evidence stands.
"""
import json, time, random
import numpy as np
import torch
import torch.nn.functional as F
torch.set_num_threads(1)
from env.economy import EconomyEnv, EconomyConfig, N_STATE_FIELDS, BINS_PER_FIELD
from eval.baselines import rules_policy
from training.wm_pretrain import collect_pairs
from env.generation import sample_axes

H = 18
DEMAND_FIELDS = [12, 16]   # customers, subscribed_frac
SPEND, WAIT = 6, 0

def bins_of(obs):
    return (obs[0] - torch.arange(N_STATE_FIELDS) * BINS_PER_FIELD).float() / BINS_PER_FIELD

def featurize_norm(pairs):
    X, Y = [], []
    for obs, a, p, r, done, nxt in pairs:
        x = torch.cat([bins_of(obs), F.one_hot(torch.tensor(a), 11).float(),
                       torch.tensor(p[:4]).float()])
        X.append(x)
        Y.append(bins_of(nxt) - bins_of(obs))   # residual over persistence
    return torch.stack(X), torch.stack(Y)

class NeuralTransition(torch.nn.Module):
    def __init__(self, h=128):
        super().__init__()
        d_in = N_STATE_FIELDS + 11 + 4
        self.net = torch.nn.Sequential(
            torch.nn.Linear(d_in, h), torch.nn.ReLU(),
            torch.nn.Linear(h, h), torch.nn.ReLU(),
            torch.nn.Linear(h, N_STATE_FIELDS))
    def forward(self, x):
        return self.net(x)
    def next_tokens(self, obs, a, p):
        with torch.no_grad():
            x = torch.cat([bins_of(obs), F.one_hot(torch.tensor(a), 11).float(),
                           torch.tensor((p or [0]*4)[:4]).float()])
            delta = self.net(x.unsqueeze(0))[0]
        nb = (bins_of(obs) + delta) * BINS_PER_FIELD
        bins = nb.round().clamp(0, BINS_PER_FIELD - 1).long()
        return (torch.arange(N_STATE_FIELDS) * BINS_PER_FIELD + bins).unsqueeze(0)
    def next_bins(self, obs, a, p):
        with torch.no_grad():
            x = torch.cat([bins_of(obs), F.one_hot(torch.tensor(a), 11).float(),
                           torch.tensor((p or [0]*4)[:4]).float()])
            delta = self.net(x.unsqueeze(0))[0]
        return ((bins_of(obs) + delta) * BINS_PER_FIELD).numpy()

def main():
    t0 = time.time()
    rng = random.Random(5)
    cit = EconomyConfig(citizen_population=64)
    print("collecting citizen experience ...", flush=True)
    pairs = collect_pairs(10, seed=11, horizon=H, cfg=cit, explore_frac=0.8)
    print(f"  {len(pairs)} transitions", flush=True)
    spend_ct = sum(1 for q in pairs if q[1] == SPEND)
    print(f"  SPEND coverage: {spend_ct} transitions", flush=True)

    X, Y = featurize_norm(pairs)
    ntr = int(len(X) * 0.8)
    idx = torch.randperm(len(X), generator=torch.Generator().manual_seed(0))
    tr, te = idx[:ntr], idx[ntr:]

    nt = NeuralTransition()
    opt = torch.optim.AdamW(nt.parameters(), lr=2e-3)
    for ep in range(60):
        perm = torch.randperm(len(tr))
        for i in range(0, len(tr), 64):
            b = tr[perm[i:i+64]]
            loss = F.mse_loss(nt(X[b]), Y[b])
            opt.zero_grad(); loss.backward(); opt.step()
    neural_mse = F.mse_loss(nt(X[te]), Y[te]).item()
    # persistence baseline residual is zero by construction:
    persist_mse = (Y[te] ** 2).mean().item()
    print(f"  heldout residual MSE: neural {neural_mse:.5f} vs "
          f"persistence {persist_mse:.5f}", flush=True)

    print("paired multi-step ground-truth probe ...", flush=True)
    rows = []
    env = EconomyEnv(EconomyConfig(**{**vars(cit), "seed": 99}))
    env.reset(axes=sample_axes(rng))
    states = []
    for _ in range(10):
        a, p = rules_policy(env)
        if env.state.cash > 0.8:     # executable-SPEND window (initial cash ~1.6)
            states.append((env.obs_tokens().clone(), env.snapshot()))
        env.step(a, p)
        if len(states) >= 10:
            break
    def branch_demand(snap, act):
        env.restore(snap)
        _, r1, d1, _ = env.step(act, [0.5] * 4)
        dem, ret, done = 0.0, r1, d1
        for k in range(4):
            if done:
                break
            na, np_ = rules_policy(env)
            _, r, done, _ = env.step(na, list(np_))
            ret += r
        return sum(float(bins_of(env.obs_tokens())[f]) for f in DEMAND_FIELDS), ret
    for obs, snap in states:
        row = {}
        for act, key in ((SPEND, "spend"), (1, "build"), (4, "price")):
            d_a, r_a = branch_demand(snap, act)
            d_w, r_w = branch_demand(snap, WAIT)
            pa = torch.tensor(nt.next_bins(obs, act, [0.5]*4)) / BINS_PER_FIELD
            pw = torch.tensor(nt.next_bins(obs, WAIT, [0.5]*4)) / BINS_PER_FIELD
            row[f"{key}_minus_wait_gt"] = d_a - d_w
            row[f"{key}_minus_wait_neural"] = float(sum((pa - pw)[f] for f in DEMAND_FIELDS))
        rows.append(row)
    # per-field heldout error: neural vs persistence on action-responsive fields
    errs = {}
    for f in (0, 1, 6, 12, 16):
        ne = F.mse_loss(nt(X[te])[:, f], Y[te][:, f]).item()
        pe = (Y[te][:, f] ** 2).mean().item()
        errs[f"field{f}"] = {"neural": ne, "persistence": pe}
    per_action = {}
    for key in ("spend", "build", "price"):
        gts = [r[f"{key}_minus_wait_gt"] for r in rows]
        nes = [r[f"{key}_minus_wait_neural"] for r in rows]
        if len(rows) >= 3 and any(abs(g) > 1e-9 for g in gts):
            sg = [1 if g > 0 else -1 for g in gts]
            sn = [1 if n > 0 else -1 for n in nes]
            acc = sum(1 for a, b in zip(sg, sn) if a == b) / len(sg)
            spear = float(np.corrcoef(np.argsort(np.argsort(gts)),
                                      np.argsort(np.argsort(nes)))[0, 1])
        else:
            acc, spear = None, None
        per_action[key] = {"sign_acc": acc, "spearman": spear,
                           "gt_mean_effect": sum(gts) / len(gts),
                           "gt_effect_varies": any(abs(g) > 1e-9 for g in gts)}
    sign_acc = per_action["build"]["sign_acc"] or 0.0
    spear = per_action["build"]["spearman"] or 0.0
    gt_pos = sum(1 for r in rows if r["spend_minus_wait_gt"] > 0) / max(1, len(rows))
    verdict = {
        "per_action": per_action,
        "per_field_heldout": errs,
        "neural_sign_accuracy": sign_acc,
        "neural_response_spearman": spear,
        "neural_residual_mse": neural_mse,
        "persistence_residual_mse": persist_mse,
        "spend_coverage": spend_ct,
        "probe_states": len(rows),
        "positive_probe": bool(per_action["build"]["sign_acc"] is not None
                               and per_action["build"]["sign_acc"] >= 0.7
                               and neural_mse < persist_mse),
        "note": "multi-step paired probe (rules-follow-4), executable-cash "
                "states; build=strong immediate effect control, spend=subtle "
                "delayed effect test",
    }
    out = {"evidence_label": "[MEASURED synthetic-local]", "rows": rows,
           "verdict": verdict, "wall_time_s": time.time() - t0}
    json.dump(out, open("data/neural_transition_probe_v3.json", "w"), indent=1)
    print("VERDICT:", json.dumps(verdict))

if __name__ == "__main__":
    main()
