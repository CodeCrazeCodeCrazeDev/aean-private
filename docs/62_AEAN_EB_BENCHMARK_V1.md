# AEAN Entrepreneurial Benchmark v1

Date: 2026-11-14. Contract: `aean-eb-v1`.
Machine record: `audit/aean_eb_v1.json`.
Verifier: `scripts/aean_eb.py`.
Executable checks: `tests/test_aean_eb.py`.

## Outcome

AEAN-EB v1 names one benchmark program and binds it to the evaluation
assets that already exist. It does not create new evidence: every cell
reports the strongest claim its artifact supports under the evidence
tiers, and no arm is claimed to possess general entrepreneurial
competence.

## Comparison arms

| Arm | Definition | Current status |
|---|---|---|
| A — deterministic controller + statistical forecasting | rules + VoI policy, persistence/EWMA/ridge beliefs | `measured_synthetic`; remains the operating policy |
| B — general-purpose LLM with retrieval and tools | `ops/brain`, `local_model_v2` proposal generator | `measured_synthetic_floors`; real-world `not_run` |
| C — structured world-model-assisted | PUCT/GRU ranker over deterministic transitions, AWI composition | `measured_synthetic_mixed` |
| D — candidate specialized neural model | local-v2, claim-ledger, canonical ranker arms | `measured_synthetic_not_eligible`; no promotable candidate |

## Suites

Simulated (5): `canonical-verdict` (paired survival, 4 regimes, frozen
`canonical-verdict-v1`), `forecast-isolation` (19 fields), `awi-mechanism`
(`awi-mech-v2`), `shift-statistics` (`shift-stat-v1`),
`policy-experiments-e1-e4`.

Real-world-facing (6, evidence tiers 1–2 only): `software-selection-eval`
(frozen `software-selection-eval-v1`, 14/14 vs 2/14), `founder-bench`
(`founder-bench-v1`), `agent-tool-cases` (`agent-cases-v1`),
`local-v2-fresh-100`, `claim-ledger-fresh-100`, `reply-time-real-loop`
(the only tier-2 real venture record, weak tier).

## Protocol requirements (all enforced)

Independent baselines mandatory; held-out environments and cases;
predeclared hypotheses and casesets; multiple seeds; uncertainty
intervals; ablations for architecture claims; economic significance
threshold of **paired survival delta ≥ +0.15 vs arm_a with Holm-adjusted
p < 0.05** plus tier-3 prospective evidence for real-world capability
claims; negative controls; frozen-hash reproducibility; dev/confirmation
split; no superiority from model size, a single demonstration, or
simulated profit; failed experiments preserved; inapplicable baselines
preregistered with reason.

## Current verdict

Arm A remains the operating policy. No arm has real-world entrepreneurial
competence, transferable competence, or a promotable specialized neural
candidate. Next evidence gate: one consenting customer for the
software-selection pilot (`docs/27`), operator-gated.

## Commands

```powershell
$env:PYTHONPATH='.'
python scripts/aean_eb.py verify
python scripts/aean_eb.py show
python -m pytest tests/test_aean_eb.py -q
```

## Safety boundary

The benchmark grants nothing: no external actions, no spending, no real
customer data, no self-promotion, and a passing suite never confers
authority. `verify` fails closed on arm reorder, status-vocabulary drift,
missing paths, frozen-id mismatch, weakened requirements, or any
real-world/scale claim.
