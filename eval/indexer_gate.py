"""indexer-gate-v1 — predeclared paired experiment, frozen before any
training result.

Question: the loop transformer's lightning indexer is trained ONLY by an
auxiliary distillation loss — the discrete top-k selection admits no
gradient from the main next-token objective (a documented architectural
limit). indexer_gate is the cheap remedy: selected keys' attention
logits get log_sigmoid(indexer score) + log 2, so the score VALUE enters
the softmax and the indexer learns from the main loss while selection
stays discrete. Does that gradient path help — and can it substitute for
the distillation loss entirely?

Protocol (constants frozen before launch):
  seeds (11, 23, 37); 3 arms x 120 steps; batch 2, T=48, lr 1e-3;
  init_scheme='scaled' in every arm (the measured library-default
  calibration defect is not the variable under test); loop machinery in
  the v2-convert configuration (loop_passes=2, damp_gates=True);
  aux weight 0.5 where indexer_aux is on.
  arms:
    control    — aux distillation only (the substrate-upgrade baseline)
    gate_aux   — indexer_gate=True AND aux distillation
    gate_only  — indexer_gate=True, indexer_aux=False (can the gradient
                 path REPLACE distillation, not just add to it?)
  pairing: identical batch streams within each seed; same fixed 8 eval
  windows (rng 77777) as v1/v2/substrate; corpus sha256-pinned as before.
  indexer_gate adds zero parameters — all arms construct the same
  modules, so per-seed init is bitwise identical (pinned by test).
  gate_only's training loss omits the distillation term; the comparison
  metric is the SAME main-next-token heldout CE for every arm, so no arm
  is advantaged on an auxiliary objective it also optimizes.

Decision rule (frozen): per arm vs control, paired final heldout CE
delta (control − arm) per seed; positive = arm better. gate_aux is
GATE-SUPPORTED if the delta is positive on every seed with mean >= 0.02
nats, GATE-HARMED if negative on every seed with mean magnitude >= 0.02,
GATE-NEUTRAL otherwise. gate_only uses the same deltas for a
SUBSTITUTION read (descriptive): holds if every delta > -floor, i.e.
the gradient path alone stays within the noise band of the aux-trained
control — equivalence cannot be proven by a sign rule, so this is
recorded as descriptive evidence, not a SUPPORT verdict. Artifact
schema: gate_only carries verdict='DESCRIPTIVE', the uniform-sign read
in sign_read, and the noise-band decision in substitution_holds.

Scope (frozen): tiny model, one corpus, 120 steps — the cheap tiny-scale
version of the mechanism only. A NEUTRAL does not refute donor-scale
value; a SUPPORTED still needs the conversion-regime retest before
adoption.
"""
import json
import os
import time

PROTOCOL_ID = 'indexer-gate-v1'
SEEDS = (11, 23, 37)
ARMS = ('control', 'gate_aux', 'gate_only')
STEPS = 120
BATCH = 2
T = 48
LR = 1e-3
AUX_WEIGHT = 0.5
EVAL_WINDOWS = 8
EVAL_EVERY = 30
DELTA_FLOOR = 0.02


def borrow_flags(arm):
    """Behavioral flags per arm — nothing else differs. indexer_gate
    activates an already-constructed path (no new parameters), so
    per-seed init is bitwise identical across arms (pinned by test)."""
    if arm == 'control':
        return {}
    if arm == 'gate_aux':
        return dict(indexer_gate=True)
    if arm == 'gate_only':
        return dict(indexer_gate=True, indexer_aux=False)
    raise ValueError(f'unknown arm {arm}')


def arm_config(arm):
    from dataclasses import replace
    from eval.loop_ablation_v2 import base_config
    cfg = base_config()          # scaled init, aux on, tiny preset
    return replace(cfg, loop_passes=2, damp_gates=True, **borrow_flags(arm))


def train_arm(seed, arm, train, heldout, steps=STEPS, batch=BATCH, t=T,
              lr=LR, aux_weight=AUX_WEIGHT,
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
    for step_i in range(steps):
        offs = stream[step_i]
        x = torch.tensor([[b for b in train[o:o + t]] for o in offs],
                         dtype=torch.long)
        logits = model(x[:, :-1])
        lm = F.cross_entropy(logits.reshape(-1, logits.shape[-1]),
                             x[:, 1:].reshape(-1))
        loss = lm + aux_weight * model.indexer_aux_loss()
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
    for test_arm in ('gate_aux', 'gate_only'):
        if any((test_arm, s) not in by or ('control', s) not in by
               for s in seeds):
            continue          # partial runs (smoke/in-flight) — no verdict yet
        deltas = {s: by[('control', s)] - by[(test_arm, s)] for s in seeds}
        vals = list(deltas.values())
        mean = sum(vals) / len(vals)
        if all(v > 0 for v in vals) and mean >= floor:
            sign = 'uniform_positive_above_floor'
        elif all(v < 0 for v in vals) and -mean >= floor:
            sign = 'uniform_negative_above_floor'
        else:
            sign = 'mixed_or_below_floor'
        if test_arm == 'gate_aux':
            verdict = {
                'uniform_positive_above_floor': 'GATE-SUPPORTED',
                'uniform_negative_above_floor': 'GATE-HARMED',
                'mixed_or_below_floor': 'GATE-NEUTRAL',
            }[sign]
            entry = dict(deltas_per_seed=deltas, mean_delta=mean,
                         verdict=verdict)
        else:
            # gate_only is the substitution probe: the frozen protocol
            # explicitly makes it descriptive, so a uniform positive sign
            # read must not be relabeled as a SUPPORT verdict here.
            entry = dict(deltas_per_seed=deltas, mean_delta=mean,
                         verdict='DESCRIPTIVE', sign_read=sign)
            # substitution read (descriptive): the gradient path alone
            # holds the indexer's training signal if it stays within the
            # noise band of the aux-trained control on every seed.
            entry['substitution_holds'] = all(v > -floor for v in vals)
        borrows[test_arm] = entry
    return dict(protocol_id=PROTOCOL_ID, seeds=list(seeds), arms=list(arms),
                steps=STEPS, batch=BATCH, t=T, lr=LR, floor=floor,
                borrows=borrows,
                finals={f'{a}_s{s}': by[(a, s)] for a in arms for s in seeds
                        if (a, s) in by},
                wall_hours=sum(r['wall_seconds'] for r in runs) / 3600.0,
                runs=runs,
                scope='tiny model, one corpus, 120 steps, from scratch — '
                      'cheap tiny-scale version of the mechanism only')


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
