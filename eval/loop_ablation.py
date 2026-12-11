"""loop-ablation-v1 — predeclared experiment for the loop-transformer
architecture's central mechanism.

PREDECLARATION (written before any training result is observed; changing
it requires a new protocol id, never an edit in place):

Question: does the loop block's re-execution — the diagram's defining
mechanism — help language modeling at CPU-tiny scale, and which of its
parts carry the difference?

Independent variable: the loop machinery only. Four arms, identical
configurations otherwise, identical initial weights within each seed
(all ablation knobs are behavioral, not structural — shapes never
change):

  loop2        the architecture as diagrammed: two passes, two-bank
               pass-2 attention, damped write-back gates
  loop1        loop block executed once (loop_passes=1)
  loop2_nobank two passes, but pass 2 reads its own fresh KV at the
               reused positions — no pass-1 bank, no window bank
  loop2_nodamp two passes, two-bank, but x1 = h1 / x2 = h2 write-through
               (damp gates bypassed)

All arms are trained with the indexer distillation auxiliary loss — the
indexer receives no gradient through selection, so without it sparse
attention would be random-access in every arm equally. The auxiliary
weight is fixed at AUX_WEIGHT for every arm, no tuning.

Pairing: within each seed, arms share (a) initial weights — same
construction seed, same shapes; (b) the exact training batch stream —
one dedicated sampler RNG per seed, cloned per arm; (c) the fixed
heldout evaluation windows. Differences are therefore attributable to
the mechanism, not the draws.

Task: byte-level next-token prediction on data/lm_docs_corpus.txt
(repository documentation prose; local file, no network). Split: first
90% of bytes train, final 10% heldout — contiguous, no shuffling, fixed
before any run.

Primary metric: final heldout cross-entropy (nats/token, mean over the
fixed eval windows) at STEPS training steps.

Predeclared decision rule for the primary comparison (loop2 vs loop1):
  LOOP-SUPPORTED  if CE(loop1) - CE(loop2) > 0 for every seed and the
                  mean delta >= 0.02 nats
  LOOP-HARMED     if CE(loop1) - CE(loop2) < 0 for every seed and the
                  mean |delta| >= 0.02 nats
  LOOP-NEUTRAL    otherwise
Ablation arms are descriptive: their deltas are reported per seed with
no decision rule. Wall-clock per arm is reported so the compute cost of
re-execution is visible beside the loss; no wall-time verdict — this is
a co-tenanted CPU box, not a benchmark harness.

Compute budget (predeclared): measured on this box before freezing —
4.63 s per training step and cost-per-token approximately linear, so the
constants below were set to fit ~2 CPU-hours total for all twelve
arm-seeds (120 steps x 94 tokens x 12 runs + fixed-window evals), the
convention this repo's predeclared experiments use. No training result
of any arm was observed before this freeze.

Honest scope (predeclared): a tiny model (1.4M params), one 110KB
corpus, a few hundred steps. A positive result means the mechanism
helps AT THIS SCALE on this task — it is not evidence about the 10B
design. A null or negative result does not refute the architecture at
scale either; it deletes the cheap version of the hypothesis.
"""

import hashlib
import json
import random
import time

PROTOCOL_ID = 'loop-ablation-v1'
CORPUS_PATH = 'data/lm_docs_corpus.txt'
# predeclared corpus identity — filled from the file at protocol freeze;
# verify before training so the task is the pinned one
CORPUS_SHA256 = 'fb0b9a68172b43876ef444dcd740c8485b4d4136acca4aac9ac7403c746bf9e3'  # pinned 2026-11-26, 110168 bytes
TRAIN_FRAC = 0.9
ARMS = ('loop2', 'loop1', 'loop2_nobank', 'loop2_nodamp')
SEEDS = (11, 23, 37)
STEPS = 120
BATCH = 2
T = 48                    # tokens of context per training window
LR = 1e-3
AUX_WEIGHT = 0.5
EVAL_WINDOWS = 8
EVAL_EVERY = 40
DELTA_FLOOR = 0.02        # nats; below this a uniform sign is still noise


def load_corpus(path=CORPUS_PATH, sha256=CORPUS_SHA256):
    with open(path, 'rb') as f:
        raw = f.read()
    digest = hashlib.sha256(raw).hexdigest()
    if sha256 is not None and digest != sha256:
        raise ValueError(f'corpus hash drifted: {digest} != {sha256} — '
                         'the pinned task changed; a new protocol id is required')
    cut = int(len(raw) * TRAIN_FRAC)
    return raw[:cut], raw[cut:], digest


def arm_config(arm, seed):
    """Identical shapes across arms — behavioral knobs only."""
    from dataclasses import replace
    from aean.loop_transformer import loop_tf_tiny
    if arm not in ARMS:
        raise ValueError(f'unknown arm {arm}')
    # init_scheme pinned 'pytorch': v1 launched before the scaled-init
    # correction existed — this is the exact training-time behavior the
    # freeze ran with, kept so the protocol replicates bit-exactly. The
    # defect is shared identically across arms (bitwise-paired init), so
    # the paired comparison is unaffected; a scaled-init rerun is a new
    # protocol id, not an edit here.
    cfg = replace(loop_tf_tiny(), vision=False, indexer_aux=True,
                  init_scheme='pytorch')
    if arm == 'loop1':
        cfg = replace(cfg, loop_passes=1)
    elif arm == 'loop2_nobank':
        cfg = replace(cfg, pass2_two_bank=False)
    elif arm == 'loop2_nodamp':
        cfg = replace(cfg, damp_gates=False)
    return cfg


