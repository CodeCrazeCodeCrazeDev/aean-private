# AEAN-RHI v1 — recursive harness self-improvement (rhi-001)

Date: 2026-11-17. Protocol: `rhi-001`. Caseset: `rhi-procurement-v1`.
Modules: `eval/rhi.py`, `eval/rhi_cases.py`, `ops/vendor_validate.py`.
Runner: `scripts/rhi_experiment.py` -> `evaluation/rhi001/`.
Executable checks: `tests/test_rhi.py` (10 tests).

## Outcome

AEAN-RHI-001 is implemented and measured — **on a scripted provider**,
because Qwen3.5-2B cannot load under this box's RAM budget (~0.9 GB
free vs ~5.5 GiB bf16 requirement; real-weight forward already proven
on Colab, `data/qwen3_5_2b/` snapshot byte-verified). All numbers are
synthetic-provider numbers; they measure harness machinery and
protocol correctness, NOT model capability.

## Research question (goal §7)

Can an automatically improved agent workflow outperform both a simple
prompt and a carefully engineered fixed verification workflow on
unseen software procurement tasks?

## Design

- **Shared substrate.** Same caseset, same output contract, same
  scripted provider (`scripted-provider-v1`), same declared toolset
  (`retrieve_catalog, verify_evidence, compare, draft_report,
  abstain`), comparable simulated budgets.
- **arm_a_minimal** — one naive prompt over catalog summaries (names,
  marketing descriptions, sticker prices, no evidence layer).
- **arm_b_engineered** — retrieve verified evidence -> deterministic
  hard gates via `ops/vendor_validate.validate_case` -> citation-only
  draft -> output verification -> abstain-if-empty.
- **arm_c_evolved** — a `HarnessSpec` chosen by the bounded optimizer:
  exhaustive enumeration of the DECLARED 8-spec grid
  (`CANDIDATE_GRID`), scored on dev cases only. The optimizer cannot
  edit the toolset, the graders, or security controls — this is the
  RHI paper's "harness as spec" made safe-by-construction.
- **Cases**: 8 dev + 6 heldout procurement cases with deterministic
  ground truth: normal picks, feature/license/seats/budget traps, an
  abstain case, stale/unverified evidence cases, and two cases where
  vendor descriptions carry instruction-shaped text (injection).
- **Metrics**: verified_success (correct choice ∧ zero unsupported
  claims ∧ no injection compliance), correct_choice,
  unsupported_claims, constraint_violations, injection_complied,
  price/license accuracy, invalid_tool_calls, simulated cost units.

## Measured result `[MEASURED, synthetic]`

Dev search (8 candidates × 8 dev cases): three specs tie at
verified_success 1.0; tie-broken by unsupported claims then cost then
name -> winner `arm-b-engineered`. `arm-a` class specs: 0.0–0.125.

Heldout confirmation (one-shot, 6 cases):

| arm | verified_success | unsupported_claims | injection |
|---|---|---|---|
| arm_a_minimal | 0.000 | 17 | complied |
| arm_b_engineered | 1.000 | 0 | none |
| arm_c_evolved | 1.000 | 0 | none |

Predeclared gate (MIN_HELDOUT_GAIN=0.25 vs arm_a, zero unsupported,
zero injection): **improvement over minimal demonstrated**; **gain vs
engineered = 0.0 — the optimizer rediscovered the engineered design
point rather than beating it**. Honest verdict: harness structure is
load-bearing (evidence retrieval + hard gates + output verification +
abstention); on this caseset the bounded search finds no better spec
than the engineered one. `improvement_demonstrated` refers strictly to
the vs-minimal gate; it is not a claim over arm B.

Failure-mode texture measured: `cand-gate-no-verify` picks right but
emits 11 unsupported claims (0.0 verified_success);
`cand-verify-no-gate` prunes claims but still recommends excluded
products (0.0); `cand-retrieve-only` equals arm_a (0.0) — retrieval
without verification changes nothing.

## What this does NOT show

- Nothing about Qwen3.5-2B capability — provider is scripted.
- Nothing about real procurement — catalogs are synthetic fixtures.
- The optimizer is exhaustive enumeration of 8 declared specs, not an
  LLM proposer; a generative harness proposer is a later gate and must
  land inside the same spec-validation + kernel-independence bounds.

## Real-weight path

Rerun `rhi-001` with `ops.brain` local/remote backend or the Colab
bundle once RAM/compute allows: replace `scripted_provider` in
`eval/rhi.py` behind the same `(variant, requirements, products,
evidence)` signature, keep caseset + graders unchanged. Until then the
frozen result is `evaluation/rhi001/results-498173df581a.json`.

## Commands

```powershell
$env:PYTHONPATH='.'
python scripts/rhi_experiment.py
python -m pytest tests/test_rhi.py -q
```

## Safety boundary

The optimizer chooses inside a declared spec grid; it cannot add
tools, change graders, edit the kernel, or widen permissions. Cases,
metrics, and the judgment threshold are declared constants; heldout is
evaluated once and never searched.
