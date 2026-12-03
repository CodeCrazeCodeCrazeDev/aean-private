"""Task-2 verification battery: minimal controlled training correctness.
Checks 1-7 from the integrity-recovery directive. Isolated, bounded."""
import sys, json, copy
import torch
torch.set_num_threads(1)
sys.path.insert(0, ".")

def main():
    from env.economy import EconomyEnv, EconomyConfig
    from eval.baselines import draw_axes
    out = {}
    core = torch.load("data/ens_core_6003.pt", weights_only=False)
    core.distributional_imagination = True

    # CHECK 1: fresh transitions enter the experience buffer (fixed harness path)
    pre_n = len(list(core.buffer))
    env = EconomyEnv(EconomyConfig(seed=2000 + 311))
    axes = draw_axes(1, 100 + 311)
    env.reset(axes=axes[0])
    executed_vs_proposed = {"gated": 0, "total": 0}
    for _ in range(6):
        act = core.decide(env, n_sims=8, depth=2)
        a, p = act if isinstance(act, tuple) else (act, [])
        obs_t = env.obs_features()
        _, r, done, info = env.step(a, list(p))
        ea, ep = (10, [0.0]*4) if info.get("gated") else (a, list(p))
        if info.get("gated"):
            executed_vs_proposed["gated"] += 1
        executed_vs_proposed["total"] += 1
        core.observe((obs_t, int(ea), list(ep), r, done, env.obs_features()))
        if done:
            break
    post_n = len(list(core.buffer))
    out["check1_fresh_transitions_enter"] = {"before": pre_n, "after": post_n,
        "pass": post_n > pre_n, "executed_action_provenance": executed_vs_proposed}

    # CHECK 2-6: training consumes dataset, finite loss/grads, intended params
    # receive grads and change, optimizer steps execute
    pairs = list(core.buffer)[-200:]
    transition = core.transition
    # freeze trunk (HEADS scenario)
    for name in ["encoder", "proj_in", "loop_block", "pass_emb", "loop_block_citizen"]:
        mod = getattr(transition, name, None)
        if mod is not None:
            for pp in mod.parameters():
                pp.requires_grad = False
    trainable = [n for n, p in transition.named_parameters() if p.requires_grad]
    frozen = [n for n, p in transition.named_parameters() if not p.requires_grad]
    pre_tensors = {n: p.detach().clone() for n, p in transition.named_parameters()}
    # manual one-step training probe replicating train_pairs internals
    hists = transition._reconstruct_histories(pairs) if transition.hist_dim else [None]*len(pairs)
    X = torch.stack([transition._input(o, a, p, hists[i]) for i, (o, a, p, r, d, nx) in enumerate(pairs)])
    Y = torch.stack([transition._bins(nx) - transition._bins(o) for o, a, p, r, d, nx in pairs])
    opt = torch.optim.AdamW(transition.parameters(), lr=1e-3)
    pred = transition(X)
    err = pred - Y
    mean, logvar = transition._mean_var(X)
    nll = 0.5 * (err / torch.exp(logvar) + logvar)
    loss = nll.mean()
    opt.zero_grad()
    loss.backward()
    grad_stats = {}
    for n, p in transition.named_parameters():
        g = p.grad
        grad_stats[n] = None if g is None else {"finite": bool(torch.isfinite(g).all()), "norm": float(g.norm())}
    opt.step()
    post_tensors = {n: p.detach().clone() for n, p in transition.named_parameters()}
    changed_trainable = [n for n in trainable if not torch.equal(pre_tensors[n], post_tensors[n])]
    changed_frozen = [n for n in frozen if not torch.equal(pre_tensors[n], post_tensors[n])]
    out["check2_loss_finite"] = {"loss": float(loss), "pass": bool(torch.isfinite(loss))}
    out["check3_grads_finite_trainable"] = {
        "n_trainable": len(trainable),
        "n_with_finite_nonzero_grad": sum(1 for n in trainable if grad_stats[n] and grad_stats[n]["finite"] and grad_stats[n]["norm"] > 0),
        "trainable_param_names": trainable}
    out["check4_frozen_get_no_grad"] = {
        "n_frozen": len(frozen),
        "n_frozen_with_grad": sum(1 for n in frozen if grad_stats[n] is not None and grad_stats[n]["norm"] > 0)}
    out["check5_trainable_tensors_changed"] = {"changed": len(changed_trainable), "of": len(trainable),
        "unchanged_trainable": [n for n in trainable if n not in changed_trainable][:8]}
    out["check6_frozen_tensors_unchanged"] = {"changed_frozen": changed_frozen, "pass": len(changed_frozen) == 0}
    out["check7_optimizer_step_executed"] = {"pass": len(changed_trainable) > 0}
    json.dump(out, open("data/training_correctness_battery.json", "w"), indent=1)
    for k, v in out.items():
        print(k, json.dumps(v)[:150], flush=True)

if __name__ == "__main__":
    main()
