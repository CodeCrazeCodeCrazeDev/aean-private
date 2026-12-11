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
import math
import os
import time
from dataclasses import dataclass, field

import torch

from aean import AEANModel
from aean.model import build_model


@dataclass
class StageResult:
    stage: int
    name: str
    metrics: dict = field(default_factory=dict)
    checkpoint: str = ""


def save_ckpt(model, cfg, path: str, meta: dict | None = None,
              tokenizer=None, hf_tokenizer_id: str | None = None):
    """Save weights + a PRIMITIVE config dict (vars(cfg)) so the file stays
    loadable under weights_only=True. The AEANConfig object itself is
    never pickled -- older checkpoints that embed it load through the
    allowlisted / allow_untrusted paths in load_ckpt(). A ByteBPE passed
    as `tokenizer` is serialized into meta so the checkpoint carries the
    vocabulary its token ids mean. For HF-backbone checkpoints pass
    `hf_tokenizer_id` (e.g. 'nanbeige4_1') instead -- the checkpoint then
    references the local snapshot's tokenizer rather than embedding it."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    meta = dict(meta or {})
    from aean.nanbeige import HFTokenizerAdapter
    if isinstance(tokenizer, HFTokenizerAdapter) and hf_tokenizer_id is None:
        hf_tokenizer_id = tokenizer.fingerprint()
    if hf_tokenizer_id is not None:
        meta["hf_tokenizer_id"] = hf_tokenizer_id
    elif tokenizer is not None:
        meta["tokenizer"] = tokenizer.to_dict()
        meta["tokenizer_sha256"] = tokenizer.fingerprint()
    torch.save({"model": model.state_dict(),
                "cfg": vars(cfg),
                "meta": meta,
                "ts": time.time()}, path)
    return path


def tokenizer_from_meta(meta: dict):
    """Rebuild the tokenizer a checkpoint references: an embedded ByteBPE,
    an HF tokenizer loaded from the local snapshot (never downloaded),
    or None."""
    from aean.tokenizer import ByteBPE
    d = (meta or {}).get("tokenizer")
    if d:
        return ByteBPE.from_dict(d)
    hid = (meta or {}).get("hf_tokenizer_id")
    if hid is not None:
        from aean.hf_route import ROUTES, load_pipeline_tokenizer_for
        if hid in ROUTES:
            return load_pipeline_tokenizer_for(hid)
    return None


def load_ckpt(path: str, model=None, allow_untrusted: bool = False):
    """Load a pipeline checkpoint. New files are plain tensors + config
    primitives and load under weights_only=True. Legacy files embed the
    AEANConfig object: they load via torch's allowlisted-safe-globals
    path (the class is ours and does nothing but hold fields). Anything
    beyond that needs allow_untrusted=True -- which runs unrestricted
    pickle and must only be used for files you produced and trust."""
    import pickle
    from aean.config import AEANConfig
    from aean.weights import trusted_torch_load
    try:
        d = trusted_torch_load(path)
    except pickle.UnpicklingError:
        try:
            with torch.serialization.safe_globals([AEANConfig]):
                d = torch.load(path, weights_only=True)
        except (pickle.UnpicklingError, AttributeError):
            if not allow_untrusted:
                raise RuntimeError(
                    f"{path} contains objects outside the safe "
                    "weights_only format; rerun with allow_untrusted=True "
                    "only if this checkpoint is one you produced and trust")
            d = torch.load(path, weights_only=False)
    cfg = d["cfg"]
    if not isinstance(cfg, AEANConfig):
        cfg = AEANConfig(**cfg)
    if model is None:
        model = build_model(cfg)
    model.load_state_dict(d["model"])
    return model, d.get("meta", {})


def load_any_checkpoint(path: str, model=None, allow_untrusted: bool = False):
    """Return (model, meta) for EITHER checkpoint layout in this repo:

      - aean.weights format: {"cfg": dict, "state": ..., "meta": ...}
      - training.pipeline format: {"cfg": dict|AEANConfig, "model": ...,
        "meta": ...}

    Detection is by key on a weights-only load; pipeline-format files
    that still embed the AEANConfig object are routed through
    load_ckpt's allowlisted path. Anything else raises."""
    import pickle
    from aean.weights import trusted_torch_load, load_checkpoint
    try:
        d = trusted_torch_load(path)
    except pickle.UnpicklingError:
        return load_ckpt(path, model, allow_untrusted)
    if "state" in d:
        return load_checkpoint(path, model,
                               allow_untrusted=allow_untrusted)
    if "model" in d:
        return load_ckpt(path, model, allow_untrusted)
    raise ValueError(f"{path}: unrecognized checkpoint layout "
                     f"(keys: {sorted(d)})")


