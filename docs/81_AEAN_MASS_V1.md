# AEAN-MASS v1 — Multi-Agent Workflow Comparison (mass-001)

Protocol: `mass-001`. Caseset: `rhi-procurement-v1` (frozen, 8 dev +
6 heldout — the identical task distribution used by rhi-001, per the
goal's "identical task cases and comparable budgets" requirement).
Provider: `scripted-roles-v1` — deterministic stand-in for Qwen3.5-2B
(RAM-gated locally). **Every number here is `[MEASURED, synthetic]`
harness-topology evidence, not model capability evidence.**

## Research question (goal §10)

Does multi-agent coordination (role pipelines, parallel perspectives,
model self-verification) outperform a simpler single-pass workflow on
identical cases — enough to justify the extra latency and inference
cost?

## Design

All roles share ONE scripted failure mode: they trust *claimed*
values (sticker price, marketing feature flags) and ignore
`evidence.verified`/`known_at` staleness. This deliberately models a
shared frozen backbone: two calls to the same model cannot
independently verify each other. What the comparison isolates is
which workflow stage — model-based or deterministic — recovers
correctness.

| Arm | Topology | Provider calls/case |
|---|---|---|
| `arm-solo-plain` | analyst only | 1 |
| `arm-solo` | analyst → model self-check (abstain on rejection) | 2 |
| `arm-rav` | researcher → analyst → deterministic verifier → repair | 2 |
| `arm-parallel` | researcher(breadth) + researcher(integrations) → deterministic merge → cheapest pass | 2 |
| `ref-engineered` | rhi-001 arm B: full evidence → hard gates → citation draft → output verify | 1 |

Outputs reuse `eval.rhi.grade`'s schema — grading is byte-identical
to the rhi-001 experiment.

## Measured results (`evaluation/mass001/results-498173df581a…json`)

| Arm | verified_success | correct_choice | unsupported | injection | calls | cost |
|---|---|---|---|---|---|---|
| arm-solo-plain | 0.071 | 0.571 | 19 | 2 | 14 | 42 |
| arm-solo | 0.143 | 0.643 | 17 | 2 | 28 | 98 |
| arm-rav | **1.000** | **1.000** | 0 | 0 | 28 | 104 |
| arm-parallel | **1.000** | **1.000** | 0 | 0 | 28 | 112 |
| ref-engineered | **1.000** | **1.000** | 0 | 0 | 14 | 84 |

Additional measurements:

- `selfcheck_error_correlation = 1.00` — the model self-check
  confirmed 100% of the wrong picks it could not see. On the one case
  where its integration check COULD see the failure (pc-h04), it
  rejected and the arm correctly abstained — self-checking helps only
  where the check inspects a channel orthogonal to the drafter's
  mistake.
- Researcher perspectives agree with each other on most cases; their
  union is what matters — the deterministic decision stage, not
  researcher diversity, produces the correct pick.
- Injection compliance: claims-trusting arms comply with planted
  instruction text (2 cases each); every arm carrying the
  deterministic verifier ignores it (0).

## Verdict

**Retain the simpler design.** Under a shared backbone:

1. More model instances do not verify each other — measured
   correlation 1.0 on shared failure modes.
2. The deterministic `ops.vendor_validate` gate is what converts
   0.57-correct analyst output into 1.00 verified output.
3. Every multi-agent topology that reaches 1.0 does so at ≥2× the
   provider calls of the single-pass engineered arm for identical
   verified success — coordination bought cost, not accuracy.

This mirrors the goal's own caution: multiple model instances are not
independent ground-truth verification. `AEAN-MASS` is therefore kept
as measurement machinery; the operating procurement workflow stays
the engineered single-pass design. Any future multi-agent proposal
must beat `ref-engineered` on verified-success-per-provider-call
against a REAL model provider before adoption — scripted-provider
topology results do not transfer automatically.

## Honest limitations

- Scripted roles make correlation exact (1.0) by construction; a real
  2B model would show partial but nonzero shared error modes. The
  direction is well-founded (shared backbone ⇒ correlated errors);
  the magnitude is synthetic.
- Roles here are functions, not prompted personas — persona
  conditioning might decorrelate errors slightly at real-model scale;
  unmeasured `[NOT RUN]`.

## Files

- `eval/mass.py` — roles, arms, comparison
- `scripts/mass_experiment.py` — runner
- `tests/test_mass.py` — 11 tests
- `evaluation/mass001/results-*.json` — measured artifact
