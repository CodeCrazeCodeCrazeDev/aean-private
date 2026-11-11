# 10 — Training and evaluation protocol

Experiment ID: **`awi-mech-v1`** — "compact model-construction vs fixed
models under an unseen mechanism." Phase-1 bounded task (mandate §21).
Written BEFORE final evaluation; acceptance criteria below are the
committed ones. Change the PROTOCOL id for any variant.

## 1. Hidden mechanism: settlement delay

New `EconomyConfig.settle_delay_months` (default 0 = identical legacy
dynamics, verified by test). When D>0, monthly revenue is NOT credited to
cash; it enters a receivables pipeline that pays out D months later:

    cash_t = cash_{t-1} + revenue_{t-D} - burn_t + action_effects + shocks

- Ground truth (delay D, queue contents) lives in the env trace `hidden`
  block — evaluator-visible, never in `obs_state`/`obs_features`/
  `obs_tokens` (19-field schema unchanged; asserted by test).
- No leakage: collector exposes only realized obs + raw ledger fields a
  firm would actually see (cash, billed revenue, burn). The learner never
  reads `spec`, `hidden`, or the receivables queue.

Why this mechanism: (a) it is the mandate's own ontology example (§7);
(b) it is an OMITTED VARIABLE, not a parameter shift — the repo's prior
negative result (shift-stat-v1: spec-param shifts leave no footprint
under a compensating policy) does not cover it; (c) it has a
conservation-law fingerprint: `cash_t - cash_{t-1} + burn_t - action_fx
= settled_inflow_t`, so residual analysis has something real to find.

## 2. Arms (all fit on identical collector output)

| Arm | Model | Data | Note |
|---|---|---|---|
| `persist` | PersistTransition | none | floor control |
| `stale` | RidgeTransition | D=0 train eps | Architecture A, fixed |
| `retrain_plain` | RidgeTransition | shifted probe eps | Architecture B: adapt without new structure |
| `oracle` | ConstructedTransition(d=3) | stale ridge + true mechanism | upper bound |
| `constructed` | ModelConstructor → SettlementDelay(d*) | shifted probe eps for scan+refit | Architecture C |
| `constructed_feat` | ridge + lag-d* revenue column | shifted probe eps | alternative composition (feature vs equation) |
| `pooled` | RidgeTransition | train+probe union | fair big-data retrain control (added post-null, 2026-11-08) |

Detector input: the first `--probe-episodes` shifted eval episodes;
evaluation on the REMAINING episodes (disjoint, so detection can't
memorize the eval set) + a D=0 control cell.

## 3. Mechanism library (finite grammar — mandate §5)

`SettlementDelay(d), d ∈ {0..6}`. Scored on the cash accounting residual:

    inflow_t = cash_t - cash_{t-1} + burn_t - spend_effect_t
    err(d)   = median |inflow_t - revenue_{t-d}|     (median = shock-robust)

transitions with action ∈ {RAISE, KILL} or env-gated excluded (inflow not
identifiable). `d* = argmin err`; promote iff `err(d*) ≤ err(0)·PROMOTE_MAX`
(PROMOTE_MAX=0.6) AND validation miss-rate improves AND mean-field miss
does not regress >5% relative. `d=0` IS a candidate: in-dist data must
select it (false-discovery control).

## 4. Metrics

Prediction (per eval transition, paired):
- cash-field bin miss-rate (primary), cash normalized MAE, mean-field miss
Decision (paired episodes, same axes+seeds per arm):
- survival rate and mean realized reward of `model_gated_policy`: rules
  heuristics where every spend action is additionally vetted by the arm's
  transition model — approve only if predicted cash stays > burn·floor
  through the settle horizon (3 steps, WAIT follow-ons)
- waste: months where the model approved a spend the env gate rejected
Cost: constructor scan time, fit time, inference µs/decision.

## 5. Seeds, splits, budget

- Train seeds: {0,1,2} × 24 eps × horizon 20 (D=0).
- Eval seeds: {10000,10001,10002,10003} × 16 eps × horizon 20 (D=3);
  first 8 eps = detector probe input, last 8 = prediction eval.
