"""AEAN staged training pipeline.

  Stage 0  language base   -- warm-start weights (or LM pretrain on a text
                            corpus through the tied head). At toy scale this
                            is identity init + optional token-prediction.
  Stage 1  world model     -- wm_pretrain.py on the trajectory corpus
  Stage 2  policy RL       -- loop.py on adversarially sampled economies
  Stage 3  advisor         -- agent->advisor distillation: the planner's
                            decisions+reports become SFT targets for the
                            language path
  Stage 4  refresh         -- continual loop: watch new trajectories for
                            distribution shift, retrain Stage 1 on breach

Each stage reads the previous stage's checkpoint; run_stage() is the only
entry point. Runs at toy scale end-to-end on CPU -- real runs change the
config and the corpus, not the pipeline.
"""

import json
import os
import time
from dataclasses import dataclass, field

import torch

from aean import AEANModel


@dataclass
class StageResult:
    stage: int
    name: str
    metrics: dict = field(default_factory=dict)
    checkpoint: str = ""


def save_ckpt(model, cfg, path: str, meta: dict | None = None):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    torch.save({"model": model.state_dict(),
                "cfg": cfg,
                "meta": meta or {},
                "ts": time.time()}, path)
    return path


def load_ckpt(path: str, model=None):
    d = torch.load(path, weights_only=False)
    if model is None:
        model = AEANModel(d["cfg"])
    model.load_state_dict(d["model"])
    return model, d.get("meta", {})


# ---------------- stage 0: language base ----------------

def stage0_language(model, corpus_path: str | None = None,
                    steps: int = 200, lr: float = 1e-3,
                    device: str = "cpu") -> dict:
    """LM pretraining through the tied head on a text corpus encoded by the
    ByteBPE tokenizer. Without a corpus this is just init -- the honest
    answer for the toy pipeline is a tiny synthetic text set."""
    from aean.tokenizer import ByteBPE
    model.to(device).train()
    texts = ["the founder raised the seed round at a high valuation",
             "runway is cash divided by monthly burn rate",
             "the competitor undercut our price in the smb segment",
             "churn killed the company before the series a",
             "we pivoted from consumer to enterprise sales",
             "hiring too fast burned the reserve in nine months",
             "product quality drove organic acquisition",
             "the board pushed for profitability over growth"]
    if corpus_path and os.path.exists(corpus_path):
        with open(corpus_path, encoding="utf-8") as f:
            texts = [l.strip() for l in f if l.strip()]
    tok = ByteBPE()
    tok.train(texts, target_vocab=min(model.cfg.vocab_size - 512, 400))
    seqs = [torch.tensor([tok.encode(t)], dtype=torch.long) for t in texts]
    seqs = [s for s in seqs if s.shape[1] > 4]
    if not seqs:
        return {"note": "no usable corpus; weights stay at init", "steps": 0}
    opt = torch.optim.AdamW(model.parameters(), lr=lr)
    loss_h = 0.0
    for step in range(steps):
        s = seqs[step % len(seqs)].to(device)
        if s.shape[1] >= model.cfg.max_seq_len:
            s = s[:, :model.cfg.max_seq_len]
        logits = model(s[:, :-1])["logits"]
        loss = torch.nn.functional.cross_entropy(
            logits.reshape(-1, logits.shape[-1]), s[:, 1:].reshape(-1))
        opt.zero_grad(); loss.backward(); opt.step()
        loss_h = loss.item()
    return {"lm_loss_final": round(loss_h, 3), "steps": steps,
            "tokenizer_vocab": tok.vocab_size}


# ---------------- stage 1: world model ----------------

def stage1_worldmodel(model, n_episodes: int = 60, epochs: int = 3,
                      device: str = "cpu") -> dict:
    from training.wm_pretrain import collect_pairs, pretrain_wm
    pairs = collect_pairs(n_episodes)
    res = pretrain_wm(model, pairs, epochs=epochs, device=device)
    res["pairs"] = len(pairs)
    return res


# ---------------- stage 2: policy RL ----------------

def stage2_policy(model, steps: int = 20, device: str = "cpu") -> dict:
    from training.loop import train_step, run_episode
    from env.economy import EconomyEnv, EconomyConfig
    from env.generation import AdversarialSampler
    from aean.optim import MuonClip, qk_clip
    model.to(device).train()
    sampler = AdversarialSampler()
    env = EconomyEnv(EconomyConfig(horizon_months=24,
                                   adversarial_sampler=sampler))
    opt = MuonClip(model.parameters(), lr=3e-4, adam_lr=3e-4)
    rets = []
    for _ in range(steps):
        loss, ret, gated, died = train_step(model, env, opt, device=device)
        sampler.record(env.spec.axes, died)
        rets.append(ret)
    return {"episodes": steps, "mean_return": sum(rets) / len(rets)}


# ---------------- stage 3: advisor distillation ----------------

