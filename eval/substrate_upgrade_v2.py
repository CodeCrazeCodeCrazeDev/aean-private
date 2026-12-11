"""substrate-upgrade-v2 — predeclared paired experiment, frozen before any
training result. Tier-2 donor borrows, same regime/pairing/metric as
substrate-upgrade-v1 (frozen there; only the arm set and this paragraph
differ). arms:
    control    — all borrows off
    attnres    — attnres=True only (K3-derived pass-2 read path)
    convs      — short_convs=True only (Inkling kernel-4 causal convs)
    combined   — both on
Decision rule identical to v1: per-borrow paired final heldout CE delta,
sign-uniform across seeds + 0.02-nat floor, combined descriptive.
Scope identical to v1 plus: convs start random-init (no donor ablation
exists [external]) — the arm tests the borrow as-shipped, not an idealized
variant. NOTE: v2 module copies v1 harness functions verbatim — frozen
snapshot discipline; shared edits must not retro-edit v1.
"""
import json
import os
import time

PROTOCOL_ID = 'substrate-upgrade-v2'
SEEDS = (11, 23, 37)
ARMS = ('control', 'attnres', 'convs', 'combined')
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
    """Behavioral borrow flags per arm — nothing else differs."""
    if arm == 'control':
        return {}
    if arm == 'attnres':
        return dict(attnres=True)
    if arm == 'convs':
        return dict(short_convs=True)
    if arm == 'combined':
        return dict(attnres=True, short_convs=True)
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
    for borrow in ('attnres', 'convs'):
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