def _windows_stream(seed, n_steps, batch, t, train_len):
    """The exact training batch stream for one seed — reproducible per arm
    so paired arms see identical data in identical order."""
    rng = random.Random(seed * 1000003)
    stream = []
    for _ in range(n_steps):
        stream.append([rng.randrange(0, train_len - t - 1)
                       for _ in range(batch)])
    return stream


def _eval_windows(seed, heldout_len, t, n_windows):
    rng = random.Random(77777)          # fixed across everything
    return [rng.randrange(0, heldout_len - t - 1) for _ in range(n_windows)]


def train_arm(arm, seed, train, heldout, steps=STEPS, batch=BATCH, t=T,
              lr=LR, aux_weight=AUX_WEIGHT, eval_every=EVAL_EVERY,
              n_eval=EVAL_WINDOWS, progress=None):
    """Train one arm. Pairing: construction seed identical across arms,
    batch stream identical across arms, eval windows fixed forever."""
    import torch
    import torch.nn.functional as F
    from aean.loop_transformer import LoopTransformer
    torch.manual_seed(seed)
    cfg = arm_config(arm, seed)
    model = LoopTransformer(cfg).train()
    opt = torch.optim.AdamW(model.parameters(), lr=lr)
    stream = _windows_stream(seed, steps, batch, t, len(train))
    evaloffs = _eval_windows(seed, len(heldout), t, n_eval)

    def to_tensor(buf, offs):
        return torch.tensor([[b for b in buf[o:o + t]] for o in offs],
                            dtype=torch.long)

    xeval = to_tensor(heldout, evaloffs)

    def heldout_ce():
        model.eval()
        with torch.no_grad():
            logits = model(xeval[:, :-1])
            loss = F.cross_entropy(logits.reshape(-1, logits.shape[-1]),
                                   xeval[:, 1:].reshape(-1))
        model.train()
        return loss.item()

    trace = [{'step': 0, 'heldout_ce': heldout_ce()}]
    t0 = time.perf_counter()
    for step in range(1, steps + 1):
        offs = stream[step - 1]
        x = to_tensor(train, offs)
        logits = model(x[:, :-1])
        lm = F.cross_entropy(logits.reshape(-1, logits.shape[-1]),
                             x[:, 1:].reshape(-1))
        loss = lm + aux_weight * model.indexer_aux_loss()
        opt.zero_grad()
        loss.backward()
        opt.step()
        if step % eval_every == 0 or step == steps:
            trace.append({'step': step, 'heldout_ce': heldout_ce(),
                          'train_lm': lm.item()})
        if progress and step % 25 == 0:
            progress(arm, seed, step, steps)
    wall = time.perf_counter() - t0
    return dict(arm=arm, seed=seed, trace=trace, wall_seconds=wall,
                final_heldout_ce=trace[-1]['heldout_ce'],
                steps_per_second=steps / wall)


def run(seeds=SEEDS, arms=ARMS, steps=STEPS, progress=None, **kw):
    train, heldout, digest = load_corpus()
    runs = []
    for seed in seeds:
        for arm in arms:
            runs.append(train_arm(arm, seed, train, heldout, steps=steps,
                                  progress=progress, **kw))
    # paired primary comparison
    def final(arm, seed):
        return next(r['final_heldout_ce'] for r in runs
                    if r['arm'] == arm and r['seed'] == seed)
    if 'loop1' in arms and 'loop2' in arms:
        deltas = {s: final('loop1', s) - final('loop2', s) for s in seeds}
        mean_delta = sum(deltas.values()) / len(deltas)
        signs = [d > 0 for d in deltas.values()]
        if all(signs) and mean_delta >= DELTA_FLOOR:
            verdict = 'LOOP-SUPPORTED'
        elif not any(signs) and abs(mean_delta) >= DELTA_FLOOR:
            verdict = 'LOOP-HARMED'
        else:
            verdict = 'LOOP-NEUTRAL'
    else:
        deltas, mean_delta, verdict = {}, 0.0, 'INVALID-partial-arms'
    ablations = {}
    for ab in ('loop2_nobank', 'loop2_nodamp'):
        if ab in arms and 'loop2' in arms:
            ablations[ab] = {s: final(ab, s) - final('loop2', s) for s in seeds}
    return dict(
        protocol_id=PROTOCOL_ID,
        predeclared=dict(arms=list(ARMS), seeds=list(seeds), steps=steps,
                         batch=BATCH, t=T, lr=LR, aux_weight=AUX_WEIGHT,
                         eval_windows=EVAL_WINDOWS, train_frac=TRAIN_FRAC,
                         corpus_sha256=digest, delta_floor=DELTA_FLOOR),
        runs=[{k: v for k, v in r.items()} for r in runs],
        primary=dict(comparison='loop1 - loop2 final heldout CE, paired',
                     deltas_per_seed=deltas, mean_delta=mean_delta,
                     verdict=verdict),
        ablations=ablations,
        scope=('tiny model, one corpus, few hundred steps: a positive result '
               'supports the mechanism at this scale only; a null/negative '
               'deletes the cheap hypothesis, not the 10B design'),
    )


def main_cli(progress=True):
    def cb(arm, seed, step, steps):
        if progress:
            print(f'  {arm} seed{seed} step {step}/{steps}', flush=True)
    return run(progress=cb if progress else None)
