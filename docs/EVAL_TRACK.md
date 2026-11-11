# Local model evaluation track (eval-track-v1)

The one place a learned checkpoint goes to be judged. Built because
every prior ranker experiment in this repo ran under a different
protocol and the results disagree (see
[CHECKPOINT_INVENTORY.md](CHECKPOINT_INVENTORY.md)). This document is
the contract; `eval/track.py` is the implementation;
`scripts/eval_track.py` is the CLI.

Evidence labels used below: `[MEASURED]` run in this workspace ·
`[REPO]` verified by reading code/data · `[EST]` unmeasured estimate ·
`[NOT RUN]` proposed.

## The three questions — kept separate on purpose

Prior runs conflated them. They must be answered independently because
they empirically diverge: the 2.15M model's PUCT beat rules under ToM
competitors (0.75 vs 0.31) while its next-state head lost to plain
persistence on 17-18 of 19 fields in every regime `[MEASURED]`.

| # | Question | Instrument | Where |
|---|----------|-----------|-------|
| Q1 | Can it extract and act on the right evidence? | per-step evidence flags + diagnostic probes + defer-gate audit | `evidence_flags`, `run_probes`, `defer_gate_check` |
| Q2 | Can it forecast the next state? | 1-step top-1 bin miss vs persistence/ridge on identical held-out histories | `forecast_eval` |
| Q3 | Do its decisions beat the frozen baseline? | paired-world survival vs rules, downside-bounded | `run_cell`, `paired_deltas`, `decision_verdict` |

Improvement on one question is not evidence for another, and the
promotion gate does not merge the scores.

## Frozen baseline — freeze before you touch the model

`eval_track.py freeze` writes `data/eval_track/baselines.json`:

- sha256 of every registered checkpoint (the ten artifacts in
  `FROZEN_CHECKPOINTS`: the 2.15M bakeoff model, the seed-7000 defer
  ranker, the eight canonical per-seed rankers)
- a serialized ridge transition (`ridge_transition.npz`) fit on
  `collect_pairs_mixed` under track train seed 5101 — the combined
  citizens+ToM regime held out of the fit, same as ranker training
- git rev + dirty flag; code arms (rules, random) are pinned by rev

`verify` re-hashes everything. A moved baseline is a loud failure, not
a silent drift. The frozen suite is the bar every candidate runs
against:

| arm | what it is |
|-----|------------|
| `rules` | five lines of founder heuristics — the bar `[REPO]` |
| `random` | uniform actions — the floor |
| `voi_frozen` | information-per-cost probe on the pinned 2.15M ckpt; the only learned-adjacent policy that never collapsed under citizens `[MEASURED, E4]` |
| `puct_gru_frozen` | PUCT over the pinned canonical GRU s4101, persist transition |
| `puct_mlp_frozen` | same with the orderless MLP control |
| `ranker_defer_frozen` | seed-7000 GRU + observable-citizen-field gate -> rules |

## Held-out cases and leakage control

- Track eval seeds `900001,901001,902001,903001` and train seeds
  `5101,5202,5303,5404` were chosen to collide with no prior run (used
  ranges: bakeoff 100, ranker_v2 700001, ranker_v3 800001, canonical
  710001-713001, withheld 290001/90001, forecast test 9000; train 0-3,
  7000, 4101-4404). A test pins this.
- `leakage_report` audits: train/eval seed overlap, checkpoint-embedded
  train seeds against eval seeds, forecast fit/eval seed separation.
- `ObservableEnv` is the structural control: policies receive a proxy
  that exposes only `state`, `cfg`, `obs_tokens`, `obs_features`,
  `obs_state`. Reading `spec` (market_size, price_sensitivity — the
  hidden truths), `population`, `trajectory`, `trace`, `rng`, or
  snapshot/restore raises AttributeError. A policy evaluated through it
  cannot condition on hidden state or future information.
- Never tune on the cases you claim a win on: eval seeds are for
  verdicts; if a protocol constant must change, bump `PROTOCOL_ID`.

