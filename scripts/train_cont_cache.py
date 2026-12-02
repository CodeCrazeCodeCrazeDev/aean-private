"""Train the CONTINUOUS canonical K3Loop core (RankerCont + continuous
transition, fullbal recipe) and cache weights. Single variable vs the
token canonical stack: substrate precision."""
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
OBSF = staticmethod(lambda env: env.obs_features())

def build_cont_core():
    rk = make_ranker("cont")
    pretrain_ranker(rk, collect_pairs(8, seed=0, horizon=H,
                                      obs_fn=lambda env: env.obs_features()),
                    epochs=3)
    core = UnifiedCognitiveCore(rk)
    core.continuous = True
    core.transition = K3LoopTransition(19, 11, h=256, n_experts=3,
                                       loop_passes=2, hist_k=5)
    return core

def train_cont(core):
    obsf = lambda env: env.obs_features()
    core.observe_many(collect_pairs_mixed(15, seed=11, horizon=H, explore_frac=0.8, obs_fn=obsf))
    cfg_cit = EconomyConfig(citizen_population=64)
    cfg_tom = EconomyConfig(tom_competitors=True)
    cfg_both = EconomyConfig(tom_competitors=True, citizen_population=64)
    core.observe_many(collect_pairs(10, seed=101, horizon=H, cfg=cfg_cit, explore_frac=0.8, obs_fn=obsf))
    core.observe_many(collect_pairs(10, seed=102, horizon=H, cfg=cfg_cit, explore_frac=0.8, obs_fn=obsf))
    core.observe_many(collect_pairs(10, seed=104, horizon=H, cfg=cfg_tom, explore_frac=0.8, obs_fn=obsf))
    core.observe_many(collect_pairs(10, seed=201, horizon=H, cfg=cfg_cit, explore_frac=0.3, policy_fn=rules_policy, obs_fn=obsf))
    core.observe_many(collect_pairs(10, seed=202, horizon=H, cfg=cfg_cit, explore_frac=0.3, policy_fn=rules_policy, obs_fn=obsf))
    core.observe_many(collect_pairs(10, seed=203, horizon=H, cfg=cfg_both, explore_frac=0.3, policy_fn=rules_policy, obs_fn=obsf))
    core.observe_many(collect_pairs(10, seed=204, horizon=H, cfg=cfg_both, explore_frac=0.3, policy_fn=rules_policy, obs_fn=obsf))
    core.observe_many(collect_pairs(10, seed=205, horizon=H, cfg=cfg_tom, explore_frac=0.3, policy_fn=rules_policy, obs_fn=obsf))
    return core.consolidate(wm_epochs=80)

if __name__ == "__main__":
    core = build_cont_core()
    rec = train_cont(core)
    torch.save({"transition": core.transition.state_dict(),
                "ranker": core.ranker.state_dict()},
               "data/cont_core_cache.pt")
    print(f"cached; buffer {rec['buffer_size']} wm loss {rec['wm_final_loss']:.5f}")
