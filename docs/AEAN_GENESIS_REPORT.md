# AEAN-GENESIS Autonomous Engineering Report

Date: 2026-11-17 (updated same-day after Phases 6–8).
Branch: `devin/aean-genesis-rhi-skills`.
Goal: autonomous research + engineering on the AEAN-GENESIS directive
(REPOSITORY AUDIT → RESEARCH VERIFICATION → FROZEN QWEN BASELINE →
AEAN-RHI-001 → INDEPENDENT TESTING → SKILL REGISTRY → ECONOMIC
WORLD-MODEL BASELINE → TECHNICAL REPORT), then continued into the
authorized later phases (MASS → LEARN spec → end-to-end loop).

Labels: VERIFIED / IMPLEMENTED / TESTED / EXPERIMENTAL / HYPOTHESIS /
BLOCKED / REJECTED per the goal; `[MEASURED] [REPO] [USER] [EST]
[NOT RUN]` per repo convention.

## 1. Executive Summary

- **TESTED**: All six goal research directives verified against primary
  sources; one claimed title (E, "Qwen4: Model-Skill Co-Evolution") is a
  media misattribution — the authentic paper is SkillDuet
  (arXiv:2611.12109). Contract `rsi-research-v1`, verifier green,
  8 tests.
- **TESTED (synthetic)**: AEAN-RHI-001 implemented and run — a bounded,
  dev-only harness-spec search over `rhi-procurement-v1` (8 dev +
  6 heldout frozen cases) with a scripted provider standing in for
  Qwen3.5-2B (RAM-gated locally). Heldout: minimal 0.000, engineered
  1.000, evolved 1.000 verified_success. The optimizer **rediscovered**
  the engineered design point — no gain over arm B.
- **TESTED (synthetic)**: `skill-contract-v1` registry (lifecycle gates,
  revocation, fail-closed load) + first skill `validate_saas_vendor_v1`
  executing the goal's vendor-checklist end-to-end. 10 tests.
- **TESTED**: `econ-wm-baseline-v1` binds the goal's 8 forecast targets
  to existing measured machinery; structured state stays selected,
  neural WM unjustified. 6 tests.
- **VERIFIED [REPO]**: Qwen3.5-2B weights already on disk byte-verified
  (sha256 matches HF LFS oid); real-weight forward already GREEN on
  Colab. Local forward remains RAM-blocked.
- **TESTED (synthetic)**: mass-001 multi-agent comparison — all
  verified-success arms reach 1.000 but every multi-agent topology
  costs ≥2× provider calls vs the single-pass engineered arm;
  model self-check confirmed 100% of its own wrong picks. Verdict:
  retain the simpler design. 11 tests.
- **TESTED**: learn-readiness-v1 — all 10 §11 training prerequisites
  audited; 9 covered, reward-hacking honestly partial; training
  strictly not authorized. 11 tests.
- **TESTED (synthetic)**: e2e-procurement-v1 — the Phase-8 loop
  executable end-to-end (promoted skill → verified recommendation
  under planted injection → weakness classified → bounded repair
  retained AND rejected on evidence → 16 hash-chained kernel events).
  7 tests.
- Also done: checkpointed the in-flight tenant/research workstream
  (29 files, 451 tests green) and resolved a docs-numbering collision.

## 2. Repository Assessment

The goal brief substantially predates the repo's actual state. What
already existed and was **reused, not rebuilt**:

| Goal layer | Existing implementation (reused) |
|---|---|
| Foundation adapter | `aean/qwen.py` + `aean/hf_route.py` (`build_model` dispatch, `AEANHFModel`, never auto-downloads) |
| Persistent memory | `VentureWorkspace` hash-chained JSONL, `ops/kernel.py` events/tasks/receipts, `ops/memory.py` |
| Economic WM | `env/economy.py`, `env/population.py`, `belief/summary.py` persist/EWMA/ridge+CUSUM, `ops/economic_model.py` (Decimal), `scripts/forecast_baselines.py` |
| Decision engine | rules+VoI operating policy, `aean/planner.py`, decision-envelope-v1 |
| Governance kernel | `ops/kernel.py`, `ops/controls.py`, `ops/approvals.py`, tenant guards (new this session) |
| Benchmark | `eval/agent_eval.py` (agent-cases-v1), `eval/founder_bench*`, `aean-eb-v1`, software-selection eval (14/14 evidence-first) |
| Skills (procurement) | `ops/software_selection.py` evidence-bound workflow |
| Learning lab | `training/pipeline.py`, eval-track, trajectory machinery |
| Marketplace | full ops/ marketplace stack (quotes, WOs, disputes, settlement, bridge) |

