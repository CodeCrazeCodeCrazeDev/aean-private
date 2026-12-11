"""learning-curve-v2 — predeclared paired experiment, frozen before any
training result. Fresh-seed replication + persistence for the two surviving
SUPPORTED borrows, per the post-lc-v1 doctrine: fresh-seed replication
before adoption.

Question: for embnorm (v1 SUPPORTED, mean +0.076, late-emerging shape) and
carve (v4 SUPPORTED, mean +0.170, largest borrow effect measured), does the
advantage (a) REPLICATE on fresh seeds and (b) PERSIST at 4x training?

Why fresh seeds 101/202/303 (predeclared):
  lc-v1's failed replication check + init-sensitivity-v1 measured the
  verdict noise scale at ±0.02-0.03 per-seed final-delta on FRESH seeds.
  Reusing discovery seeds 11/23/37 would confound replication with seed
  selection; disjoint seeds measure the effect, not the init instance.
  carve's +0.170 discovery mean is ~6x the measured noise scale, so the
  replication bar is unambiguous; embnorm's +0.076 is ~3x, still clear
  in mean. Per-seed replication is descriptive, not pass/fail: a borrow
  whose discovery mean exceeds 2x noise is expected to replicate positive
  mean delta(120); the PERSISTS/ERASES/DECAYS verdict at 480 is the
  decision rule.

Why both borrows in one protocol: they share the same control arm, so
3 arms x 3 seeds measures both questions at the cost of one. No combined
arm: v2 measured non-additive interaction (combined +0.002 vs convs alone
+0.045) — stacking would confound dynamics with interaction.

Replication expectations (predeclared, descriptive):
  * carve delta(120): positive mean, materially above noise (+0.170
    discovery mean vs ±0.02-0.03 noise). Shape: v4 showed positive deltas
    at endpoint on all seeds; no shape claim predeclared beyond endpoint.
  * embnorm delta(120): the discovery signature is LATE-EMERGING —
    delta(30..60) negative (mean -0.22) before swinging to +0.076 at 120.
    Replication for embnorm means the SHAPE reappears (early non-positive
    -> positive at 120), not just endpoint sign.

Verdict rule (frozen): per borrow, delta(t) = heldoutCE_control(t) -
heldoutCE_borrow(t) per seed at each eval point; verdict on delta(480):
  PERSISTS: delta(480) positive in all 3 seeds AND mean >= 0.02 floor.
  ERASES:   mean delta(480) < 0.005 OR any seed negative at 480.
  DECAYS:   uniform positive but mean < 0.02.
Descriptive only: mean delta(t) curve per borrow; carve gate telemetry
(init 0.1 — do gates keep drifting up, saturate, or invert?).

Harness copied from learning-curve-v1 per frozen-snapshot discipline;
only constants documented above differ (multi-borrow verdict loop added).
"""
import json
import os
import time

PROTOCOL_ID = 'learning-curve-v2'
SEEDS = (101, 202, 303)
ARMS = ('control', 'embnorm', 'carve')
BORROWS = ('embnorm', 'carve')
STEPS = 480
BATCH = 2
T = 48
LR = 1e-3
AUX_WEIGHT = 0.5
MTP_WEIGHT = 0.1
EVAL_WINDOWS = 8
EVAL_POINTS = (1, 15, 30, 60, 90, 120, 180, 240, 360, 480)
DELTA_FLOOR = 0.02
ERASE_BAND = 0.005


def borrow_flags(arm):
    if arm == 'control':
        return {}
    if arm == 'embnorm':
        return dict(embed_norm=True)
    if arm == 'carve':
        return dict(carve=True)
    raise ValueError(f'unknown arm {arm}')


def arm_config(arm):
    from dataclasses import replace
    from eval.loop_ablation_v2 import base_config
    cfg = base_config()          # scaled init, aux on, tiny preset
    return replace(cfg, loop_passes=2, damp_gates=True, **borrow_flags(arm))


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
        if (step_i + 1) in eval_points:
            trace.append(dict(step=step_i + 1, heldout_ce=heldout_ce(),
                              train_lm=lm.item()))
        if progress:
            progress(arm, seed, step_i + 1, steps)
    row = dict(arm=arm, seed=seed, final_heldout_ce=heldout_ce(),
               trace=trace, wall_seconds=time.perf_counter() - t0)
    if arm == 'carve':
        row['descriptive'] = dict(
            carve_gate_mean=float(model.carve_g.mean()),
            carve_gate_min=float(model.carve_g.min()),
            carve_gate_max=float(model.carve_g.max()))
    return row


def _delta_curve(runs, seeds, borrow):
    """per-seed delta(t) series keyed by eval step."""
    by = {}
    for r in runs:
        by[(r['arm'], r['seed'])] = {t['step']: t['heldout_ce']
                                     for t in r['trace']}
    curves = {}
    for s in seeds:
        if (borrow, s) not in by or ('control', s) not in by:
            continue
        curves[s] = {st: by[('control', s)][st] - by[(borrow, s)][st]
                     for st in sorted(by[('control', s)])
                     if st in by[(borrow, s)]}
    return curves


def summarize(runs, seeds=SEEDS, arms=ARMS, borrows=BORROWS,
              floor=DELTA_FLOOR, erase_band=ERASE_BAND, steps=STEPS):
    by = {}
    for r in runs:
        by[(r['arm'], r['seed'])] = r['final_heldout_ce']
    verdicts = {}
    for borrow in borrows:
        curves = _delta_curve(runs, seeds, borrow)
        if len(curves) != len(seeds) or not all(
                steps in c for c in curves.values()):
            continue
        final_deltas = {s: curves[s][steps] for s in seeds}
        vals = list(final_deltas.values())
        mean = sum(vals) / len(vals)
        if all(v > 0 for v in vals) and mean >= floor:
            verdict = 'PERSISTS'
        elif mean < erase_band or any(v < 0 for v in vals):
            verdict = 'ERASES'
        else:
            verdict = 'DECAYS'
        means_by_step = {}
        all_steps = sorted(curves[seeds[0]].keys())
        for st in all_steps:
            means_by_step[st] = sum(curves[s][st] for s in seeds) / len(seeds)
        verdicts[borrow] = dict(
            final_deltas=final_deltas, mean_final_delta=mean, verdict=verdict,
            mean_delta_by_step=means_by_step,
            delta_curves={str(s): {str(k): v for k, v in curves[s].items()}
                          for s in seeds})
    return dict(protocol_id=PROTOCOL_ID, seeds=list(seeds), arms=list(arms),
                steps=steps, batch=BATCH, t=T, lr=LR, floor=floor,
                eval_points=list(EVAL_POINTS),
                learning=verdicts,
                finals={f'{a}_s{s}': by[(a, s)] for a in arms for s in seeds
                        if (a, s) in by},
                wall_hours=sum(r['wall_seconds'] for r in runs) / 3600.0,
                runs=runs,
                scope='tiny model, one corpus, 480 steps, fresh seeds — '
                      'replication + learning-dynamics question only')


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