# ---------------- stage 0: language base ----------------

def stage0_language(model, corpus_path: str | None = None,
                    steps: int = 200, lr: float = 1e-3,
                    device: str = "cpu", tokenizer=None,
                    corpus_manifest=None) -> dict:
    """LM pretraining through the tied head on a text corpus encoded by the
    ByteBPE tokenizer. Without a corpus this is just init -- the honest
    answer for the toy pipeline is a tiny synthetic text set.

    tokenizer: an existing ByteBPE continues the vocabulary so later
    stages/decode share id meanings; None trains a fresh one on this
    corpus. External text requires a current hash-bound corpus_manifest;
    a missing file never silently selects the built-in corpus. The tokenizer
    actually used and the admission receipt are returned with the metrics.
    Data review is not a grant of training execution authority."""
    from aean.tokenizer import ByteBPE
    if type(steps) is not int or steps<0:
        raise ValueError('steps must be a nonnegative integer')
    texts = ["the founder raised the seed round at a high valuation",
             "runway is cash divided by monthly burn rate",
             "the competitor undercut our price in the smb segment",
             "churn killed the company before the series a",
             "we pivoted from consumer to enterprise sales",
             "hiring too fast burned the reserve in nine months",
             "product quality drove organic acquisition",
             "the board pushed for profitability over growth"]
    admission=None
    if corpus_path is not None or corpus_manifest is not None:
        from training.corpus_gate import load_reviewed_corpus
        admitted,admission=load_reviewed_corpus(corpus_manifest,purpose='language',only_path=corpus_path)
        texts=[line.strip() for text in admitted for line in text.splitlines() if line.strip()]
        admission['applied_transformations']=['split nonempty lines; strip outer whitespace', 'tokenize and truncate to model context']
    model.to(device).train()
    tok = tokenizer
    if tok is None:
        from aean.hf_route import is_hf_backbone, \
            load_pipeline_tokenizer_for
        if is_hf_backbone(model.cfg):
            tok = load_pipeline_tokenizer_for(model.cfg)
        else:
            tok = ByteBPE()
            tok.train(texts, target_vocab=min(model.cfg.vocab_size - 512, 400))
    seqs = [torch.tensor([tok.encode(t)], dtype=torch.long) for t in texts]
    seqs = [s for s in seqs if s.shape[1] > 4]
    if not seqs:
        return {"note": "no usable corpus; weights unchanged",
                "steps": 0, "_tokenizer": tok, 'data_admission':admission}
    opt = torch.optim.AdamW(model.parameters(), lr=lr) if steps else None
    loss_h = None
    for step in range(steps):
        s = seqs[step % len(seqs)].to(device)
        if s.shape[1] >= model.cfg.max_seq_len:
            s = s[:, :model.cfg.max_seq_len]
        logits = model(s[:, :-1])["logits"]
        loss = torch.nn.functional.cross_entropy(
            logits.reshape(-1, logits.shape[-1]), s[:, 1:].reshape(-1))
        opt.zero_grad(); loss.backward(); opt.step()
        loss_h = loss.item()
    return {"lm_loss_final": round(loss_h, 3) if loss_h is not None else None, "steps": steps,
            "tokenizer_vocab": tok.vocab_size, "_tokenizer": tok,
            'data_admission':admission, 'data_basis':'reviewed_local_text' if admission else 'built_in_synthetic'}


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
                   device: str = "cpu", tokenizer=None,
                   pairs=None, corpus_manifest=None) -> dict:
    """Distill independently reviewed reports paired to their own states.

    A current advisor manifest is mandatory. Optional in-memory pairs must
    exactly match its admitted snapshot; model-generated reports cannot approve
    themselves. Data eligibility never grants training execution authority.
    """
    from aean.tokenizer import ByteBPE
    from training.structured_gate import load_reviewed_records,recheck_review,flat_state
    records,admission=load_reviewed_records(corpus_manifest,purpose='advisor')
    expected=[r['content'] for r in records]
    if pairs is not None and [dict(state=flat_state(s),report=r) for s,r in pairs]!=expected:
        raise PermissionError('in-memory advisor pairs differ from the reviewed snapshot')
    pairs=[(torch.tensor(r['state'],dtype=torch.float32).reshape(1,1,19),r['report']) for r in expected]
    n_decisions=len(pairs)
    model.to(device)
    tok = tokenizer
    if tok is None:
        from aean.hf_route import is_hf_backbone, \
            load_pipeline_tokenizer_for
        if is_hf_backbone(model.cfg):
            tok = load_pipeline_tokenizer_for(model.cfg)
        else:
            tok = ByteBPE()
            tok.train([r for _, r in pairs], target_vocab=400)
    model.train()
    opt = torch.optim.AdamW(model.parameters(), lr=1e-3)
    loss_h = 0.0
    start = torch.zeros(1, 1, dtype=torch.long, device=device)
    from aean.hf_route import is_hf_backbone
    for state, report in pairs * 2:                # 2 passes
        recheck_review(corpus_manifest,purpose='advisor',receipt=admission)
        ids = torch.tensor([tok.encode(report)], dtype=torch.long,
                           device=device)[:, :model.cfg.max_seq_len]
        hf_route = is_hf_backbone(model.cfg)
        # the <5 floor is ByteBPE-calibrated; under a large HF BPE whole
        # words merge, and the state prefix supplies the missing context
        if ids.shape[1] < (1 if hf_route else 5):
            continue
        if hf_route:
            # HF route: no BackboneCache/state= prefill — condition on a
            # text-rendered state prefix instead; only report positions
            # enter the loss. Same contract: every report token is
            # conditioned on the state it explains.
            prefix = ("[obs] " + " ".join(
                f"{v:.4g}" for v in state.reshape(-1).tolist()) + "\n")
            pre = torch.tensor([tok.encode(prefix)], dtype=torch.long,
                               device=device)
            full = torch.cat([pre, ids], dim=1)
            full = full[:, :model.cfg.max_seq_len]
            if full.shape[1] <= pre.shape[1] + 1:
                continue
            logits = model(full[:, :-1])["logits"]
            k = pre.shape[1] - 1
            loss = torch.nn.functional.cross_entropy(
                logits[:, k:].reshape(-1, logits.shape[-1]),
                full[:, 1:][:, k:].reshape(-1))
        else:
            # generation layout is [prompt][state] -> continuation: state
            # occupies the LAST prefill positions, so text fed alongside it
            # (forward's state=) can never attend to it. Prefill
            # [start][state] into the cache, then teacher-force the report
            # as the continuation -- every report token is conditioned on
            # the state it explains. Token 0 is byte-level: identical id
            # under any ByteBPE vocabulary.
            cache = model.new_cache(1, device)
            model(start, state=state.to(device), cache=cache,
                  use_cache=True)
            logits = model(ids[:, :-1], cache=cache,
                           use_cache=True)["logits"]
            loss = torch.nn.functional.cross_entropy(
                logits.reshape(-1, logits.shape[-1]), ids[:, 1:].reshape(-1))
        opt.zero_grad(); loss.backward()
        recheck_review(corpus_manifest,purpose='advisor',receipt=admission)
        opt.step()
        loss_h = loss.item()
    recheck_review(corpus_manifest,purpose='advisor',receipt=admission)
    return {"decisions_distilled": n_decisions,
            "report_loss_final": round(loss_h, 3), "_tokenizer": tok,
            'data_admission':admission}


