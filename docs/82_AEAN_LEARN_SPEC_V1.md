# AEAN-LEARN v1 — Training Readiness Specification (learn-readiness-v1)

Contract: `audit/learn_readiness_v1.json`.
Verifier: `PYTHONPATH=. python scripts/learn_readiness.py verify`.
Status: **specification only — no training authorized, none claimed.**

## Purpose

The goal's section 11 requires ten foundations BEFORE any
Qwen3.5-2B adaptation is even considered. This contract audits the
repository against that list and pins the result: **9 covered
(2 as simulation-only), 1 honestly partial**. The machinery was
already built in prior workstreams; this document binds it rather
than rebuilding it. (Updated same-day: the reward-hacking gap is now closed by `training/reward_probe.py`.)

## Prerequisite audit (all `[MEASURED]` via live gate probes)

| # | Goal prerequisite | Status | Machinery |
|---|---|---|---|
| 1 | Reliable trajectory schema | covered | `training/structured_gate.py` — ≥2 steps, finite obs/params/reward, action 0–10, SEC as-of provenance |
| 2 | Trusted environment observations | covered_sim | `env/economy.py` seeded sim + `training/collect.py` — obs from sim or hash-chained ledgers, never provider text |
| 3 | Independent graders | covered | `eval/rhi.grade` deterministic + `structured_gate` independent_review (reviewer≠teacher, supported, evidence_ids, validity window) |
| 4 | Reward definitions | covered_sim | `env/economy` reward channel; finite reward is a required field, never inferred from text |
| 5 | Replayable experiments | covered | `training_manifest` — seed + config sha256 + dataset sha256 + parent ckpt sha256; `status:not_run` |
| 6 | Dataset provenance | covered | `data_hygiene.preflight` required fields + `corpus_gate` hash-bound reviewed corpus |
| 7 | Leakage detection | covered | fingerprint + 8-shingle overlap vs protected eval texts; lexical-only limitation declared |
| 8 | Reward-hacking tests | covered (heuristic) | `training/reward_probe.py` — flags reward_without_effect, constant_action_variance, uniform_nonzero_reward, out-of-bounds rewards; limitation declared: cannot prove a reward is earned |
| 9 | Model versioning | covered | `aean.weights`/`training.pipeline` meta (weights_only-safe, tokenizer sha256) + `eval/track.py` freeze/verify pins |
| 10 | Regression tests | covered | `test_training_controls.py` (revocation mid-forward blocks optimizer, record-level rejection overrides file review) + `test_corpus_gate.py` |

## Comparison ladder (goal §11)

Each rung may only claim improvement over lower rungs under identical
cases and budgets:

| Rung | Arm | Status | Gate |
|---|---|---|---|
| 0 | frozen Qwen baseline | real-weight forward proven (Colab receipt); retokenized eval `[NOT RUN]` | eval closure needs weights-resident machine |
| 1 | frozen + harness | synthetic only — rhi-001 verified 1.000 scripted provider | rhi-002 real-weight replication |
| 2 | frozen + skills | machinery ready — `validate_saas_vendor_v1` promotable through `skill-contract-v1` | promoted-skill eval case |
| 3 | LoRA + same harness | spec only | rung-1 real pass + verified-pair corpus + operator compute authorization + reward-hacking closure |
| 4 | future RL candidate | spec only | all rung-3 gates + dedicated reward-hacking probe + per-set leakage re-screen |

## Deliberately NOT done

- No training run, no LoRA, no weight modification — `training_authorized`,
  `new_spending_authorized`, `weight_modification_authorized` all
  `false` in the contract and verified false.
- No "verified-pair corpus" assembled — requires real operator
  workflows, which require a consenting venture (still zero).
- Per-run reward-vs-causal-action audit deferred to rung 4 — the
  degenerate-pattern probe exists, but it is a heuristic screen,
  not proof that rewards are earned.

## Nearest next step

`rhi-002` (real-weight replication of rhi-001 via the Colab bundle
path) — the only gate standing between the current synthetic harness
result and a rung-1 claim.

## Files

- `audit/learn_readiness_v1.json` — binding contract
- `scripts/learn_readiness.py` — verifier
- `tests/test_learn_readiness.py` — 11 tests (contract + live gate probes)
