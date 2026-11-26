"""substrate-upgrade-v1 — predeclared paired experiment, frozen before any
training result.

Question: do the Tier-1 donor borrows help the architecture when trained
from scratch at tiny scale? Each borrow answers a MEASURED problem in this
repo (init calibration; heuristic router balancing; step-starved training
signal), and each arm isolates one borrow so attribution stays clean.

Regime decision (frozen, justified pre-results): FROM-SCRATCH training, not
the v2 conversion regime — embed_norm is an init/calibration mechanism and
inserting normalization into an already-trained network would test the
shock, not the borrow. Bitwise-identical initialization pairing is exact
because all borrow modules are always constructed: arms differ only in
whether the config FLAGS are on, and flags-off modules are inert identity/
unused paths. quantile/mtp are regime-agnostic; nothing about the
from-scratch choice favors them.

Protocol (constants frozen before launch):
  seeds (11, 23, 37); 5 arms x 120 steps; batch 2, T=48, lr 1e-3,
  indexer aux weight 0.5 in every arm (the indexers must train in all
  arms or sparse attention is random-access); init_scheme='scaled' in
  every arm (the measured library-default calibration defect is not the
  variable under test); loop machinery in the v2-convert configuration
  (loop_passes=2, damp_gates=True) so the borrows are tested on the
  architecture as diagrammed — the loop itself is not the variable.
  arms:
    control    — all borrows off
    embnorm    — embed_norm=True only
    quantile   — router_mode='quantile' only
    mtp        — mtp=True only (mtp_weight 0.1 added to the training loss)
    combined   — all three on
  pairing: identical batch streams within each seed; same fixed 8 eval
  windows (rng 77777) as v1/v2; corpus sha256-pinned as in v1/v2.
  mtp note: the mtp arm's training loss includes the MTP auxiliary — the
  comparison metric is the SAME main-next-token heldout CE for every arm,
  so the aux-heavy arm is not advantaged on its own auxiliary objective.

Decision rule (frozen): per borrow arm vs control, paired final heldout
CE delta (control − arm) per seed; positive = borrow helps. Borrow is
SUPPORTED if the delta is positive on every seed with mean >= 0.02 nats,
HARMED if negative on every seed with mean magnitude >= 0.02, NEUTRAL
otherwise. Each borrow judged independently; the combined arm is
descriptive (interaction effects are not isolated by this design).
iso-step, not iso-FLOP: mtp costs slightly more compute per step; the
asymmetry is predeclared and wall-clock recorded.

Scope (frozen): tiny model, one corpus, 120 steps — supports or deletes
the cheap tiny-scale version of each borrow only. A NEUTRAL at this scale
does not refute donor-scale evidence [external]; a SUPPORTED still needs
the conversion-regime and interaction retest before adoption.
"""
import json
import os
import time

PROTOCOL_ID = 'substrate-upgrade-v1'
SEEDS = (11, 23, 37)
ARMS = ('control', 'embnorm', 'quantile', 'mtp', 'combined')
STEPS = 120
BATCH = 2
T = 48
LR = 1e-3
AUX_WEIGHT = 0.5
MTP_WEIGHT = 0.1
EVAL_WINDOWS = 8
EVAL_EVERY = 30
DELTA_FLOOR = 0.02


def borrow_flags(arm):
    """Behavioral borrow flags per arm — nothing else differs. The flags
    only activate always-constructed modules, so per-seed init is bitwise
    identical across arms (pinned by test)."""
    if arm == 'control':
        return {}
    if arm == 'embnorm':
        return dict(embed_norm=True)
    if arm == 'quantile':
        return dict(router_mode='quantile')
    if arm == 'mtp':
        return dict(mtp=True)
    if arm == 'combined':
        return dict(embed_norm=True, router_mode='quantile', mtp=True)
    raise ValueError(f'unknown arm {arm}')


def arm_config(arm):
    from dataclasses import replace
    from eval.loop_ablation_v2 import base_config
    cfg = base_config()          # scaled init, aux on, tiny preset
    return replace(cfg, loop_passes=2, damp_gates=True, **borrow_flags(arm))


def train_arm(seed, arm, train, heldout, steps=STEPS, batch=BATCH, t=T,
              lr=LR, aux_weight=AUX_WEIGHT, mtp_weight=MTP_WEIGHT,
              eval_every=EVAL_EVERY, n_eval=EVAL_WINDOWS, progress=None):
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
        if (step_i + 1) % eval_every == 0 or step_i == 0:
            trace.append(dict(step=step_i + 1, heldout_ce=heldout_ce(),
                              train_lm=lm.item()))
        if progress:
            progress(arm, seed, step_i + 1, steps)
    return dict(arm=arm, seed=seed, final_heldout_ce=heldout_ce(),
                trace=trace, wall_seconds=time.perf_counter() - t0)


def summarize(runs, seeds=SEEDS, arms=ARMS, floor=DELTA_FLOOR):
    by = {}
    for r in runs:
        by[(r['arm'], r['seed'])] = r['final_heldout_ce']
    borrows = {}
    for borrow in ('embnorm', 'quantile', 'mtp'):
        if any((borrow, s) not in by or ('control', s) not in by for s in seeds):
            continue          # partial runs (smoke/in-flight) — no verdict yet
        deltas = {}
        for s in seeds:
            deltas[s] = by[('control', s)] - by[(borrow, s)]
        signs = list(deltas.values())
        mean = sum(signs) / len(signs)
        if all(v > 0 for v in signs) and mean >= floor:
            verdict = 'BORROW-SUPPORTED'
        elif all(v < 0 for v in signs) and -mean >= floor:
            verdict = 'BORROW-HARMED'
        else:
            verdict = 'BORROW-NEUTRAL'
        borrows[borrow] = dict(deltas_per_seed=deltas, mean_delta=mean,
                               verdict=verdict)
    combined = {s: by[('control', s)] - by[('combined', s)] for s in seeds
                if ('control', s) in by and ('combined', s) in by}
    cmean = (sum(combined.values()) / len(combined)) if combined else float('nan')
    return dict(protocol_id=PROTOCOL_ID, seeds=list(seeds), arms=list(arms),
                steps=STEPS, batch=BATCH, t=T, lr=LR, floor=floor,
                borrows=borrows, combined_descriptive=dict(
                    deltas_per_seed=combined, mean_delta=cmean),
                finals={f'{a}_s{s}': by[(a, s)] for a in arms for s in seeds
                        if (a, s) in by},
                wall_hours=sum(r['wall_seconds'] for r in runs) / 3600.0,
                runs=runs,
                scope='tiny model, one corpus, 120 steps, from scratch — '
                      'cheap tiny-scale version of each borrow only')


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
    return summarize(runs, seeds=seeds, arms=arms)