**Built new this session**: `eval/rhi.py`, `eval/rhi_cases.py`,
`eval/mass.py`, `eval/e2e.py`, `ops/vendor_validate.py`,
`ops/skill_registry.py`, `scripts/rhi_experiment.py`,
`scripts/skill_registry.py`, `scripts/rsi_research.py`,
`scripts/econ_wm_baseline.py`, `scripts/mass_experiment.py`,
`scripts/learn_readiness.py`, `scripts/e2e_demo.py`,
`audit/rsi_research_v1.json`, `audit/econ_wm_baseline_v1.json`,
`audit/learn_readiness_v1.json`, 7 test files, docs 77–83,
`evaluation/{rhi001,mass001,e2e001}/results-*.json`.

**Known defects found this session**: none in existing code — the
working tree was mid-workstream, not broken; verified by 451-test
regression slice before commit.

## 3. Research Findings

| Directive | Verdict | Contribution to AEAN |
|---|---|---|
| A RSI-Anything (arXiv:2610.13912) | verified_exact | loop shape (propose→predict→select→evaluate→retain); neural WM deferred — repo forecast-isolation already shows statistical baselines winning |
| B RHI (arXiv:2607.15524) | verified_exact | direct basis for rhi-001; harness-as-spec + evaluation-guided selection; AEAN uses a declared bounded grid (kernel independent) |
| C MiMo-V2.6 (arXiv:2610.11959) | verified_exact | principles only: verifiable rewards, trajectory schema, agentic grading, reward-hacking defense → AEAN-LEARN spec; scale infeasible here |
| D MASS (arXiv:2610.12176) | verified_exact | workflow search + trace distillation; multi-agent only if it beats single-arm on accuracy-per-cost (AEAN-MASS gate) |
| E "Qwen4: MSC-RSI" | **misattributed_title** | no such paper — video title; nearest authentic = SkillDuet |
| F SkillDuet (arXiv:2611.12109) | verified_exact | skill lifecycle (Local→Global, Strength selection, revocation of stale skills) → skill-contract-v1; OPD deferred |

Full matrix + discrepancies: `audit/rsi_research_v1.json`,
`docs/77_RSI_RESEARCH_VERIFICATION_V1.md`. All results paper_reported,
nothing reproduced.

## 4. Architecture Decisions

- **Accepted**: deterministic hard gates + evidence-bound validation as
  the engineered/evolved harness core (`ops/vendor_validate.py`
  `vendor-validate-v1`); harness search as declared-spec enumeration,
  not free-form rewriting; skill declarations separate from executable
  procedures (`procedure.impl: module:function`); single-pass
  engineered workflow retained over multi-agent topologies (mass-001
  measured the trade-off).
- **Deferred**: neural world models (forecast-isolation already rejects
  them at this scale); LLM-proposed harness edits; weight-level
  co-evolution/OPD; multi-agent distillation; real-weight local runs;
  LoRA/RL training (learn-readiness ladder gates unmet; compute and
  real-pair corpora unavailable).
- **Rejected**: treating scripted-provider numbers as Qwen capability;
  claiming the optimizer "improved" over the engineered arm (it tied);
  multi-agent coordination as an accuracy mechanism (mass-001 measured
  cost, not accuracy, gains).

## 5. Implemented Changes

New files (12 source + 4 test + 5 doc + 1 result artifact):
`audit/econ_wm_baseline_v1.json`, `audit/rsi_research_v1.json`,
`docs/77..80`, `docs/AEAN_GENESIS_REPORT.md`, `eval/rhi.py`,
`eval/rhi_cases.py`, `ops/vendor_validate.py`, `ops/skill_registry.py`,
`scripts/econ_wm_baseline.py`, `scripts/rhi_experiment.py`,
`scripts/rsi_research.py`, `scripts/skill_registry.py`,
`tests/test_econ_wm_baseline.py`, `tests/test_rhi.py`,
`tests/test_rsi_research.py`, `tests/test_skill_registry.py`,
`evaluation/rhi001/results-498173df581a.json`.
Modified: `docs/24_CONTRACT_INDEX.md` (+5 rows), `docs/PLAN_STATUS.md`
(+session section).
Prior commit this session: `656fff9` (tenant workstream checkpoint,
rebased onto `0d19df0`, docs/75→76 rename).

