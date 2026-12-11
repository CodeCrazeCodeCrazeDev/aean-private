"""lr-schedule-v1 — predeclared paired experiment, frozen before any training
result. Second experiment of the learning-process program.

Question: does the learning-rate schedule change what the model learns at
the 480-step horizon — warmup-stable-decay (WSD) vs the constant lr used
throughout the borrow program?

Why this matters now:
  Every verdict in the program used CONSTANT lr 1e-3 — an arbitrary frozen
  choice inherited from the first harness, never tested. WSD (warmup,
  stable, then decay) is the dominant modern pretraining schedule because
  the decay phase consolidates — if AEAN's tiny regime behaves likewise,
  final-loss comparisons at constant lr may systematically mismeasure every
  arm. Conversely if WSD does NOT help at 480 steps, the constant regime is
  validated as a measurement instrument.

Frozen schedule definitions:
  constant: lr = 1e-3 throughout.
  wsd:      linear warmup 0 -> 1e-3 over steps 1..48 (10%),
            constant 1e-3 through step 288 (60%),
            linear decay 1e-3 -> 0 over steps 289..480.
  Form chosen once here and frozen: linear/linear, no cosine — simplest
  shape that has the three phases.

Arms: control-constant / control-wsd — PLAIN architecture both sides (no
borrows): this is a measurement-instrument question about the schedule,
independent of which components end up adopted. No interaction confound.

Verdict rule (frozen): delta = heldoutCE_constant - heldoutCE_wsd per seed
at step 480.
  WSD-SUPPORTED: positive in all 3 seeds AND mean >= 0.02 floor.
  WSD-HARMED:    negative in all 3 seeds AND -mean >= 0.02 floor.
  else WSD-NEUTRAL.
Shape descriptive: delta(t) at the frozen eval points — the interesting
pre-declared reading is whether wsd is BEHIND before decay (warmup cost)
and pulls ahead only in the decay phase, the canonical WSD signature.

Harness copied from learning-curve-v1 per frozen-snapshot discipline.
"""
import json
import os
import time

PROTOCOL_ID = 'lr-schedule-v1'
SEEDS = (11, 23, 37)
ARMS = ('constant', 'wsd')
STEPS = 480
BATCH = 2
T = 48
LR = 1e-3
WARMUP_END = 48
DECAY_START = 288
AUX_WEIGHT = 0.5
MTP_WEIGHT = 0.1
EVAL_WINDOWS = 8
EVAL_POINTS = (1, 15, 30, 60, 90, 120, 180, 240, 360, 480)
DELTA_FLOOR = 0.02


def lr_at(step, arm, lr=LR, warmup_end=WARMUP_END, decay_start=DECAY_START,
          steps=STEPS):
    """1-based step -> learning rate. Frozen shape documented in the header."""
    if arm == 'constant':
        return lr
    if arm == 'wsd':
        if step <= warmup_end:
            return lr * step / warmup_end
        if step <= decay_start:
            return lr
        frac = (step - decay_start) / (steps - decay_start)
        return lr * (1.0 - frac)
    raise ValueError(f'unknown arm {arm}')


def arm_config(arm):
    from eval.loop_ablation_v2 import base_config
    cfg = base_config()          # scaled init, aux on, tiny preset — plain both arms
    return cfg


def train_arm(seed, arm, train, heldout, steps=STEPS, batch=BATCH, t=T,
              lr=LR, aux_weight=AUX_WEIGHT, mtp_weight=MTP_WEIGHT,
              eval_points=EVAL_POINTS, n_eval=EVAL_WINDOWS, progress=None):
    import torch
    import torch.nn.functional as F
    from aean.loop_transformer import LoopTransformer
    from eval.loop_ablation_v2 import _windows_stream, _eval_windows

    torch.manual_seed(seed)      # identical draw order per arm — bitwise pairing
    model = LoopTransformer(arm_config(arm)).train()
    opt = torch.optim.AdamW(model.parameters(), lr=lr)
    stream = _windows_stream(seed, steps, batch, t, len(train))
    evaloffs = _eval_windows(len(heldout), t, n_eval)
    xeval = torch.tensor([[b for b in heldout[o:o + t]] for o in evaloffs],
                         dtype=torch.long)

    def heldout_ce():
        model.eval()
        with torch.no_grad():
            logits = model(xeval[:, :-1])
            loss = F.cross_entropy(logits.reshape(-1, logits.shape[-1]),
                                   xeval[:, 1:].reshape(-1))
        model.train()
        return loss.item()

    t0 = time.perf_counter()
    trace = []
    use_mtp = arm_config(arm).mtp
    for step_i in range(steps):
        step = step_i + 1
        for g in opt.param_groups:
            g['lr'] = lr_at(step, arm)
        offs = stream[step_i]
        x = torch.tensor([[b for b in train[o:o + t]] for o in offs],
                         dtype=torch.long)
        logits = model(x[:, :-1])
        lm = F.cross_entropy(logits.reshape(-1, logits.shape[-1]),
                             x[:, 1:].reshape(-1))
        loss = lm + aux_weight * model.indexer_aux_loss()
        mtp_l = model.mtp_loss()
        if use_mtp and mtp_l is not None:
            loss = loss + mtp_weight * mtp_l
        opt.zero_grad()
        loss.backward()
        opt.step()
        if step in eval_points:
            trace.append(dict(step=step, heldout_ce=heldout_ce(),
                              train_lm=lm.item()))
        if progress:
            progress(arm, seed, step, steps)
    return dict(arm=arm, seed=seed, final_heldout_ce=heldout_ce(),
                trace=trace, wall_seconds=time.perf_counter() - t0)