- Decision eval: {20000..20003} × 16 paired episodes/seed (D=3).
- Control: same shapes with settle_delay=0 → false-promotion rate.
- Total ≈ 2500 episodes of a cheap procedural env — CPU-minutes, no GPU,
  `torch.set_num_threads(1)` + OMP/MKL caps per AGENTS.md.

## 6. Acceptance criteria (precommitted; see doc 02)

SUPPORTED iff H-STRUCT ∧ H-COMPOSE ∧ H-DECIDE. Partial support reported
per hypothesis. NOT SUPPORTED if `retrain_plain` matches `constructed`
within CI — retain Architecture B and document what would reopen C.

## 7. Known limits

- `inflow` unidentifiable on RAISE months (res.amount hidden) → excluded;
  documented, not silently zero-filled.
- Regulatory shock months contaminate inflow → median estimator + note.
- lag>6 undetectable by grammar — a stated boundary, not a bug.
- Equivalence: receivables-stock vs lag-d revenue parameterizations are
  observation-equivalent here; we claim adequacy not identifiability.

## Amendment 2026-11-08 (post-null, exploratory additions)

After the preregistered gate decision metric measured a complete null
(diagnosis: rules_policy's own runway conservatism makes the model veto
never bind — 0/212 proposals differ, no cash-trough deaths), two
exploratory decision metrics were added and one arm:

1. `headroom` policy — spend SIZE set by predicted trough headroom
   (fracs {0.30,0.20,0.10,0.05}, largest whose predicted min cash clears
   the floor over horizon 4). This is the decision the mechanism
   actually governs.
2. `safety` classification — at captured spend proposals (env snapshot
   stored at collection), realized ground-truth label = replay action +
   3 WAITs, unsafe iff cash < burn·floor or death; arm verdict from its
   own predicted path. Reports accuracy + false-approve rate.
3. `pooled` arm — ridge on train+probe union.

These are marked EXPLORATORY in results; the gate null is retained as a
negative result. A confirmation run under a new protocol id on
untouched seeds is the planned next step.

## Protocol B — `awi-mech-v2` (precommitted 2026-11-08, before run)

Confirmation of the v1 result on untouched seeds plus sweeps, per
doc 16. Runner: `scripts/awi_mech_v2.py` → `data/awi_mech_v2.json`.

Seeds: train {10,11,12}, eval {30000–30003}, decision {40000–40003}
(v1 used {0,1,2}/{10000+}/{20000+} — no reuse).

Cells:
- delay sweep: D ∈ {2,3,4,6} at probe=10. D=3 is the replication cell.
- probe sweep: probe_episodes ∈ {4,10,20} at D=3 — the structure-vs-data
  crossover: does `constructed_feat`/`retrain_plain`/`gru_*` close the
  gap with more shifted evidence?
- substrate cells: citizens64 and tom2 at D=3, probe=10 — construction
  under micro-generated demand.

Arms: v1 set + `gru_probe` (GRU hid=64, ~38k params, trained on probe
records only) + `gru_pooled` (train+probe) — the memory-capable
"implicit construction" baseline at matched evidence budgets. GRU enters
prediction everywhere it is fit, and decision/safety suites at
probe≥10 cells + substrates.

Precommitted expectations to falsify:
1. Detection holds off D=3 (lags 2,4,6 recovered; reject at D=0).
2. constructed ≈ oracle at every D; constructed < stale AND pooled on
   cash miss.
3. constructed_feat / retrain_plain approach constructed only as probe
   size grows (crossover curve); if constructed wins at probe=4 AND at
   probe=20, explicit structure dominates the tested range.
4. If gru_pooled ≈ constructed, explicit construction is not needed —
   retain the GRU baseline instead (mandate §20.15).
5. Decision benefit replicates directionally (safety acc +, false-
   approve −; headroom reward ≥ stale, deaths ≤ stale) — sizes may
   differ; a reversal on ≥2 of {safety acc, false-approve, headroom
   reward} marks the v1 decision result non-replicating.