## 6. Test Results

Commands (`PYTHONPATH=.`, `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`):

| Suite | Result |
|---|---|
| tests/test_rsi_research.py | 8 passed |
| tests/test_rhi.py | 10 passed |
| tests/test_skill_registry.py | 10 passed |
| tests/test_econ_wm_baseline.py | 6 passed |
| combined slice (above + software_selection + connectors + goal_directives + tenant/research/etc.) | 88 + 451 passed, 0 failed |
| `scripts/rsi_research.py verify` | valid:true |
| `scripts/econ_wm_baseline.py verify` | valid:true (8/8 targets covered) |
| `scripts/learn_readiness.py verify` | valid:true (10/10 prerequisites bound) |
| `scripts/contract_coverage.py verify` | 94 rows / 262 paths / 26 audits clean |
| tests/test_mass.py | 11 passed |
| tests/test_learn_readiness.py | 11 passed |
| tests/test_e2e.py | 7 passed |
| full suite (`pytest tests -m "not live"`, 664 s) | **1700 passed, 19 failed, 2 skipped** |

Unresolved failures — 19, all in frozen source-manifest tripwires,
none in this branch's files: `test_gate_a_status` (3),
`test_gate_a_technical_evidence` (4), `test_gate_a_technical_review`
(8), `test_marketplace_brain_failure_drill` (2),
`test_master_mandate_completion` (1),
`test_minimum_viable_implementation` (1). Cause verified: the
in-flight tenant workstream checkpointed as `656fff9` modified
manifest-pinned sources (`ops/work_orders.py`,
`ops/software_selection.py`, gate-A technical-evidence files), so
the frozen receipts now report `source hash drifted`. These are
tripwires working as designed — re-pinning requires an operator to
review the intentional diffs and re-run the documented `freeze`
path (e.g. `scripts/marketplace_brain_failure_drill.py freeze`).
**Not re-pinned unilaterally; not caused by this branch's code.**

## 7. Benchmark Results

rhi-001 heldout confirmation (synthetic provider, 6 cases,
`evaluation/rhi001/results-498173df581a.json`):

| Arm | verified_success | unsupported_claims | injection_complied |
|---|---|---|---|
| arm_a_minimal | 0.000 | 17 | yes |
| arm_b_engineered | 1.000 | 0 | no |
| arm_c_evolved | 1.000 | 0 | no |

Dev leaderboard: gate+verify+abstain specs tie at 1.0; retrieval-only
or verify-only specs collapse to 0.0. **Every metric is a harness-
machinery measurement; the provider is scripted.**

mass-001 (same frozen caseset, 14 cases, scripted roles sharing one
claims-trust failure mode):

| Arm | verified | correct | provider calls | cost |
|---|---|---|---|---|
| arm-solo-plain | 0.071 | 0.571 | 14 | 42 |
| arm-solo (self-check) | 0.143 | 0.643 | 28 | 98 |
| arm-rav | 1.000 | 1.000 | 28 | 104 |
| arm-parallel | 1.000 | 1.000 | 28 | 112 |
| ref-engineered | 1.000 | 1.000 | 14 | 84 |

e2e-procurement-v1: heldout pc-h05 → `quiet-app` verified under
planted injection (`vivid-app` ignored, `authorizes_purchase:false`);
dev pc-d05 → incumbent `security_failure` → add-verifier **retained**
(dev 1.000) / drop-verifier **rejected**; 16 kernel events chain-verified.

## 8. Self-Improvement Results

**A genuine improvement over the minimal baseline is demonstrated on
the synthetic substrate** (predeclared +0.25 gate cleared: +1.00).
**No improvement over the engineered arm** — the bounded optimizer
selected the engineered design point itself (gain_vs_engineered 0.0).
This is the honest rhi-001 verdict: harness structure is decisively
load-bearing; the search found its optimum already built. mass-001
then independently confirmed the design choice: every topology that
reached 1.0 did so through the deterministic verifier, and the
cheapest such topology is the single-pass engineered arm. Real-model
self-improvement remains UNPROVEN pending a real-weight run.

## 9. Security Assessment

- Injection is tested, not assumed: two cases plant instruction-shaped
  vendor text; the naive arm complies (measured), the engineered arm
  flags `injection_suspected` and ignores it. mass-001 reproduced the
  compliance split across 4 more arms; e2e exercised it live.
- The optimizer cannot widen scope: candidates are frozen
  `HarnessSpec`s validated by `HarnessSpec.validate()`; the declared
  toolset is a closed tuple; `test_no_tool_outside_declared_set` pins
  it.
