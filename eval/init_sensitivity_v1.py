"""init-sensitivity-v1 — predeclared paired experiment, frozen before any
training result. Discriminator forced by learning-curve-v1's failed
replication check.

Background: v2 measured convs SUPPORTED at step 120 with seeds 11/23/37
(deltas +0.0415/+0.0232/+0.0716, mean +0.045). learning-curve-v1 — same
seeds, same data stream, same nominal regime — measured the OPPOSITE SIGN
at step 120 (mean -0.045). Forensics established two cross-era differences:
  (a) embed.weight init redraw: always-constructed depth-borrow params
      inserted before the scaled re-init shifted the embedding noise
      instance (all other 419 shared params bitwise identical);
  (b) the parallel session's refactor changed DEFAULT forward behavior:
      identical weights produce outputs differing by up to 0.35 even with
      all borrows off (root cause not yet line-localized; depth machinery
      itself verified inert when off).
Hypotheses:
  H1-fragile: the convs effect is init-instance noise at this scale — v2's
      uniform-positive was partly luck. Predicts fresh seeds do NOT
      replicate uniform positive at floor.
  H2-robust: the convs effect is real on the CURRENT architecture; the
      lc-v1 flip came from the behavior change (interaction), not noise.
      Predicts fresh seeds replicate positive-uniform at step 120.
Design: exactly the v2 convs arm pair (control vs short_convs), the v2
horizon (120 steps), the v2 verdict shape — but seeds 101/202/303, never
used in any prior experiment, on current working-tree code.
Verdict labels (frozen):
  REPLICATES:   delta(120) positive in all 3 seeds AND mean >= 0.02.
  CONTRADICTS:  mean < 0.005 OR any seed negative.
  WEAK:         uniform positive sub-floor.
"""
import json
import os
import time

PROTOCOL_ID = 'init-sensitivity-v1'
SEEDS = (101, 202, 303)
ARMS = ('control', 'convs')
STEPS = 120
BATCH = 2
T = 48
LR = 1e-3
AUX_WEIGHT = 0.5
MTP_WEIGHT = 0.1
EVAL_WINDOWS = 8
EVAL_POINTS = (1, 15, 30, 60, 90, 120)
DELTA_FLOOR = 0.02
ERASE_BAND = 0.005


def borrow_flags(arm):
    if arm == 'control':
        return {}
    if arm == 'convs':
        return dict(short_convs=True)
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
    return dict(arm=arm, seed=seed, final_heldout_ce=heldout_ce(),
                trace=trace, wall_seconds=time.perf_counter() - t0)


def _delta_curve(runs, seeds, borrow='convs'):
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


def summarize(runs, seeds=SEEDS, arms=ARMS, floor=DELTA_FLOOR,
              erase_band=ERASE_BAND, steps=STEPS):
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
            verdict = 'REPLICATES'
        elif mean < erase_band or any(v < 0 for v in vals):
            verdict = 'CONTRADICTS'
        else:
            verdict = 'WEAK'
        means_by_step = {}
        all_steps = sorted(curves[seeds[0]].keys())
        for st in all_steps:
            means_by_step[st] = sum(curves[s][st] for s in seeds) / len(seeds)
        verdicts['convs'] = dict(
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
                scope='tiny model, one corpus, 480 steps, from scratch — '
                      'learning-dynamics regime question only')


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
