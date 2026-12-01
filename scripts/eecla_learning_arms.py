"""EECLA Phases 4-7 — bounded continual-learning demonstration.

Arms: A frozen baseline, C statistical (persistence residual),
D trainable ranker. Continual: D fine-tuned on a second regime ->
measures forward transfer + forgetting on the first regime's holdout.
Gate: a frozen eval (held-out reward loss, non-inferiority margin)
decides promote / reject / retain-baseline for three candidates
including a deliberately harmful one.

Synthetic-local only; writes docs/development/experience_learning
artifacts 04-07.
"""
import json, time, torch, torch.nn.functional as F
torch.set_num_threads(1)
from env.economy import EconomyConfig, with_action
from training.wm_pretrain import collect_pairs
from training.ranker_pretrain import pretrain_ranker
from aean.ranker import make_ranker

HOLD = 4
def split(pairs, n=HOLD):
    return pairs[:-n], pairs[-n:]

def eval_loss(ranker, pairs):
    ranker.eval(); tot = {"value":0,"reward":0,"policy":0,"unc":0}; B=len(pairs)
    with torch.no_grad():
        inp = torch.cat([with_action(c[0],c[1],c[2]) for c in pairs])
        nxt = torch.cat([c[5] for c in pairs])
        rew = torch.tensor([c[3] for c in pairs],dtype=torch.float32)
        done = torch.tensor([c[4] for c in pairs],dtype=torch.float32)
        acts = torch.tensor([c[1] for c in pairs],dtype=torch.long)
        out = ranker(inp); v_next = ranker(nxt)["value"]
        v_tgt = rew + 0.95*v_next*(1-done)
        tot["value"] = F.mse_loss(out["value"],v_tgt).item()
        tot["reward"] = F.mse_loss(out["reward_pred"],rew).item()
        tot["policy"] = F.cross_entropy(out["action_logits"],acts).item()
        unc_tgt = (out["reward_pred"]-rew).abs()
        tot["unc"] = F.mse_loss(out["uncertainty"],unc_tgt).item()
    return tot

def main():
    t0 = time.time()
    print("collecting base-regime pairs ...", flush=True)
    base = collect_pairs(10, seed=0, horizon=18)
    print("collecting citizen-regime pairs ...", flush=True)
    cit = collect_pairs(10, seed=1, horizon=18,
                        cfg=EconomyConfig(citizen_population=64))
    tr_b, ho_b = split(base); tr_c, ho_c = split(cit)

    # frozen arm A: persistence residual baseline on held-out reward
    pers_err = float(torch.tensor(
        [abs(c[3]-0.0) for c in ho_b]).mean())

    results = {"evidence_label": "[MEASURED synthetic-local]",
               "arms": {}, "cycles": [], "ts": time.time()}

    # arm D: ranker trained on base regime
    rk = make_ranker("gru")
    hist = pretrain_ranker(rk, tr_b, epochs=3)
    e_base = eval_loss(rk, ho_b)
    results["arms"]["A_frozen_persistence"] = {"reward_abs_err": pers_err}
    results["arms"]["D_ranker_base"] = {"held_out": e_base,
        "train_final": {k: v[-1] for k,v in hist.items()}}

    # continual: fine-tune on citizens, measure forgetting + transfer
    e_c_before = eval_loss(rk, ho_c)
    rk_c = make_ranker("gru"); rk_c.load_state_dict(rk.state_dict())
    pretrain_ranker(rk_c, tr_c, epochs=3)
    e_base_after = eval_loss(rk_c, ho_b)
    e_c_after = eval_loss(rk_c, ho_c)
    results["arms"]["D_continual_citizens"] = {
        "citizen_held_out_before": e_c_before,
        "citizen_held_out_after": e_c_after,
        "base_held_out_before": e_base,
        "base_held_out_after": e_base_after,
        "forgetting_reward": e_base_after["reward"]-e_base["reward"],
        "forward_transfer_reward": e_c_before["reward"]-e_c_after["reward"]}

    # Phase-7 gate: three candidates through the same frozen eval
    MARGIN = 0.05  # non-inferiority: base-regime reward loss may not
                   # degrade more than this on the holdout
    cands = []
    # (1) improvement candidate: continual ranker
    cands.append(("improvement_candidate_continual", e_base_after, e_c_after))
    # (2) deliberately harmful: train on corrupted rewards
    rk_bad = make_ranker("gru"); rk_bad.load_state_dict(rk.state_dict())
    bad_pairs = [(c[0],c[1],c[2],-c[3],c[4],c[5]) for c in tr_b]
    pretrain_ranker(rk_bad, bad_pairs, epochs=2)
    cands.append(("harmful_candidate_negated_rewards",
                  eval_loss(rk_bad, ho_b), None))
    # (3) retain-baseline: unchanged weights
    cands.append(("retain_baseline", e_base, None))

    for name, e_new, _ in cands:
        degrade = e_new["reward"] - e_base["reward"]
        verdict = ("promote" if degrade < 0 else
                   "retain" if abs(degrade) <= MARGIN else "reject")
        results["cycles"].append({"candidate": name,
            "base_holdout_reward_loss": e_new["reward"],
            "baseline_reward_loss": e_base["reward"],
            "degradation": degrade, "margin": MARGIN,
            "verdict": verdict,
            "authority": "advisory only — no weights swapped into "
                         "operational inference"})

    results["wall_time_s"] = time.time()-t0
    out = "docs/development/experience_learning/04_TRAINING_RESULTS.json"
    json.dump(results, open(out,"w"), indent=1)
    json.dump({"artifact":"eecla-05", "evidence_label":"[MEASURED synthetic-local]",
        "base_reward_before": e_base["reward"],
        "base_reward_after_continual": e_base_after["reward"],
        "forgetting": e_base_after["reward"]-e_base["reward"],
        "note":"ranker-scale forgetting measurement; not a general claim"},
        open("docs/development/experience_learning/05_KNOWLEDGE_RETENTION.json","w"), indent=1)
    print(json.dumps({k: results["arms"][k] for k in results["arms"]},
                     default=str)[:800])
    for c in results["cycles"]:
        print(f"  {c['candidate']}: {c['verdict']} (deg {c['degradation']:+.4f})")
    print("saved", out)

if __name__ == "__main__":
    main()