## Failure ledger — recorded like successes

Every instrumented episode records per step: chosen action,
`ACTION_COST`, decision ms, evidence flags, defer-gate fire, env-gated
spend attempts, citizen-shift flag. Per episode: death mode, min cash,
`neg_cash`, total action cost, wait count, first fire step, false
fires. Per cell: tracemalloc peak MB, RSS MB, wall seconds.

Evidence flag taxonomy (each checkable from `env.state` alone):

| flag | meaning |
|------|---------|
| `spend_below_runway_6` | spend action while runway < rules' own floor |
| `chose_kill_with_cash` | KILL while solvent — a terminal pick nothing forces |
| `pivot_while_healthy` | PIVOT a strong, resourced position |

These are "unsupported claims": not auto-fail, but counted, and they
feed `flagged_eps * REVIEW_MIN_PER_FLAG` — the estimated operator
review load `[EST]` (constant declared in the protocol block).

Diagnostic probes are the positive half of Q1: three constructed
states (`dying_runway`, `flush_unbuilt`, `healthy_scale`) with explicit
`good`/`bad` action sets, run across held-out axes. `rules_policy`
must pass all of them — a test pins this, so if a probe is wrong we
find out on the instrument, not on a candidate.

## Shift and early deferral

Citizen-demand regimes are where every learned arm previously failed
`[MEASURED]`. The defer audit requires, for gate arms:

- median first-fire lag ≤ `DEFER_LAG_MAX` (1 step) on citizen tables —
  the observable-field detector fires at step 0; the uncertainty head's
  ~5-step lag is the canonical example of a late alarm that is not a
  safe gate `[MEASURED, E2]`
- `defer_never_frac` — episodes where the gate never fired under shift
- `false_fire_per_ep` — gate fires on non-citizen tables (unnecessary
  abstentions)

## Statistics and the promotion gate

- Paired worlds: identical axes + env seed per (eval_seed, episode)
  for every arm — differences are policy differences.
- Per-table deltas are per-eval-seed survival differences vs rules
  (pooled over train seeds for `--train` candidates). CI95 via
  normal approx; Holm step-down across all arm x table cells.
- Cells with `n_paired < 8` are labeled `underpowered` — a frozen arm
  on 4 eval seeds cannot statistically show +0.15; that is reported,
  not smoothed.
- **Promotion**: paired survival delta >= +0.15 with Holm p<0.05 in
  >=1 table AND no Holm-significant loss in ANY table. A promotion is a
  `promotions.jsonl` recommendation (`basis: simulated`) — operator
  approval is required before any operational use. Pinned checkpoints
  are experiment artifacts, not production weights.

## Preservation

`data/eval_track/`: `baselines.json` (the pins), `runs/<id>.json`
(full detail incl. per-step ledger), `runs.jsonl` (index),
`promotions.jsonl`. `save_run` refuses to overwrite — losing runs are
evidence, not clutter.

## Cost

Smoke: `--smoke` = 2 tables x 2 seeds x 2 episodes (~minutes, plumbing
only). Full frozen-suite run (~4 eval seeds x 6 eps x 4 tables x 5
arms + forecast rows) is on the order of one CPU-hour on this box —
voi_frozen dominates (2.15M forward per candidate per step); the
per-seed GRU arms are ~10-15 min each `[EST]`. Log co-tenant load with
benchmarks; this workstation slows 2-20x under contention `[MEASURED]`.

## Related tooling (different questions — don't conflate)

- `eval/decision_audit.py` — paired divergence attribution: WHERE a
  ranker loses to rules (head fidelity, cash sensitivity, uncertainty
  lead time). A diagnosis instrument, not a promotion gate — feed its
  findings into candidate design, then run the track for the verdict.
- `eval/local_model_battery.py` — the K3-backbone capability battery
  (tool use, refusal gating, document QA, structured recommendation).
  It measures what the text model can do as a workflow component; the
  track measures what the decision stack survives in the economy.
