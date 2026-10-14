"""End-to-end smoke test for the v2 environment + model:
forward pass, act(), multi-agent rollout, survival gate, counterfactual
replay, adversarial sampling, and 3B param accounting (meta device)."""

import torch

from aean import AEANModel, aean_tiny, aean_3b, param_count
from env.economy import EconomyEnv, EconomyConfig
from env.generation import SectorAxes, AdversarialSampler
from env.trace import TraceLogger, counterfactual_replay, action_grid


def main():
    torch.manual_seed(0)

    # ---- tiny model ----
    cfg = aean_tiny()
    model = AEANModel(cfg)
    print(f"[tiny] params: {param_count(model)/1e6:.1f}M  "
          f"layers={cfg.n_layers}  experts={cfg.n_experts}/top-{cfg.top_k}")

    obs = torch.randint(0, cfg.vocab_size, (1, 32))
    out = model(obs)
    print(f"[tiny] forward ok  logits {tuple(out['logits'].shape)}  "
          f"actions {tuple(out['action_logits'].shape)}")
    d = model.act(obs)
    print(f"[tiny] act() -> {d['action']}  value {d['value']:.3f}  "
          f"regret {d['regret']:.3f}")

    # ---- v2 multi-agent episode ----
    env = EconomyEnv(EconomyConfig(horizon_months=24, seed=1))
    env.reset(axes=SectorAxes(capital_intensity=0.6, cycle_time=0.4,
                              regulatory_load=0.3, network_effects=0.5))
    print(f"[env] spec: {env.spec.competitor_count} competitors, "
          f"{len(env.segments)} segments, delay={env.spec.feedback_delay}mo")
    snap = env.snapshot()

    total_r, gated_n = 0.0, 0
    for step in range(24):
        o = model(env.obs_tokens())
        a = o["action_logits"].argmax(-1).item()
        _, r, done, info = env.step(a, o["action_params"][0, a].tolist())
        total_r += r
        gated_n += int(info["gated"])
        if done:
            print(f"[env] ended month {env.state.month}  "
                  f"death={info['death']}  val={info['valuation']:.3f}")
            break
    print(f"[env] rollout ok  reward={total_r:.3f}  gated_actions={gated_n}  "
          f"cash={env.state.cash:.3f}  regime={info['regime']}")

    # ---- counterfactual replay from the episode start ----
    results = []
    for a, p in action_grid(env):
        br = counterfactual_replay(env, snap, a, p, horizon=12)
        results.append(br)
    results.sort(key=lambda r: r.end_value, reverse=True)
    print("[cf] 12-month counterfactual replay, best/worst openings:")
    for br in results[:2] + results[-2:]:
        print(f"     action={br.action} end_val={br.end_value:.3f} "
              f"died={br.died} ({br.death})")

    # ---- adversarial sampler ----
    sampler = AdversarialSampler()
    import random as _r
    rng = _r.Random(0)
    for _ in range(20):
        axes = sampler.sample(rng)
        sampler.record(axes, died=rng.random() < axes.capital_intensity)
    hardest = sampler.sample(rng)
    print(f"[adv] sampler steers toward high-failure axes: "
          f"capital_intensity={hardest.capital_intensity:.2f} "
          f"(should skew high after biased history)")

    # ---- trace logging ----
    logger = TraceLogger()
    env.reset()
    env.step(10, [0.0] * 4)
    ep = logger.log_episode(env)
    print(f"[trace] logged episode: {len(ep['steps'])} steps, "
          f"hidden keys {sorted(ep['hidden'].keys())}")

    # ---- planner: search over futures + advisor-mode render ----
    from aean.planner import plan, advisor_report
    env.reset()
    for _ in range(3):
        env.step(10, [0.0] * 4)
    pr = plan(model, env, horizon=6)
    print(f"[plan] chose action {pr.action_idx}  "
          f"score {max(pr.scores):.3f}  escalate={pr.escalate}")
    print("[advisor]")
    for line in advisor_report(pr, env).split("\n"):
        print(f"   {line}")

    # ---- citizen-populated economy: emergent demand ----
    env2 = EconomyEnv(EconomyConfig(horizon_months=12, seed=7,
                                    citizen_population=40))
    env2.reset()
    for _ in range(4):
        env2.step(10, [0.0] * 4)
    cev = env2.trace[-1].get("citizen_events", [])
    print(f"[citizens] pop={len(env2.population.citizens)}  "
          f"customers={[round(c,2) for c in env2.customers]}  "
          f"events={[e['event'] for e in cev[:4]]}")

    # ---- sandbox: simulate futures before committing ----
    from aean.sandbox import sandbox_decide, render_certificate
    obs = env2.obs_tokens()
    cert = sandbox_decide(model, obs, candidates=[(5, [0.4]*4),
                                                (1, [0.2]*4),
                                                (10, [0.0]*4)],
                          n_futures=4, steps=4, seed=0)
    print("[sandbox]")
    for line in render_certificate(cert).split("\n"):
        print(f"   {line}")

    # ---- synthetic historical corpus ----
    from env.trajectories import generate_history, load_trajectories
    n = generate_history("scripts/_hist.jsonl", n_episodes=4, seed=0)
    eps = load_trajectories("scripts/_hist.jsonl")
    print(f"[corpus] wrote+loaded {len(eps)} trajectories, "
          f"{sum(len(e['steps']) for e in eps)} total steps")
    import os; os.remove("scripts/_hist.jsonl")

    # ---- world-model system: the full loop in one step ----
    from aean.worldsystem import WorldSystem
    from aean.causal import counterfactual
    from aean.worldstate import WorldState
    sysm = WorldSystem(model)
    rep = sysm.step(env2, candidates=[(10, [0.0]*4), (1, [0.2]*4)],
                    commit_execute=False,
                    sandbox_kw=dict(n_futures=2, steps=3))
    print(f"[worldsystem] month {rep['month']}  "
          f"commit={rep['certificate'].commit}  "
          f"epistemic={rep['epistemic']:.3f} aleatoric={rep['aleatoric']:.3f}  "
          f"stakes={rep['certificate'].stakes:.2f}")
    # counterfactual: what if price had been forced to 1.0?
    cf = counterfactual(model, WorldState.from_env(env2),
                        {"price": 1.0}, horizon=3, n_futures=3, seed=0)
    print(f"[counterfactual] do(price=1.0) -> sim mean value "
          f"{cf['mean_value']:.3f}  p_death {cf['p_death']:.2f}  "
          f"affects: {cf['affected_fields'][:4]}")
    from aean.active import observation_candidates
    ranked = observation_candidates(model, obs,
                                    [(a, [0.2]*4) for a in (0, 1, 6, 10)])
    print(f"[active] most informative probe: action "
          f"{ranked[0]['action_idx']} "
          f"(info {ranked[0]['info_gain']:.3f} / cost "
          f"{ranked[0]['cost']})")

    # ---- full 3B config: parameter accounting on meta device ----
    cfg3 = aean_3b()
    with torch.device("meta"):
        big = AEANModel(cfg3)
    total = param_count(big)
    expert_total = sum(param_count(b.mlp.experts) for b in big.blocks if b.is_moe)
    active = total - expert_total + (expert_total * cfg3.top_k / cfg3.n_experts)
    print(f"[3B config] total {total/1e9:.2f}B  active/token ~{active/1e9:.2f}B")


if __name__ == "__main__":
    main()
