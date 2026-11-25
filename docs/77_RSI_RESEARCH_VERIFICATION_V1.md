# RSI research verification v1

Date: 2026-11-17. Contract: `rsi-research-v1`.
Machine record: `audit/rsi_research_v1.json`.
Verifier: `scripts/rsi_research.py`.
Executable checks: `tests/test_rsi_research.py` (8 tests).

## Outcome

All six research directives named in the AEAN-GENESIS goal resolve to
real primary sources, checked against arXiv/publisher pages on
2026-11-17. One title (directive E) is a media misattribution and is
recorded as a discrepancy. Every result below is **paper_reported** —
nothing is independently reproduced. The verifier fails closed if a
result is labeled reproduced, a non-exact directive lacks a discrepancy
record, or any authority flag is true.

## Comparison matrix (verified 2026-11-17)

| Directive | Verification | Primary source | Core mechanism | Reported results | AEAN use | Priority |
|---|---|---|---|---|---|---|
| A — RSI-Anything | verified_exact | arXiv:2610.13912 (Oct 2026), Cui et al.; code: Gen-Verse/RSI-Anything | JEPA-Anything predictive WM: propose→predict→select→evaluate→learn→retain; compatibility checks govern retention | code repair 26.3→31.2%; GUI actions −39.4%; lab planning 21.8→46.0%; reaction yield 96.15% vs 82.16% BO | loop shape only; repo's own measurements favor structured state + statistical forecasting over neural WM at this scale | adopt-loop-shape-now; neural WM deferred behind evidence gate |
| B — Recursive Harness Self-Improvement | verified_exact | arXiv:2607.15524 (Jun 2026), Lee/Xu/Seely/D.Lee/Zaharia/Tang (Sakana+Berkeley); code not yet released | harness as prompt-level text spec; iterative refinement by pairwise feedback over revision history | low-reasoning agents exceed max-reasoning setting at up to −60% inference cost on 30 synthetic tasks | direct basis for AEAN-RHI-001; AEAN constrains the search to a declared spec grid, kernel independent | first |
| C — MiMo-V2.6 | verified_exact | arXiv:2610.11959 (Oct 2026), Xiaomi MiMo team; open-sourced per release page | scaled agentic RL: async 1568 samples/step ≤1M ctx; diverse environments; groupwise agentic grading; frozen router + multi-layer reward-hacking defense | +25%/+12% training-task gains; DeepSWE +17/+14 pts; ~$0.85M/$2.62M per run | principles only: verifiable rewards, trajectory schema, independent graders, reward-hacking defense — into AEAN-LEARN spec; no training on this box | principles; no training |
| D — MASS (multi-agent self-supervision) | verified_exact | arXiv:2610.12176 (Oct 2026), same Sakana team; code: github.com/SakanaAI/mass | evolutionary multi-agent workflow search + SFT on self-generated traces; model = executor+optimizer+evaluator | Qwen3.6-27B: 1.2–1.6× score/token on 4 open-ended benchmarks; MASS-trace student beats 1.4× single-agent tokens | workflow comparison (AEAN-MASS) behind accuracy-per-cost gate; distillation deferred behind dataset/provenance gates | after RHI-001 |
| E — "Qwen4: Model-Skill Co-Evolution for RSI" | **misattributed_title** | no official paper under this title — it is a Nov-2026 video title covering SkillDuet; nearest authentic source below | — | — | — | — |
| F — SkillDuet | verified_exact | arXiv:2611.12109 (Nov 2026), Ji et al., Qwen Business Unit, Alibaba; no official code found | Local skills from trajectories → OPD each step; Strength (response-shift) selects skills → periodic Global consolidation; model–skill co-evolution | Qwen3-4B: ALFWorld 98.57% (+2.86pp), WebShop 92.97% (+5.47pp) vs SEED-API | external skill lifecycle now (skill-contract-v1); OPD co-evolution deferred behind compute + reward-validation gates | registry-now |

## Discrepancy record — directive E

The goal names "Qwen4: Model-Skill Co-Evolution for Recursive
Self-Improvement". No official paper exists under that title. It is the
title of a November-2026 "Discover AI" YouTube video covering the
SkillDuet paper. The authentic primary source is **SkillDuet:
Co-Evolving Models and Skills through Response Feedback**
(arXiv:2611.12109), whose experiments use **Qwen3-4B** — no "Qwen4"
model appears in the paper. The directive anticipated this possibility;
the matrix records it rather than inventing a source.

## Synthesis for AEAN-GENESIS

- **Adopt now (weight-free):** harness-as-declared-spec with bounded,
  evaluation-guided selection (B); the propose→predict→select→
  evaluate→retain loop shape (A); the external skill lifecycle with
  cheap revocation (E/F); verifiable rewards + trajectory schema +
  reward-hacking defense as a spec (C); multi-agent workflow comparison
  gated on accuracy-per-cost (D).
- **Deferred behind evidence gates:** neural world models, OPD/weight-
  level co-evolution, multi-agent trace distillation, any RL run.
- Nothing verified requires or justifies frontier-scale training for the
  first value-producing system — consistent with the repository's own
  measured position (arm A remains operating policy).

## Commands

```powershell
$env:PYTHONPATH='.'
python scripts/rsi_research.py verify
python scripts/rsi_research.py show
python -m pytest tests/test_rsi_research.py -q
```

## Safety boundary

This record grants nothing: `external_actions_authorized`,
`new_spending_authorized`, `paper_results_treated_as_reproduced`,
`training_authorized` are all structurally false.
