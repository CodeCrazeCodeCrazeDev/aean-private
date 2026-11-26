"""loop-ablation-v2 — predeclared convert-then-loop experiment, mirroring
the published GLM-5.4 recipe `[external]` at CPU-tiny scale.

PREDECLARATION (written before any training result is observed; changing
it requires a new protocol id, never an edit in place):

Motivation: loop-ablation-v1 trained every arm looped-from-scratch and
returned LOOP-NEUTRAL in the calibration-recovery regime. The donor
architecture's documentation states that looped models trained from
scratch LAG unshared models at equal compute, and that GLM-5.4 was
instead adapted from a pretrained base through continued training.
v1 therefore tested the mechanism in the regime where the donor says
it does not work. v2 tests it in the donor's regime.

Design per seed (seeds 11/23/37):

  Phase A — base pretraining. ONE base model per seed: the tiny
  architecture with loop_passes=1 and damp_gates=False (an unlooped
  transformer whose middle block shares weights but executes once),
  scaled init, trained BASE_STEPS steps on the byte-level pinned docs
  corpus with the indexer distillation auxiliary (the indexer exists
  in the base architecture regardless of looping and must be trained
  before its indices are reused). Because construction, init and the
  batch stream are deterministic per seed, the trained base is
  bitwise-identical across the arms it later forks into — exact
  pairing, not just same-seed pairing.

  Conversion fork — the base model AND its optimizer state are
  deep-copied into four arms at step BASE_STEPS:

    control_loop1   continued training, unchanged (passes=1, no gates)
                    — the donor's "unshared baseline" analog
    convert_loop2   the GLM-5.4 conversion: loop_passes=2, damp gates
                    enabled (they exist in the base construction but
                    were never trained — neutral, exactly as gates
                    added at conversion time in the donor), two-bank
                    pass-2 attention
    convert_nobank  conversion with pass2_two_bank=False (descriptive)
    convert_nodamp  conversion with damp_gates=False (descriptive)

  Phase B — continued training. CONT_STEPS steps per arm; within a
  seed all arms consume the SAME windows (stream positions
  BASE_STEPS..BASE_STEPS+CONT_STEPS-1 of the seed's stream). Optimizer
  state is forked with the model so all arms continue identically
  except for the conversion itself.

Primary metric and decision rule: final heldout cross-entropy on the
fixed eval windows, paired per seed; delta = CE(control_loop1) -
CE(convert_loop2). CONVERT-SUPPORTED if delta > 0 for every seed and
the mean >= DELTA_FLOOR nats; CONVERT-HARMED if delta < 0 for every
seed and mean |delta| >= DELTA_FLOOR; else CONVERT-NEUTRAL. Ablation
arms descriptive only.

Compute asymmetry (predeclared): iso-step, NOT iso-FLOP. Conversion
arms cost more per step than the control because re-execution is the
mechanism itself — the same asymmetry the donor accepts (~10% more
total training compute for the looped model). Per-arm wall-clock is
recorded; a marginal positive result near the floor should be read
with the asymmetry in mind, and an iso-FLOP control remains future
work either way.

Secondary descriptive measurement (predeclared, no decision rule):
the donor claims the gates DEVELOP a division of labor — small beta1,
open beta2, beta1 rising on harder tokens. Final per-arm checkpoints
are saved and the artifact records mean beta1/beta2 over the eval
windows for convert_loop2 at end of phase B. This is the first direct
test of that claim in this repo, at tiny scale, descriptive only.

Honest scope (predeclared): tiny model, one small corpus, hundreds of
steps of base training that cannot resemble a real pretrained base.
A positive result supports the conversion mechanism at this scale; a
null does not refute the donor's 30B iso-parameter evidence `[external]`
— it deletes the cheap tiny-scale version of the claim. Nothing here
validates any vendor number.
"""

import hashlib
import random
import time

PROTOCOL_ID = 'loop-ablation-v2'
CORPUS_PATH = 'data/lm_docs_corpus.txt'
CORPUS_SHA256 = 'fb0b9a68172b43876ef444dcd740c8485b4d4136acca4aac9ac7403c746bf9e3'  # same pinned corpus as v1
TRAIN_FRAC = 0.9
ARMS = ('control_loop1', 'convert_loop2', 'convert_nobank', 'convert_nodamp')
SEEDS = (11, 23, 37)
BASE_STEPS = 120
CONT_STEPS = 60
BATCH = 2
T = 48
LR = 1e-3
AUX_WEIGHT = 0.5
EVAL_WINDOWS = 8
EVAL_EVERY = 30
DELTA_FLOOR = 0.02