# ---------------- stage 4: refresh / shift detection ----------------

def stage4_refresh(model, corpus_path: str, baseline_loss: float,
                   shift_threshold: float = 1.5,
                   device: str = "cpu", corpus_manifest=None) -> dict:
    """Continual refresh: score new trajectories under the current world
    model; if mean next-state loss exceeds baseline_loss * threshold the
    distribution has drifted -> retrain Stage 1 on the new data."""
    import torch.nn.functional as F
    from training.wm_pretrain import pairs_from_episode_records, pretrain_wm
    from training.structured_gate import load_reviewed_records,recheck_review
    from env.economy import with_action, N_STATE_FIELDS, BINS_PER_FIELD
    records,admission=load_reviewed_records(corpus_manifest,purpose='trajectory',only_path=corpus_path)
    pairs = pairs_from_episode_records([r['content'] for r in records])
    if not pairs:
        return {"shift": False, "note": "no usable observation overlap",'data_admission':admission}
    model.to(device).eval()
    scores = []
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
            # placeholder field must not count as drift signal; a
            # pair with no observed fields is a non-observation, not
            # evidence of health or drift
            if len(pair) > 7:
                m = torch.tensor(pair[7], dtype=torch.bool,
                                 device=device)
                if not m.any():
                    continue
                scores.append(ce[0][m].mean().item())
            else:
                scores.append(ce.mean().item())
    if not scores:
        return {"shift": False, "note": "no observed fields in overlap",
                "data_admission": admission}
    new_loss = sum(scores) / len(scores)
    if not math.isfinite(new_loss):
        # a NaN/inf loss cannot demonstrate health — unreadable is
        # maximum risk, treat as drift and refresh
        shift = True
    else:
        shift = new_loss > baseline_loss * shift_threshold
    res = {"wm_loss_on_new_data": round(new_loss, 3),
           "baseline": baseline_loss, "shift": shift,'data_admission':admission}
    if shift:
        check=lambda:recheck_review(corpus_manifest,purpose='trajectory',receipt=admission,only_path=corpus_path)
        check()
        res["retrained"] = pretrain_wm(model, pairs, epochs=2,
                                     device=device,before_update=check)["wm_loss_history"][-1]
    recheck_review(corpus_manifest,purpose='trajectory',receipt=admission,only_path=corpus_path)
    return res


