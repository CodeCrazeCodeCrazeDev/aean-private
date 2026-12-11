"""schedule-borrow-v1 — predeclared paired experiment, frozen before any
training result. Does the WSD schedule advantage (lr-schedule-v1:
WSD-SUPPORTED, mean +0.176, ~8x noise) interact with the two surviving
SUPPORTED borrows?

Question: embnorm and carve PERSISTED at 480 steps under CONSTANT lr
(learning-curve-v2: +0.319 / +0.524 on fresh seeds). lr-schedule-v1 then
showed WSD beats constant by +0.176 on the PLAIN architecture — but every
prior borrow verdict was measured under the constant instrument. Does the
borrow advantage survive, grow, or shrink when the schedule changes?

Factorial structure (predeclared): this protocol runs ONLY the WSD half —
arms wsd-control / wsd-embnorm / wsd-carve on seeds 101/202/303 — because
the constant half ALREADY EXISTS: learning-curve-v2's control/embnorm/carve
runs on the same seeds, same corpus, same 480 steps, deterministic per
(arm, seed). Reuse precedent: substrate-upgrade-v3 cited v2's artifact as
reference rather than re-running its arm. The const-half deltas are loaded
from data/learning_curve_v2.json at summarize time, never retrained.

Verdict rule (frozen), per borrow, on the WSD half alone:
  delta_wsd(t) = heldoutCE_wsd-control(t) - heldoutCE_wsd-borrow(t)
  PERSISTS: delta_wsd(480) positive in all 3 seeds AND mean >= 0.02 floor.
  ERASES:   mean delta_wsd(480) < 0.005 OR any seed negative at 480.
  DECAYS:   uniform positive but mean < 0.02.
  (Same rule as lc-v1/lc-v2 — the question is whether the borrow still
  earns its keep under the better instrument.)

Descriptive only (no decision rule):
  * interaction = mean delta_wsd(480) - mean delta_const(480) per borrow
    (const deltas from the lc-v2 artifact); |interaction| >= 0.02 flags a
    schedule-borrow interaction worth its own protocol.
  * plain-arch replication: delta(480) = CE_wsd-control - CE_const-control
    per seed vs lr-schedule-v1's discovery-era +0.176 (fresh-seed check).
  * carve gate telemetry as in lc-v2.

Schedule constants copied verbatim from lr-schedule-v1 (warmup 1..48,
stable 49..288, decay 289..480 linear to 0). Harness copied from
learning-curve-v2 per frozen-snapshot discipline; only the schedule hook
and constants documented above differ.
"""
import json
import os
import time

PROTOCOL_ID = 'schedule-borrow-v1'
SEEDS = (101, 202, 303)          # same as learning-curve-v2 for pairing
ARMS = ('control', 'embnorm', 'carve')   # all run under WSD — schedule
                                         # is the protocol constant
BORROWS = ('embnorm', 'carve')
STEPS = 480
BATCH = 2
T = 48
LR = 1e-3
WARMUP_END = 48                  # lr-schedule-v1 constants, verbatim
DECAY_START = 288
AUX_WEIGHT = 0.5
MTP_WEIGHT = 0.1
EVAL_WINDOWS = 8
EVAL_POINTS = (1, 15, 30, 60, 90, 120, 180, 240, 360, 480)
DELTA_FLOOR = 0.02
ERASE_BAND = 0.005
LC_V2_ARTIFACT = 'data/learning_curve_v2.json'


def lr_at(step, lr=LR, warmup_end=WARMUP_END, decay_start=DECAY_START,
          steps=STEPS):
    """WSD schedule, identical shape to lr-schedule-v1's wsd arm."""
    if step <= warmup_end:
        return lr * step / warmup_end
    if step <= decay_start:
        return lr
    frac = (step - decay_start) / (steps - decay_start)
    return lr * (1.0 - frac)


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
        step = step_i + 1
        for g in opt.param_groups:
            g['lr'] = lr_at(step)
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
    row = dict(arm=arm, seed=seed, final_heldout_ce=heldout_ce(),
               trace=trace, wall_seconds=time.perf_counter() - t0)
    if arm == 'carve':
        g = model.carve_g.detach()
        row['descriptive'] = dict(
            carve_gate_mean=float(g.mean()),
            carve_gate_min=float(g.min()),
            carve_gate_max=float(g.max()))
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


def _lc_v2_finals():
    """constant-lr half of the factorial: learning-curve-v2 artifact."""
    try:
        with open(LC_V2_ARTIFACT) as f:
            d = json.load(f)
    except OSError:
        return {}
    return {(r['arm'], r['seed']): r for r in d.get('runs', [])}


def summarize(runs, seeds=SEEDS, arms=ARMS, borrows=BORROWS,
              floor=DELTA_FLOOR, erase_band=ERASE_BAND, steps=STEPS):
    by = {}
    for r in runs:
        by[(r['arm'], r['seed'])] = r['final_heldout_ce']
    const = _lc_v2_finals()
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
        # interaction vs the constant-lr half (lc-v2 artifact, descriptive)
        const_deltas = {}
        for s in seeds:
            cr = const.get(('control', s))
            br = const.get((borrow, s))
            if cr is not None and br is not None:
                cd = {t['step']: t['heldout_ce'] for t in cr['trace']}
                bd = {t['step']: t['heldout_ce'] for t in br['trace']}
                if steps in cd and steps in bd:
                    const_deltas[s] = cd[steps] - bd[steps]
        interaction = None
        if const_deltas:
            interaction = mean - sum(const_deltas.values()) / len(const_deltas)
        verdicts[borrow] = dict(
            final_deltas=final_deltas, mean_final_delta=mean, verdict=verdict,
            mean_delta_by_step=means_by_step,
            const_half_final_deltas={str(s): v for s, v in
                                     const_deltas.items()},
            schedule_interaction=interaction,
            delta_curves={str(s): {str(k): v for k, v in curves[s].items()}
                          for s in seeds})
    # plain-arch schedule replication on fresh seeds (descriptive)
    sched_rep = {}
    for s in seeds:
        w, c = by.get(('control', s)), const.get(('control', s))
        if w is not None and c is not None:
            cw = {t['step']: t['heldout_ce'] for t in
                  next(r for r in runs if r['arm'] == 'control'
                       and r['seed'] == s)['trace']}
            cc = {t['step']: t['heldout_ce'] for t in c['trace']}
            if steps in cw and steps in cc:
                sched_rep[str(s)] = cc[steps] - cw[steps]  # const - wsd,
                # same sign convention as lr-schedule-v1 (positive = WSD better)
    return dict(protocol_id=PROTOCOL_ID, seeds=list(seeds), arms=list(arms),
                schedule='wsd', warmup_end=WARMUP_END, decay_start=DECAY_START,
                steps=steps, batch=BATCH, t=T, lr=LR, floor=floor,
                eval_points=list(EVAL_POINTS),
                const_half_source=LC_V2_ARTIFACT,
                learning=verdicts,
                plain_arch_schedule_delta_480=sched_rep,
                finals={f'{a}_s{s}': by[(a, s)] for a in arms for s in seeds
                        if (a, s) in by},
                wall_hours=sum(r['wall_seconds'] for r in runs) / 3600.0,
                runs=runs,
                scope='tiny model, one corpus, 480 steps, fresh seeds, WSD — '
                      'schedule x borrow interaction question only')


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
