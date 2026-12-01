"""Continual neural learning — the decision-quality test.

Phase 1: ranker trained on base-regime experience.
Phase 2: NEW experience arrives (citizens regime) -> heads-only
         continual update (the mechanism that previously showed
         transfer without forgetting).
Measure survival with puct_ranker in citizens (adaptation) and base
(retention), vs the frozen pre-update ranker and rules. Positive
continual learning = post-update survival improves in the new regime
without regressing the old one, on paired worlds.
"""
import json, time, torch
torch.set_num_threads(1)
from env.economy import EconomyConfig
from eval.baselines import (draw_axes, evaluate_policy, rules_policy,
                            puct_ranker)
from belief import PersistTransition
from training.wm_pretrain import collect_pairs
from training.ranker_pretrain import pretrain_ranker
from aean.ranker import make_ranker

def collect(n, seed0, cfg=None):
    eps = []
    for i in range(n):
        eps.extend(collect_pairs(1, seed=seed0 * 1000 + i,
                                 horizon=18, cfg=cfg))
    return eps

def main():
    t0 = time.time()
    print("collecting base + citizen experience ...", flush=True)
    base_pairs = collect(8, 0)
    cit_pairs = collect(8, 1, cfg=EconomyConfig(citizen_population=64))

    axes = draw_axes(2, 42)
    cfg_cit = EconomyConfig(citizen_population=64)
    cfg_base = EconomyConfig()
    persist = PersistTransition()

    rk = make_ranker("gru")
    pretrain_ranker(rk, base_pairs, epochs=3)
    pol_frozen = puct_ranker(rk, persist, n_sims=8, depth=2)
    res = {"evidence_label": "[MEASURED synthetic-local]", "arms": {}}

    def evalp(pol, cfg, tag):
        r = evaluate_policy(tag, pol, axes, cfg, 12, seed_base=5000)
        return {"survival": r.survival_rate, "return": r.mean_return,
                "deaths": r.deaths}

    print("evaluating frozen ranker ...", flush=True)
    res["arms"]["frozen_in_citizens"] = evalp(pol_frozen, cfg_cit, "frz-c")
    res["arms"]["frozen_in_base"] = evalp(pol_frozen, cfg_base, "frz-b")
    res["arms"]["rules_in_citizens"] = evalp(rules_policy, cfg_cit, "rul-c")
    res["arms"]["rules_in_base"] = evalp(rules_policy, cfg_base, "rul-b")

    print("continual heads-only update on citizen experience ...", flush=True)
    named = dict(rk.named_parameters())
    heads = tuple(k for k in named if any(
        s in k for s in ("value", "reward", "pol", "unc", "head")))
    for k in named:
        named[k].requires_grad_(k in heads)
    pretrain_ranker(rk, cit_pairs, epochs=3)
    pol_cont = puct_ranker(rk, persist, n_sims=8, depth=2)
    res["arms"]["continual_in_citizens"] = evalp(pol_cont, cfg_cit, "cnt-c")
    res["arms"]["continual_in_base"] = evalp(pol_cont, cfg_base, "cnt-b")

    fz, ct = res["arms"]["frozen_in_citizens"]["survival"], \
        res["arms"]["continual_in_citizens"]["survival"]
    fb, cb = res["arms"]["frozen_in_base"]["survival"], \
        res["arms"]["continual_in_base"]["survival"]
    res["verdict"] = {
        "adaptation_gain": ct - fz,
        "retention_delta": cb - fb,
        "positive_continual_learning":
            ct > fz and cb >= fb - 0.10,
        "note": "positive requires improvement in new regime without "
                ">0.10 regression in old regime, paired worlds, 2ep"}
    res["wall_time_s"] = time.time() - t0
    json.dump(res, open("data/continual_decision_eval_v1.json", "w"),
              indent=1)
    print(json.dumps(res["verdict"]))
    print(json.dumps({k: v["survival"] for k, v in res["arms"].items()}))

if __name__ == "__main__":
    main()
