"""Contrast-ACCURACY probe: is high action contrast CORRECT contrast?
Ground truth: paired snapshot branching in the real env (same state,
branch action vs WAIT, then rules-follow-4 - the probe-v3 pattern).
Models: flat MLP (high contrast), K3Loop v3 parallel (medium), and
their sign/spearman agreement with realized ground-truth effects on
demand fields [12,16] + cash field 1."""
import json, sys
import numpy as np
import torch
torch.set_num_threads(1)
sys.path.insert(0, ".")
from ops.unified_core import MoETransitionModel, K3LoopTransition, NeuralTransitionModel
from env.economy import EconomyConfig, EconomyEnv
from env.generation import sample_axes
from eval.baselines import rules_policy
from training.wm_pretrain import collect_pairs, collect_pairs_mixed

H = 24
WAIT, BUILD, SPEND, PRICE = 0, 1, 6, 4
DEMAND_FIELDS = [12, 16]
ALL_FIELDS = [1] + DEMAND_FIELDS   # cash + demand
BINS_PER_FIELD = 16

def load_data():
    train = collect_pairs_mixed(15, seed=11, horizon=H, explore_frac=0.8)
    for seed in (101, 102):
        train += collect_pairs(10, seed=seed, horizon=H,
                               cfg=EconomyConfig(citizen_population=64), explore_frac=0.8)
    train += collect_pairs(10, seed=104, horizon=H,
                           cfg=EconomyConfig(tom_competitors=True), explore_frac=0.8)
    return train

def main():
    train = load_data()
    print("training 3 models ...", flush=True)
    models = {
        "flat_mlp": NeuralTransitionModel(19, 11, h=256),
        "moe": MoETransitionModel(19, 11, h=256),
        "k3loop_v3": K3LoopTransition(19, 11, loop_passes=2),
    }
    for m in models.values():
        m.train_pairs(train, epochs=80)

    print("gathering probe states ...", flush=True)
    rng = np.random.default_rng(5)
    env = EconomyEnv(EconomyConfig(citizen_population=64, seed=99))
    env.reset(axes=sample_axes(rng))
    states = []
    for _ in range(14):
        a, p = rules_policy(env)
        if env.state.cash > 0.8:
            states.append((env.obs_tokens().clone(), env.snapshot()))
        env.step(a, p)
        if len(states) >= 8:
            break

    def branch(snap, act):
        env.restore(snap)
        _, _, done, _ = env.step(act, [0.5] * 4)
        for _ in range(4):
            if done:
                break
            na, np_ = rules_policy(env)
            _, _, done, _ = env.step(na, list(np_))
        obs = env.obs_tokens().float()
        off = torch.arange(19) * BINS_PER_FIELD
        return ((obs[0] - off) / BINS_PER_FIELD)  # normed bins

    rows = []
    for obs, snap in states:
        gt_w = branch(snap, WAIT)
        row = {}
        for act, key in ((BUILD, "build"), (SPEND, "spend")):
            gt_a = branch(snap, act)
            row[f"{key}_gt"] = (gt_a - gt_w)[ALL_FIELDS].numpy().tolist()
            for mname, m in models.items():
                pa = torch.tensor(m.next_bins(obs, act, [0.5] * 4))
                pw = torch.tensor(m.next_bins(obs, WAIT, [0.5] * 4))
                pred = ((pa - pw) / BINS_PER_FIELD)[ALL_FIELDS]
                row[f"{key}_{mname}"] = pred.tolist()
        rows.append(row)
    print(f"  {len(rows)} paired states", flush=True)

    out = {"evidence_label": "[MEASURED synthetic-local]", "models": {}}
    for mname in models:
        stats = {}
        for key in ("build", "spend"):
            gts = np.array([r[f"{key}_gt"] for r in rows]).sum(1)   # aggregate over fields
            prs = np.array([r[f"{key}_{mname}"] for r in rows]).sum(1)
            vary = np.abs(gts) > 1e-9
            if vary.sum() >= 3:
                sg = np.sign(gts[vary]); sp = np.sign(prs[vary])
                acc = float((sg == sp).mean())
                spear = float(np.corrcoef(np.argsort(np.argsort(gts)),
                                          np.argsort(np.argsort(prs)))[0, 1])
            else:
                acc, spear = None, None
            stats[key] = {"sign_acc": acc, "spearman": spear,
                          "gt_mean": float(gts.mean()),
                          "pred_mean": float(prs.mean()),
                          "pred_absmean": float(np.abs(prs).mean()),
                          "gt_absmean": float(np.abs(gts).mean()),
                          "n_varying": int(vary.sum())}
        out["models"][mname] = stats
        print(mname, json.dumps(stats), flush=True)
    out["probe_states"] = len(rows)
    out["note"] = ("sign_acc/spearman vs ground-truth paired branching; "
                   "pred_absmean vs gt_absmean = contrast CALIBRATION, "
                   "not just magnitude")
    json.dump(out, open("data/contrast_accuracy_probe.json", "w"), indent=1)
    print("DONE")

if __name__ == "__main__":
    main()