def _delta_curve(runs, seeds):
    by = {}
    for r in runs:
        by[(r['arm'], r['seed'])] = {t['step']: t['heldout_ce']
                                     for t in r['trace']}
    curves = {}
    for s in seeds:
        if ('wsd', s) not in by or ('constant', s) not in by:
            continue
        curves[s] = {st: by[('constant', s)][st] - by[('wsd', s)][st]
                     for st in sorted(by[('constant', s)])
                     if st in by[('wsd', s)]}
    return curves


def summarize(runs, seeds=SEEDS, arms=ARMS, floor=DELTA_FLOOR, steps=STEPS):
    by = {}
    for r in runs:
        by[(r['arm'], r['seed'])] = r['final_heldout_ce']
    curves = _delta_curve(runs, seeds)
    verdicts = {}
    if len(curves) == len(seeds) and all(steps in c for c in curves.values()):
        final_deltas = {s: curves[s][steps] for s in seeds}
        vals = list(final_deltas.values())
        mean = sum(vals) / len(vals)
        if all(v > 0 for v in vals) and mean >= floor:
            verdict = 'WSD-SUPPORTED'
        elif all(v < 0 for v in vals) and -mean >= floor:
            verdict = 'WSD-HARMED'
        else:
            verdict = 'WSD-NEUTRAL'
        all_steps = sorted(curves[seeds[0]].keys())
        means_by_step = {st: sum(curves[s][st] for s in seeds) / len(seeds)
                         for st in all_steps}
        verdicts['wsd'] = dict(
            final_deltas=final_deltas, mean_final_delta=mean, verdict=verdict,
            mean_delta_by_step=means_by_step,
            delta_curves={str(s): {str(k): v for k, v in curves[s].items()}
                          for s in seeds})
    return dict(protocol_id=PROTOCOL_ID, seeds=list(seeds), arms=list(arms),
                steps=steps, batch=BATCH, t=T, lr=LR, floor=floor,
                warmup_end=WARMUP_END, decay_start=DECAY_START,
                eval_points=list(EVAL_POINTS),
                schedule=verdicts,
                finals={f'{a}_s{s}': by[(a, s)] for a in arms for s in seeds
                        if (a, s) in by},
                wall_hours=sum(r['wall_seconds'] for r in runs) / 3600.0,
                runs=runs,
                scope='tiny model, one corpus, 480 steps, from scratch — '
                      'schedule as measurement instrument, plain architecture')


def run(seeds=SEEDS, arms=ARMS, steps=STEPS, progress=None, out_partial=None,
        resume_rows=None, **kw):
    from eval.loop_ablation_v2 import load_corpus
    train, heldout, digest = load_corpus()
    runs = list(resume_rows or [])
    done = {(r['arm'], r['seed']) for r in runs}
    for seed in seeds:
        for arm in arms:
            if (arm, seed) in done:
                continue
            row = train_arm(seed, arm, train, heldout, steps=steps,
                            progress=progress, **kw)
            runs.append(row)
            if out_partial:
                tmp = out_partial + '.tmp'
                with open(tmp, 'w') as f:
                    json.dump(dict(runs=runs, protocol_id=PROTOCOL_ID), f)
                os.replace(tmp, out_partial)
    return summarize(runs, seeds=seeds, arms=arms, steps=steps)
