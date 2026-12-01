# EECLA Phase 0 — limitation audit (reproduced, source-backed)

Branch `devin/mdp-implementation-ucr`. Each connection traced in source.

## Connection classification

| Path | Class | Evidence |
|---|---|---|
| env observation → `WorldSystem.step` → sandbox decision | verified | `aean/worldsystem.py` `step()` — `env.obs_tokens()`, `sandbox_decide` `[REPO]` |
| decision → gated execution → realized obs | verified-synthetic | `env.step()` only when `commit_execute and cert.commit`; `substrate="synthetic_economy"` `[REPO]` |
| realized obs → prediction-error ledger | verified | `self.errors.observe_realized` `[REPO]` |
| realized obs → belief ledger | verified | `self.beliefs.update("world_model_cash_accuracy", …)` `[REPO]` |
| venture outcomes → decision adjustment | verified | OD channel: `confirm_result` → `evidence_adjustment` 4/4 `[MEASURED]` |
| **outcome records → training examples** | **MISSING** | `collect_pairs` supervises only from env-generated episodes (`scripted_founder` + explore_frac); venture `outcomes` events are never read by `training/` `[REPO]` |
| **operational experience → neural weight update** | **MISSING** | `step()` docstring: "does not call an optimizer or update neural weights" `[REPO]` |
| candidate training → independent eval → promotion | partial | `eval/track.py` promotion gate + Holm + non-inferiority exist; no experience-generated candidate has ever entered it `[MEASURED]` |
| qualified candidate → operational provider | missing | promotion is advisory; no provider-version swap path exists `[REPO]` |
| real-world outcomes | blocked-external | `real_world_evidence: none` on all capability rows; ECA Gate A unsigned `[REPO]` |

## Answers to the ten questions

1. Observations originate in the synthetic `EconomyEnv` (or operator-input records) — no live feed.
2. Actions selected by `sandbox_decide` cert / `puct_*` / `rules` policies.
3. Outcomes recorded in venture JSONL `outcomes` events + `self.errors` ledger.
4. All outcomes are synthetic or operator-input; none independently verified commercial.
5. Outcome records do **not** become training examples.
6. No neural parameters modified by the operational loop.
7. Only `pretrain_wm`/`pretrain_ranker` modify weights, offline only.
8. Training is never triggered by operational experience.
9. Candidate eval machinery exists (`eval/track.py`) but no experiential candidate has run through it.
10. No qualified candidate has returned to operational inference — no swap path exists.

**Reproduced verdict: the audit's claim is CORRECT — AEAN records prediction
error and beliefs but has no experience→training link. The verified chain
ends at decision adjustment, not weight modification.**