def stage3_advisor(model, n_decisions: int = 16,
                   device: str = "cpu") -> dict:
    """Agent->advisor distillation: run the planner on fresh states, render
    advisor_report(), and SFT the language path to produce that report
    from the state encoding. Teaches the model to *explain* what the
    decision system concluded -- communication is distilled, not trusted."""
    from aean.planner import plan, advisor_report
    from aean.tokenizer import ByteBPE
    from env.economy import EconomyEnv, EconomyConfig
    from env.generation import sample_axes
    import random
    rng = random.Random(0)
    model.to(device)
    env = EconomyEnv(EconomyConfig(horizon_months=24, seed=777))
    pairs = []
    for _ in range(n_decisions):
        env.reset(axes=sample_axes(rng))
        for _ in range(rng.randint(0, 4)):
            env.step(rng.randint(0, 9), [0.2] * 4)
            if env.state.cash <= 0:
                env.reset(axes=sample_axes(rng))
        model.eval()
        pr = plan(model, env, horizon=4)
        report = advisor_report(pr, env)
        pairs.append((env.obs_tokens(), report))
    tok = ByteBPE()
    tok.train([r for _, r in pairs], target_vocab=400)
    model.train()
    opt = torch.optim.AdamW(model.parameters(), lr=1e-3)
    loss_h = 0.0
    for obs, report in pairs * 2:                    # 2 passes
        ids = torch.tensor([tok.encode(report)], dtype=torch.long,
                           device=device)[:, :model.cfg.max_seq_len]
        if ids.shape[1] < 5:
            continue
        logits = model(ids[:, :-1], state=env.obs_state().to(device)
                       )["logits"]
        loss = torch.nn.functional.cross_entropy(
            logits.reshape(-1, logits.shape[-1]), ids[:, 1:].reshape(-1))
        opt.zero_grad(); loss.backward(); opt.step()
        loss_h = loss.item()
    return {"decisions_distilled": n_decisions,
            "report_loss_final": round(loss_h, 3)}


# ---------------- stage 4: refresh / shift detection ----------------

def stage4_refresh(model, corpus_path: str, baseline_loss: float,
                   shift_threshold: float = 1.5,
                   device: str = "cpu") -> dict:
    """Continual refresh: score new trajectories under the current world
    model; if mean next-state loss exceeds baseline_loss * threshold the
    distribution has drifted -> retrain Stage 1 on the new data."""
    import torch.nn.functional as F
    from training.wm_pretrain import pairs_from_trajectories, pretrain_wm
    from env.economy import with_action, N_STATE_FIELDS, BINS_PER_FIELD
    if not os.path.exists(corpus_path):
        return {"shift": False, "note": "no corpus file; nothing to score"}
    pairs = pairs_from_trajectories(corpus_path)
    if not pairs:
        return {"shift": False, "note": "empty corpus"}
    model.to(device).eval()
    tot = 0.0
    with torch.no_grad():
        for pair in pairs:
            obs, a, p, r, done, tgt = pair[:6]
            out = model(with_action(obs.to(device), a, p))
            tgt_bins = tgt.to(device) - torch.arange(
                N_STATE_FIELDS, device=device) * BINS_PER_FIELD
            ce = F.cross_entropy(
                out["wm_logits"].reshape(-1, out["wm_logits"].shape[-1]),
                tgt_bins.reshape(-1), reduction="none").reshape(
                    1, N_STATE_FIELDS)
            # score only fields that were actually observed -- a
            # placeholder field must not count as drift signal
            if len(pair) > 7:
                m = torch.tensor(pair[7], dtype=torch.bool,
                                 device=device)
                tot += ce[0][m].mean().item()
            else:
                tot += ce.mean().item()
    new_loss = tot / len(pairs)
    shift = new_loss > baseline_loss * shift_threshold
    res = {"wm_loss_on_new_data": round(new_loss, 3),
           "baseline": baseline_loss, "shift": shift}
    if shift:
        res["retrained"] = pretrain_wm(model, pairs, epochs=2,
                                     device=device)["wm_loss_history"][-1]
    return res


# ---------------- orchestrator ----------------

STAGES = {0: ("language_base", stage0_language),
          1: ("world_model", stage1_worldmodel),
          2: ("policy_rl", stage2_policy),
          3: ("advisor_distill", stage3_advisor)}


def run_stage(stage: int, ckpt_dir: str = "ckpts", cfg=None,
              device: str = "cpu", **kw) -> StageResult:
    """Run one stage, checkpoint in -> checkpoint out."""
    from aean import aean_tiny
    cfg = cfg or aean_tiny()
    os.makedirs(ckpt_dir, exist_ok=True)
    prev = os.path.join(ckpt_dir, f"stage{stage - 1}.pt")
    model = AEANModel(cfg)
    if os.path.exists(prev):
        model, _ = load_ckpt(prev, model)
    if stage == 4:
        m = stage4_refresh(model, kw.get("corpus_path", "traces.jsonl"),
                           kw.get("baseline_loss", 0.5), device=device)
    else:
        name, fn = STAGES[stage]
        m = fn(model, device=device, **{k: v for k, v in kw.items()
                                        if k in fn.__code__.co_varnames})
    path = save_ckpt(model, cfg, os.path.join(ckpt_dir, f"stage{stage}.pt"),
                     meta={"stage": stage, "metrics": m})
    name = STAGES[stage][0] if stage in STAGES else "refresh"
    return StageResult(stage, name, m, path)


if __name__ == "__main__":
    for s in range(5):
        r = run_stage(s) if s != 4 else run_stage(
            4, corpus_path="traces.jsonl", baseline_loss=0.5)
        print(f"stage {s} [{r.name}]: {json.dumps(r.metrics)[:200]}")