def load_corpus(path=CORPUS_PATH, sha256=CORPUS_SHA256):
    with open(path, 'rb') as f:
        raw = f.read()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != sha256:
        raise ValueError(f'corpus hash drifted: {digest} != {sha256} — '
                         'the pinned task changed; a new protocol id is required')
    cut = int(len(raw) * TRAIN_FRAC)
    return raw[:cut], raw[cut:], digest


def base_config():
    """The unlooped base: weight-shared middle block executed once, no
    gates — a plain transformer analog. Scaled init (the v1 correction)."""
    from dataclasses import replace
    from aean.loop_transformer import loop_tf_tiny
    return replace(loop_tf_tiny(), vision=False, indexer_aux=True,
                   init_scheme='scaled', loop_passes=1, damp_gates=False)


def conversion(arm):
    """What the fork changes, per arm — behavioral knobs only."""
    if arm == 'control_loop1':
        return {}
    if arm == 'convert_loop2':
        return dict(loop_passes=2, damp_gates=True)
    if arm == 'convert_nobank':
        return dict(loop_passes=2, damp_gates=True, pass2_two_bank=False)
    if arm == 'convert_nodamp':
        return dict(loop_passes=2, damp_gates=False)
    raise ValueError(f'unknown arm {arm}')


def _windows_stream(seed, n_windows, batch, t, train_len):
    rng = random.Random(seed * 1000003)
    return [[rng.randrange(0, train_len - t - 1) for _ in range(batch)]
            for _ in range(n_windows)]


def _eval_windows(heldout_len, t, n_windows):
    rng = random.Random(77777)          # fixed across everything, same as v1
    return [rng.randrange(0, heldout_len - t - 1) for _ in range(n_windows)]


def train_seed(seed, train, heldout, base_steps=BASE_STEPS,
               cont_steps=CONT_STEPS, batch=BATCH, t=T, lr=LR,
               aux_weight=AUX_WEIGHT, eval_every=EVAL_EVERY,
               n_eval=EVAL_WINDOWS, arms=ARMS, ckpt_dir=None,
               progress=None):
    """Phase-A base training once per seed, then the conversion fork.
    Returns one result row per arm plus the base's end-of-phase-A eval."""
    import copy
    from dataclasses import replace
    import torch
    import torch.nn.functional as F
    from aean.loop_transformer import LoopTransformer

    torch.manual_seed(seed)
    cfg = base_config()
    base = LoopTransformer(cfg).train()
    opt = torch.optim.AdamW(base.parameters(), lr=lr)
    stream = _windows_stream(seed, base_steps + cont_steps, batch, t, len(train))
    evaloffs = _eval_windows(len(heldout), t, n_eval)

    def to_tensor(buf, offs):
        return torch.tensor([[b for b in buf[o:o + t]] for o in offs],
                            dtype=torch.long)

    xeval = to_tensor(heldout, evaloffs)

    def heldout_ce(model):
        model.eval()
        with torch.no_grad():
            logits = model(xeval[:, :-1])
            loss = F.cross_entropy(logits.reshape(-1, logits.shape[-1]),
                                   xeval[:, 1:].reshape(-1))
        model.train()
        return loss.item()

    def gate_stats(model):
        model.eval()
        with torch.no_grad():
            _, detail = model(xeval[:, :-1], return_detail=True)
        model.train()
        out = {}
        if detail['beta1'] is not None:
            out['beta1_mean'] = detail['beta1'].mean().item()
        if detail['beta2'] is not None:
            out['beta2_mean'] = detail['beta2'].mean().item()
        return out

    def step(model, optimizer, x):
        logits = model(x[:, :-1])
        lm = F.cross_entropy(logits.reshape(-1, logits.shape[-1]),
                             x[:, 1:].reshape(-1))
        loss = lm + aux_weight * model.indexer_aux_loss()
        optimizer.zero_grad()
        loss.backward()
        optimizer.step()
        return lm.item()

    # --- phase A: base pretraining, identical for every arm-to-be ---
    t0 = time.perf_counter()
    for s in range(base_steps):
        x = to_tensor(train, stream[s])
        step(base, opt, x)
        if progress and (s + 1) % 25 == 0:
            progress('base', seed, s + 1, base_steps)
    base_wall = time.perf_counter() - t0
    base_eval = heldout_ce(base)

    # --- conversion fork: deep copy model + optimizer per arm ---
    # The pair MUST be copied in one deepcopy call: the optimizer's
    # param_groups reference the base's parameter tensors, and only a
    # shared memo makes the copied optimizer point at the copied model's
    # parameters. Two separate deepcopy calls give the optimizer private
    # parameter copies whose .grad is always None — step() then trains
    # nothing and every arm stays frozen at the base (verified 2026-11-26:
    # distinct tensors, distinct storage). That failure is silent and
    # guarantees a vacuous CONVERT-NEUTRAL; tests pin the object identity.
    rows = []
    for arm in arms:
        model, optimizer = copy.deepcopy((base, opt))
        changes = conversion(arm)
        if changes:
            model.cfg = replace(model.cfg, **changes)
        model.train()
        trace = [{'step': 0, 'heldout_ce': heldout_ce(model)}]
        t0 = time.perf_counter()
        for s in range(cont_steps):
            x = to_tensor(train, stream[base_steps + s])
            lm = step(model, optimizer, x)
            if (s + 1) % eval_every == 0 or (s + 1) == cont_steps:
                trace.append({'step': s + 1, 'heldout_ce': heldout_ce(model),
                              'train_lm': lm})
            if progress and (s + 1) % 25 == 0:
                progress(arm, seed, s + 1, cont_steps)
        wall = time.perf_counter() - t0
        row = dict(arm=arm, seed=seed, trace=trace, wall_seconds=wall,
                   final_heldout_ce=trace[-1]['heldout_ce'],
                   steps_per_second=cont_steps / wall,
                   gates=gate_stats(model))
        if ckpt_dir:
            import os
            os.makedirs(ckpt_dir, exist_ok=True)
            torch.save({'cfg': vars(model.cfg), 'state': model.state_dict(),
                        'meta': dict(protocol=PROTOCOL_ID, arm=arm, seed=seed)},
                       f'{ckpt_dir}/loopv2_{arm}_s{seed}.pt')
        rows.append(row)
    return rows, dict(seed=seed, base_steps=base_steps,
                      base_final_heldout_ce=base_eval, base_wall_seconds=base_wall)