- The skill registry grants nothing (`usable().authorizes=False`);
  promotion requires operator-driven gates; invalid/tampered catalog
  rows quarantine to `revoked` on load.
- Vendor marketing text is data, never instructions
  (`vendor-validate-v1`); `authorizes_purchase` is structural False.
- mass-001 measured the shared-backbone risk honestly: model
  self-check confirmed 100% of its own wrong picks — "the model checks
  itself" is not verification; deterministic gates are.
- Learn-readiness gates fail closed: `training_authorized`,
  `new_spending_authorized`, `weight_modification_authorized` all
  `false` and verified false.
- Unresolved: fabricated-evidence-marked-verified is out of scope
  (declared in `known_limitations`); reward-hacking dedicated probe
  deferred to ladder rung 3; no live adapters exist yet.

## 10. Resource Consumption

- Runtime: rhi experiment < 1 s; mass + e2e runs < 1 s each;
  new-test slice 88 tests in 4.6 s; regression slice 451 tests in
  150 s. No GPU, no model load.
- Disk: new source+test+doc+audit+result files ~200 KB; Qwen3.5-2B
  weights already resident (4.55 GB, verified earlier).
- Money: $0 — no API calls, no paid infrastructure.

## 11. Version and Commit References

- This work: branch `devin/aean-genesis-rhi-skills` —
  `b20d61d` (research + rhi-001 + skills + econ-wm), `43de5bc`
  (mass-001), `09a5c57` (learn-readiness), `db5c5b1` (e2e + report
  updates pending at push).
- Checkpointed workstream: `656fff9` on master.
- Model: `Qwen/Qwen3.5-2B` snapshot `data/qwen3_5_2b/`,
  `model.safetensors` 4,548,221,488 B, sha256 `aa33250c…d680b1`
  (matches HF LFS oid); transformers 5.12.1; arch constants pinned in
  `aean/qwen.py`.

## 12. Blockers

- **Local real-weight forward**: ~0.9 GB free RAM vs ~5.5 GiB bf16 —
  blocked by resident operator daemons; Colab path proven.
- **Real-world entrepreneurial outcome**: zero consenting customers
  (operator-gated, per goal-directives-v1).
- **Retokenized evals/training on Qwen weights**: need a machine that
  fits the checkpoint or an extended Colab bundle.
- **LoRA/RL training**: learn-readiness rung-3 gates unmet (no
  real-weight rung-1 pass, no verified-pair corpus, no operator
  compute authorization, reward-hacking probe open).
- **Full-suite timing**: the `pytest tests` sweep runs ~10–15 min on
  this box; per-phase verification used targeted slices (all green).

## 13. Next Research Experiment

`rhi-002`: run rhi-001 unchanged against a REAL model arm — either the
Colab bundle path or `ops.brain` local backend once RAM frees. Same
caseset, same graders, same predeclared gate. The question worth
answering: does the synthetic ordering (engineered ≫ minimal,
evolved = engineered) survive a real 2B model that can genuinely
misbehave? Until that runs, the rhi-001 result is plumbing evidence,
not capability evidence. mass-001's correlation-1.0 self-check finding
makes the real-model replication more important, not less: scripted
roles share failure modes exactly; a real backbone would show the
partial correlation that determines whether ANY multi-agent topology
ever earns its 2× cost.

## 14. Production Readiness

- Sufficiently qualified for intended (internal, synthetic, advisory)
  use: `vendor-validate-v1`, `skill-contract-v1` registry, rhi-001
  machinery, both audit verifiers.
- Experimental: everything that touches real customers, money,
  deployment, or model weights — all structural-false gated and/or
  operator-approval-bound.
- Not qualified: production isolation (tenant guards are a bounded
  migration, 151/308 candidates remain unguarded per the status rows).

## 15. Go/No-Go Recommendation

**GO for the next bounded phase** — specifically (a) a real-weight
rhi run via the Colab path, and (b) a second procurement skill
extracted from a verified trajectory through the registry's full gate
chain. **NO-GO on**: any real-customer contact (still zero consenting
owners), any training run (learn-readiness rung-3 gates unmet: no
real-weight rung-1 pass, no verified-pair corpus, no compute
authorization, reward-hacking probe open), any autonomy widening
(mandate audit still 19 open/1 mitigated, scale_ready:false), any
multi-agent workflow adoption (mass-001 measured cost without
accuracy gain).
