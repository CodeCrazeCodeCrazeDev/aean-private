"""Vectorized rollout collection: N economy instances stepped in parallel
against a batched model forward. This is the RL throughput path -- env
steps are cheap Python, the model forward is the bottleneck, so batching
obs across envs is where the speedup lives."""

import torch

from env.economy import EconomyEnv, EconomyConfig, with_action
from env.generation import AdversarialSampler


class VectorizedRunner:
    def __init__(self, model, n_envs: int, horizon: int = 24,
                 adversarial: bool = True, seed: int = 0,
                 device: str = "cpu"):
        self.model = model
        self.device = device
        self.horizon = horizon
        self.sampler = AdversarialSampler() if adversarial else None
        self.envs = [EconomyEnv(EconomyConfig(horizon_months=horizon,
                                              seed=seed + i,
                                              adversarial_sampler=self.sampler))
                     for i in range(n_envs)]
        for e in self.envs:
            e.reset()
        self.done = [False] * n_envs

    @torch.no_grad()
    def step_all(self) -> list:
        """One batched forward -> one env step per live env."""
        live = [i for i, d in enumerate(self.done) if not d]
        if not live:
            return []
        obs = torch.cat([self.envs[i].obs_tokens() for i in live],
                        dim=0).to(self.device)
        out = self.model(obs)
        acts = out["action_logits"].argmax(-1)
        params = out["action_params"]
        events = []
        for j, i in enumerate(live):
            env = self.envs[i]
            a = acts[j].item()
            _, r, done, info = env.step(a, params[j, a].tolist())
            self.done[i] = done
            events.append({"env": i, "action": a, "reward": r,
                           "done": done, "info": info})
        return events

    def run(self):
        all_events = []
        for _ in range(self.horizon):
            all_events.extend(self.step_all())
            if all(self.done):
                break
        outcomes = [{"months": e.state.month, "cash": e.state.cash,
                     "died": e.state.cash <= 0,
                     "axes": vars(e.spec.axes)} for e in self.envs]
        if self.sampler:
            for o in outcomes:
                self.sampler.record(
                    __import__("env.generation", fromlist=["SectorAxes"])
                    .SectorAxes(**o["axes"]), o["died"])
        return all_events, outcomes
