"""substrate-upgrade-v4 — predeclared paired experiment, frozen before any
training result. Tier-3 donor borrows, same regime/pairing/metric as
substrate-upgrade-v1 (frozen there; only the arm set and this paragraph
differ). NOTE on protocol identity: substrate-upgrade-v3 is the separate
attnres input-dependence discriminator (attnres_mode='dca' — is v2's
attnres-NEUTRAL because depth-mixing is useless or because the query was
input-INdependent?). THIS protocol tests the DeepCrossAttention paper's
actual mechanism — GRN-v3 composition of attention inputs over bounded
depth slots — plus the Model Carving paper's structural mechanisms, which
v3's 2-source pass-2 read path does not cover. Complementary, not a rerun.
arms:
    control    — all borrows off
    dca        — dca=True only (GRN-v3 attention-input composition)
    carve      — carve=True only (write gates + bounded dense connections)
    combined   — both on
Decision rule identical to v1: per-borrow paired final heldout CE delta,
sign-uniform across seeds + 0.02-nat floor, combined descriptive.
Scope identical to v1 plus the borrow-specific honest boundaries below.

DONORS (external, unverified here):
  * DeepCrossAttention — Heddes et al. 2025, arXiv:2502.06785 (ICML'25).
    Donor evidence: same quality up to 3x faster training; benefit LARGEST
    at narrow width (width 64: -2.82 PPL vs transformer; width 1024: -0.39).
    The tiny preset is width 128 — the regime where the donor predicts the
    largest effect, and the benefit is a training-efficiency effect,
    measurable inside a 120-step run. GRN-v3 input-dependent depth mixing
    reproduces the standard residual stream at init (donor's claim, pinned
    approximately here by test at 6.3e-07 max deviation).
  * Model Carving — Zheng & Sharma 2026, arXiv:2611.27962. Donor evidence:
    at equal training compute carved models match full-depth quality with up
    to 34% fewer inference FLOPs; the quality side comes mostly from REMOVAL
    efficiency — the donor's no-removal ablation matches DenseFormer-style
    controls. THIS HARNESS IS ISO-STEP: removal/pressure machinery cannot
    operate (donor constants: pressure starts update 340, removal every 300,
    exponent fit ~update 1400 — all beyond STEPS=120) and is NOT
    implemented. The carve arm therefore tests ONLY the two structural
    mechanisms (rms-normalized gated writes init 0.1, bounded dense
    connections) — donor evidence predicts at best quality-neutral, so a
    positive CE verdict would be surprising and a NEUTRAL verdict does NOT
    refute the donor. An iso-FLOP harness with the pressure machinery is the
    correct future test of the removal claim.

ADAPTATIONS (documented on the config flags in aean/loop_transformer.py):
  * dca: MLA shape forces ONE shared KV mixture (K and V cannot be composed
    independently — they share the kv_down latent); the FFN-input
    composition shown in the donor's block figure is not separately ablated
    in the paper and is not implemented; queries and KV compose attention
    inputs only — the donor's named mechanism ("GRNs dynamically compose
    attention inputs"). Stored pass deltas are rescaled by the damp-gate
    betas so the slot sum keeps reconstructing the stream across the loop
    write-backs. w-bar parse: per-slot scalar relu(<w_j, G_j>) broadcast
    over features. Distinct from substrate-upgrade-v3's attnres_mode='dca':
    that arm makes the 2-source pass-2 mixture query input-dependent; this
    arm recomposes WHAT the sublayers receive from the whole depth history.
  * carve: gates train inside the shared AdamW (donor uses a separate Adam
    at the same 1e-3 scale — no meaningful difference at 120 steps); row
    constraints are applied at use time, equivalent to the donor's
    post-update projection for the forward computation; connection states
    are recorded as-computed without retro-applying damp rescaling.

Descriptive-only (predeclared, no decision rule): final carve gate
statistics (mean/min/max over executions and sublayers) and DCA b-matrix
mean absolute deviation from the ones-init plus w mean magnitude — do the
depth mixtures and write gates move in 120 steps at all.

NOTE: v4 module copies v2 harness functions verbatim — frozen snapshot
discipline; shared edits must not retro-edit v1/v2/v3.
"""
import json
import os
import time

PROTOCOL_ID = 'substrate-upgrade-v4'
SEEDS = (11, 23, 37)
ARMS = ('control', 'dca', 'carve', 'combined')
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
    if arm == 'dca':
        return dict(dca=True)
    if arm == 'carve':
        return dict(carve=True)
    if arm == 'combined':
        return dict(dca=True, carve=True)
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
    with torch.no_grad():
        descriptive = dict(
            carve_gate_mean=float(model.carve_g.mean()),
            carve_gate_min=float(model.carve_g.min()),
            carve_gate_max=float(model.carve_g.max()),
            dca_b_mean_abs_dev=float((model.dca_b - 1.0).abs().mean()),
            dca_w_mean_abs=float(model.dca_w.abs().mean()))
    return dict(arm=arm, seed=seed, final_heldout_ce=heldout_ce(),
                trace=trace, wall_seconds=time.perf_counter() - t0,
                descriptive=descriptive)


def summarize(runs, seeds=SEEDS, arms=ARMS, floor=DELTA_FLOOR):
    by = {}
    for r in runs:
        by[(r['arm'], r['seed'])] = r['final_heldout_ce']
    borrows = {}
    for borrow in ('dca', 'carve'):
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
                scope='tiny model, one corpus, 120 steps, iso-step — cheap '
                      'tiny-scale structural mechanisms only; carve pressure/'
                      'removal untestable at this scale by donor constants')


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
