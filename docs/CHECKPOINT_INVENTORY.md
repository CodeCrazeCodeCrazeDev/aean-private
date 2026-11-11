# Checkpoint inventory + model-vs-rules verdict (as of 34e98ca)

## Trained weights on disk

| Checkpoint | Params | Trained on | Dated | Withheld-case result |
|---|---|---|---|---|
| bakeoff_ckpt.pt | ~2.15M (KDA backbone + heads) | env episodes, bakeoff corpus | Oct 13 | PUCT beats rules only under ToM (0.75 vs 0.31); ties in-dist; collapses under citizens (0.06 vs 0.38) |
| bakeoff_ckpt_19f.pt / ckpt_19f.pt | ~2.15M | same + 19-field variant | Oct 14 | same profile |
| ranker_v2.pt / ranker_v3.pt | ~105k GRU | obs+action sequences | Oct 24 | v2: DEMOTED — falsifier hit. v3: promoted on 9 episodes, weak n |
| ranker_defer_frozen.pt | ~105k GRU | same, frozen eval protocol | Oct 24 | **lost to rules on withheld seeds** (below) |

## Withheld-case comparison (ranker_defer, eval_seeds 290001/291001 — frozen weights, separate train seed)

| Regime | Rules | GRU ranker | Verdict |
|---|---|---|---|
| in_distribution | 0.92 | 0.67 | rules win |
| shifted_tom | 0.83 | 0.50 | rules win |
| shifted_citizens | 0.58 | 0.58 | tie |
| shifted_both | 0.50 | 0.50 | tie |

E3's earlier ToM edge (0.75 vs 0.31) does not replicate under the
frozen-checkpoint withheld-seed protocol — the strongest clean
comparison available says **no learned checkpoint beats rules**.

## Canonical rerun (canonical-verdict-v1, Nov 2026)

`scripts/canonical_verdict.py`, `data/canonical_verdict.json`, 79 min
CPU. The one frozen protocol the rules-vs-ranker question is decided
under: 4 fresh independent training seeds (4101/4202/4303/4404 —
network init AND data both vary), 4 withheld eval seeds
(710001-713001) never used for training or tuning, 6 paired episodes
per eval seed on all four regimes, horizon 24, PUCT sims=16 depth=2,
persist transition. Metrics: survival + P(cash<0) downside bound +
min-cash, paired deltas vs rules with Holm correction across all
learned cells.

Paired survival delta vs rules (16 cells per arm·table):

| arm | in-dist | ToM | citizens | both | verdict |
|---|---|---|---|---|---|
| ranker_gru | -0.10 (ns) | -0.07 (ns) | **-0.31 LOSS** | **-0.26 LOSS** | collapses under citizen demand |
| ranker_mlp | **-0.11 LOSS** | **+0.21 WIN** | **-0.32 LOSS** | **-0.33 LOSS** | mixed — not promotable |
| ranker_defer | -0.10 (ns) | -0.07 (ns) | +0.00 exact | +0.00 exact | gate defers to rules; wins nowhere |
| ranker_defer_frozen | -0.04 (ns) | -0.04 (ns) | +0.00 exact | +0.00 exact | documented verdict replicates |

- Training-seed instability confirmed: seed 4202's GRU died on every
  in-dist episode (delta -0.375); the other three seeds tied rules.
- The MLP's ToM win (+0.21, p_holm<0.001) inverts E3's "sequence
  position carries the signal" reading — on this protocol the
  orderless model did better where adaptive rivals were concerned,
  and it still collapsed everywhere citizens drove demand.
- Citizen regimes remain the bottleneck: the only learned-arm survival
  at rules level there comes from deferring to rules, not from the
  learned heads.

**Verdict: NO-ADVANCE — no arm promotes; operating policy stays
rules + VoI probe.** Per-seed checkpoints preserved at
`data/canonical_ranker_{gru,mlp}_s{4101,4202,4303,4404}.pt`.