# ---------------- orchestrator ----------------

STAGES = {0: ("language_base", stage0_language),
          1: ("world_model", stage1_worldmodel),
          2: ("policy_rl", stage2_policy),
          3: ("advisor_distill", stage3_advisor)}


def run_stage(stage: int, ckpt_dir: str = "ckpts", cfg=None,
              device: str = "cpu", tokenizer=None, **kw) -> StageResult:
    """Run one stage, checkpoint in -> checkpoint out.

    The tokenizer is stage-chain state: it is recovered from the previous
    checkpoint's bundled metadata (or `tokenizer` -- a ByteBPE or a saved
    tokenizer path) and bundled into the checkpoint this stage writes, so
    every artifact carries the vocabulary its token ids mean."""
    from aean import aean_tiny
    from aean.tokenizer import ByteBPE
    cfg = cfg or aean_tiny()
    os.makedirs(ckpt_dir, exist_ok=True)
    if isinstance(tokenizer, str):
        tokenizer = ByteBPE.load(tokenizer)
    prev = os.path.join(ckpt_dir, f"stage{stage - 1}.pt")
    model = build_model(cfg)
    if os.path.exists(prev):
        model, prev_meta = load_ckpt(prev, model)
        if tokenizer is None:
            tokenizer = tokenizer_from_meta(prev_meta)
    if tokenizer is None:
        from aean.hf_route import is_hf_backbone, \
            load_pipeline_tokenizer_for
        if is_hf_backbone(cfg):
            tokenizer = load_pipeline_tokenizer_for(cfg)
    if stage == 4:
        m = stage4_refresh(model, kw.get("corpus_path", "traces.jsonl"),
                           kw.get("baseline_loss", 0.5), device=device,
                           corpus_manifest=kw.get('corpus_manifest'))
    else:
        name, fn = STAGES[stage]
        call_kw = {k: v for k, v in kw.items()
                   if k in fn.__code__.co_varnames}
        if "tokenizer" in fn.__code__.co_varnames:
            call_kw["tokenizer"] = tokenizer
        m = fn(model, device=device, **call_kw)
        tokenizer = m.pop("_tokenizer", tokenizer)
    if stage in (3,4):
        from training.structured_gate import recheck_review
        recheck_review(kw.get('corpus_manifest'),purpose='advisor' if stage==3 else 'trajectory',
                       receipt=m['data_admission'],only_path=kw.get('corpus_path','traces.jsonl') if stage==4 else None)
    path = save_ckpt(model, cfg, os.path.join(ckpt_dir, f"stage{stage}.pt"),
                     meta={"stage": stage, "metrics": m},
                     tokenizer=tokenizer)
    name = STAGES[stage][0] if stage in STAGES else "refresh"
    return StageResult(stage, name, m, path)


if __name__ == "__main__":
    for s in range(5):
        r = run_stage(s) if s != 4 else run_stage(
            4, corpus_path="traces.jsonl", baseline_loss=0.5)
        print(f"stage {s} [{r.name}]: {json.dumps(r.metrics)[:200]}")
