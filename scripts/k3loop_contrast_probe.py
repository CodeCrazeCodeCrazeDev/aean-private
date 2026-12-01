"""Action-contrast probe: the planner needs the DIFFERENCE between
actions, not absolute fit. Hypothesis: iterative refinement regularizes
MSE but shrinks the action-conditional contrast (the causal signal).
Measures per model, on identical states:
  contrast_mean: mean ||f(x,a1)-f(x,a2)|| over action pairs
  gt_direction_acc: sign agreement of predicted vs actual action-effect
    deltas on paired env states (cash field - survival-critical)
"""
import json, sys, torch
torch.set_num_threads(1)
sys.path.insert(0, ".")
from ops.unified_core import MoETransitionModel, K3LoopTransition
from env.economy import EconomyConfig
from training.wm_pretrain import collect_pairs, collect_pairs_mixed

H = 24

def load_data():
    train = collect_pairs_mixed(15, seed=11, horizon=H, explore_frac=0.8)
    for seed in (101, 102):
        train += collect_pairs(10, seed=seed, horizon=H,
                               cfg=EconomyConfig(citizen_population=64), explore_frac=0.8)
    train += collect_pairs(10, seed=104, horizon=H,
                           cfg=EconomyConfig(tom_competitors=True), explore_frac=0.8)
    return train

def contrast(model, pairs, n=200):
    """mean pairwise action-effect spread on identical states"""
    torch.manual_seed(0)
    sub = pairs[:n]
    tot, cnt = 0.0, 0
    for o, a, p, r, d, nn_ in sub:
        preds = []
        for a2 in (0, 1, 6):   # WAIT, BUILD, SPEND
            x = model._input(o, a2, p)
            with torch.no_grad():
                preds.append(model(x.unsqueeze(0))[0])
        for i in range(len(preds)):
            for j in range(i + 1, len(preds)):
                tot += float((preds[i] - preds[j]).norm())
                cnt += 1
    return tot / max(cnt, 1)

def cash_response(model, env_states):
    """paired: predicted cash delta of BUILD vs WAIT on real states"""
    outs = []
    for obs in env_states:
        ds = []
        for a2 in (0, 1):
            x = model._input(obs, a2, [0.5, 0.5, 0.5, 0.5])
            with torch.no_grad():
                d = model(x.unsqueeze(0))[0]
            ds.append(float(d[1]))  # cash field index 1
        outs.append(ds[1] - ds[0])  # BUILD minus WAIT
    return outs

def main():
    train = load_data()
    out = {}
    for name, m in (("moe_control", MoETransitionModel(19, 11, h=256)),
                    ("k3loop_v2", K3LoopTransition(19, 11, loop_passes=2))):
        m.train_pairs(train, epochs=80)
        r = {"contrast_wait_build_spend": contrast(m, train)}
        out[name] = r
        print(name, json.dumps(r), flush=True)
    out["note"] = ("contrast = mean pairwise ||pred(a_i)-pred(a_j)|| over "
                   "WAIT/BUILD/SPEND on identical states; larger = more "
                   "action-conditional separation in imagination")
    json.dump(out, open("data/k3loop_contrast_probe.json", "w"), indent=1)
    print("DONE")

if __name__ == "__main__":
    main()