## Training-target audit + measured decision cost

Label audit of `training/ranker_pretrain.py` [REPO]: the `policy`
head is behavior-cloned on the corpus policy's recorded action type —
an imitation target of the scripted-founder/random mixture, **not** an
optimal-policy label. `value` is a TD bootstrap `r + γV(next)` with no
advantage normalization or replay checks. `reward` is plain MSE on the
env reward. `uncertainty` is MSE against the model's *own* realized
absolute reward error — self-calibration that can stay overconfident
on exactly the novel regimes it should flag. None of these are defects
to patch silently; they are why head outputs need decision-level
validation before use.

Measured per-decision latency on this box (canonical run) [MEASURED]:
rules ~0.005 ms; ranker_mlp ~50-200 ms; ranker_gru ~140-850 ms;
ranker_defer ~1-2 ms where the citizen gate fires (it *is* rules
there) and same-as-gru elsewhere. Model parameter cost: GRU/MLP
rankers ~40-105k params vs the 2.15M AEANModel (excluded from this
verdict — a separate, more expensive experiment).

## Ledger reconciliation (Nov 2026)

`ops/jsonl_bridge.py` imports a `VentureWorkspace` JSONL into the
kernel SQLite store as **draft** reports + artifacts pointing back to
`file#hash`; the JSONL stays authoritative, importing never verifies,
and re-import is idempotent. `data/ventures/reply-time.jsonl` (9
events, hash chain verified) is imported into
`data/ops-venture-import.db`; `reconcile()` reports 0 missing
artifacts and 0 auto-verified reports [MEASURED].

## Decision (per the predeclared stop rule)

At canonical-verdict-v1, nothing learned beat rules by ≥0.15 survival
in any regime on withheld cases → the learned-core line was stopped
and operating policy stayed rules + VoI probe. The checkpoints are
kept as experiment artifacts with their evaluation history — not as
production weights.

**Update (2026-11-05/06, supersedes "stopped"):** the later
`ranker-ordering-v1` experiment (pairwise supervision, rank_weight 0.6)
produced `trt_w06_defer`, which cleared the frozen promotion rule
twice — canonical eval seeds +0.39 paired survival on shifted_tom
(Holm p<0.001), fresh eval seeds 730001+ +0.21 (Holm p<0.001)
(`data/ranker_ordering_eval_defer.json`,
`data/ranker_ordering_eval_defer_repl.json`). Scope is narrow: the win
exists only under ToM competitors; under citizen demand the arm
defers to rules by construction (exact +0.00 ties — a gate property,
not learned competence). The eval-track runs
(`data/eval_track/runs/`, protocol eval-track-v1, different constants:
2 episodes/table, eval_seeds 900001+) all report NO-ADVANCE — a
different protocol, not a contradiction. Current position: **one
narrow simulator arm is promoted for ToM-regime decisions; for any
real-world decision the operating policy remains rules + VoI probe,
and no learned checkpoint is production weight.**

## Authoritative pins (Nov 2026)

`data/eval_track/baselines.json` (written by
`scripts/eval_track.py freeze`, checked by `verify`) now hash-pins
every checkpoint listed above plus the serialized ridge transition —
this inventory documents history; the registry is what the eval track
actually enforces. A checkpoint whose hash changes is a moved baseline
and `verify` fails loudly. See [EVAL_TRACK.md](EVAL_TRACK.md).

## Improvement path (from the three options)

1. **Better evidence handling** — chosen. The ops layer (scoped
   memory, receipts, premise staleness, monitors) is where measurable
   reliability is still being built. This is unglamorous and is the
   honest next dollar.
2. **Existing pretrained model** — defensible only for drafting /
   research (with provider audit + budget caps), never as the
   decision core on this laptop.
3. **Targeted training** — not justified. The withheld evidence says
   the current learned components don't beat rules; more compute on
   the same formulation repeats the loss.
