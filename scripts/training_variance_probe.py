"""Training-instance variance probe: train 3 independent instances on
the SAME collected buffer (data identical, only training stochasticity
differs), evaluate citizens+both survival/return at 3 seeds each.
Sizes the variance problem before any ensemble construction -
measurement before building."""
import sys, torch
torch.set_num_threads(1)
sys.path.insert(0, ".")
from env.economy import EconomyConfig
from eval.baselines import draw_axes, evaluate_policy, rules_policy
from training.ranker_pretrain import pretrain_ranker
from scripts.train_cont_cache import build_cont_core
from scripts.k3loop_pricevar_confirm import train_pricevar

H = 24
REGIMES = {
    "shifted_citizens": EconomyConfig(citizen_population=64),
    "shifted_both": EconomyConfig(tom_competitors=True, citizen_population=64),
}

def main():
    instances = []
    for inst in range(3):
        torch.manual_seed(1000 + inst)  # independent init/training draws
        core = build_cont_core()
        train_pricevar(core)
        pretrain_ranker(core.ranker, list(core.buffer), epochs=3)
        instances.append(core)
        print(f"instance {inst} trained", flush=True)
    for inst, core in enumerate(instances):
        core.unc_weight = 1.0
        for seed in (2, 3, 4):
            axes = draw_axes(3, 42 + seed)
            for reg, cfg in REGIMES.items():
                res = evaluate_policy(f"i{inst}_{reg}", lambda env: core.decide(env, n_sims=8, depth=2),
                                      axes, cfg=cfg, horizon=H, seed_base=5000 + seed * 100)
                print(f"  inst{inst} s{seed} {reg}: surv {res.survival_rate:.2f} ret {res.mean_return:+.2f}", flush=True)
    print("DONE", flush=True)

if __name__ == "__main__":
    main()