def summarize(runs, bases, digest, seeds=SEEDS, arms=ARMS,
              base_steps=BASE_STEPS, cont_steps=CONT_STEPS):
    """Assemble the artifact from completed rows. Used by run() and by
    the runner's resume path — one definition of the verdict logic."""

    def final(arm, seed):
        return next(r['final_heldout_ce'] for r in runs
                    if r['arm'] == arm and r['seed'] == seed)

    if 'control_loop1' in arms and 'convert_loop2' in arms:
        deltas = {s: final('control_loop1', s) - final('convert_loop2', s)
                  for s in seeds}
        mean_delta = sum(deltas.values()) / len(deltas)
        signs = [d > 0 for d in deltas.values()]
        if all(signs) and mean_delta >= DELTA_FLOOR:
            verdict = 'CONVERT-SUPPORTED'
        elif not any(signs) and abs(mean_delta) >= DELTA_FLOOR:
            verdict = 'CONVERT-HARMED'
        else:
            verdict = 'CONVERT-NEUTRAL'
    else:
        deltas, mean_delta, verdict = {}, 0.0, 'INVALID-partial-arms'
    ablations = {}
    for ab in ('convert_nobank', 'convert_nodamp'):
        if ab in arms and 'convert_loop2' in arms:
            ablations[ab] = {s: final(ab, s) - final('convert_loop2', s)
                             for s in seeds}
    return dict(
        protocol_id=PROTOCOL_ID,
        predeclared=dict(arms=list(ARMS), seeds=list(seeds),
                         base_steps=base_steps, cont_steps=cont_steps,
                         batch=BATCH, t=T, lr=LR, aux_weight=AUX_WEIGHT,
                         eval_windows=EVAL_WINDOWS, train_frac=TRAIN_FRAC,
                         corpus_sha256=digest, delta_floor=DELTA_FLOOR),
        bases=bases,
        runs=runs,
        primary=dict(comparison='control_loop1 - convert_loop2 final heldout CE, paired',
                     deltas_per_seed=deltas, mean_delta=mean_delta,
                     verdict=verdict),
        ablations=ablations,
        gates={f"{r['arm']}_s{r['seed']}": r['gates'] for r in runs},
        scope=('tiny model, one corpus, short base: supports or deletes the '
               'cheap tiny-scale version of the conversion claim only; says '
               'nothing direct about the donor or the 10B design'),
    )


def run(seeds=SEEDS, arms=ARMS, base_steps=BASE_STEPS, cont_steps=CONT_STEPS,
        progress=None, ckpt_dir=None, **kw):
    train, heldout, digest = load_corpus()
    runs, bases = [], []
    for seed in seeds:
        rows, base = train_seed(seed, train, heldout, base_steps=base_steps,
                                cont_steps=cont_steps, arms=arms,
                                progress=progress, ckpt_dir=ckpt_dir, **kw)
        runs.extend(rows)
        bases.append(base)
    return summarize(runs, bases, digest, seeds=seeds, arms=arms,
                     base_steps=base_steps, cont_steps=cont_steps)
