"""Train the canonical fullbal K3Loop core ONCE and cache weights -
probe scripts reload in seconds instead of retraining per probe."""
import sys, torch
torch.set_num_threads(1)
sys.path.insert(0, ".")
from ops.unified_core import UnifiedCognitiveCore, K3LoopTransition
from env.economy import EconomyConfig
from eval.baselines import rules_policy
from training.wm_pretrain import collect_pairs, collect_pairs_mixed
from training.ranker_pretrain import pretrain_ranker
from aean.ranker import make_ranker

H = 24

def build_core():
    rk = make_ranker("gru")
    pretrain_ranker(rk, collect_pairs(8, seed=0, horizon=H), epochs=3)
    core = UnifiedCognitiveCore(rk)
    core.transition = K3LoopTransition(19, 11, h=256, n_experts=3,
                                       loop_passes=2, hist_k=5)
    return core

def train_canonical(core):
    core.observe_many(collect_pairs_mixed(15, seed=11, horizon=H, explore_frac=0.8))
    cfg_cit = EconomyConfig(citizen_population=64)
    cfg_tom = EconomyConfig(tom_competitors=True)
    cfg_both = EconomyConfig(tom_competitors=True, citizen_population=64)
    core.observe_many(collect_pairs(10, seed=101, horizon=H, cfg=cfg_cit, explore_frac=0.8))
    core.observe_many(collect_pairs(10, seed=102, horizon=H, cfg=cfg_cit, explore_frac=0.8))
    core.observe_many(collect_pairs(10, seed=104, horizon=H, cfg=cfg_tom, explore_frac=0.8))
    core.observe_many(collect_pairs(10, seed=201, horizon=H, cfg=cfg_cit, explore_frac=0.3, policy_fn=rules_policy))
    core.observe_many(collect_pairs(10, seed=202, horizon=H, cfg=cfg_cit, explore_frac=0.3, policy_fn=rules_policy))
    core.observe_many(collect_pairs(10, seed=203, horizon=H, cfg=cfg_both, explore_frac=0.3, policy_fn=rules_policy))
    core.observe_many(collect_pairs(10, seed=204, horizon=H, cfg=cfg_both, explore_frac=0.3, policy_fn=rules_policy))
    core.observe_many(collect_pairs(10, seed=205, horizon=H, cfg=cfg_tom, explore_frac=0.3, policy_fn=rules_policy))
    return core.consolidate(wm_epochs=80)

if __name__ == "__main__":
    core = build_core()
    rec = train_canonical(core)
    torch.save({"transition": core.transition.state_dict(),
                "ranker": core.ranker.state_dict()},
               "data/canonical_core_cache.pt")
    print(f"cached; buffer {rec['buffer_size']} wm loss {rec['wm_final_loss']:.4f}")
