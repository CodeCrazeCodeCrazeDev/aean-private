# WS2 — Remote Provider Authorization Checklist (operator decision package)

Status: PREPARED, AWAITING OPERATOR. 2026-12-05.
This document grants no authorization. It enumerates what the code now
enforces and what the operator must explicitly decide.

## Code-enforced controls [MEASURED — tests/test_brain_remote_controls.py, 5/5]

| control | enforcement | operator knob |
|---|---|---|
| provider authorization | remote path refused unless opted in | `AEAN_REMOTE_LLM=1` |
| data-classification approval | SEPARATE gate, refused even if remote opted in | `AEAN_LLM_DATA_APPROVED=1` |
| secret management | key read from env only, never artifacts | `AEAN_LLM_KEY` |
| verified pricing | price-table lookup required; unknown model = refused | price table in ops/brain.py |
| prompt redaction | PII redacted before transmission, redaction verified | automatic |
| input token cap | request refused if input exceeds cap | `AEAN_LLM_MAX_INPUT_TOKENS` (default 4000) |
| output token cap | max_tokens bounded per call | per-request |
| per-call cost reservation | call proceeds only if worst-case cost fits remaining budget | automatic |
| hard monthly budget | refuse-before-spend at cap | `AEAN_LLM_BUDGET_USD` (suggest 5.00) |
| auditable receipts | purpose/model/prompt_sha/redactions/tokens/latency/cost/status/timestamp per call | `llm_calls` ledger |

## Operator decisions required (in order)

1. **Data classification**: may venture evidence text be sent to an external
   provider? If no — stop here; deterministic fallback remains the operating
   mode and nothing is lost.
2. **Provider selection**: see `release/v11_provider_options_comparison.md`.
   gpt-4o-mini is price-tabled; qualification cost ≈ $0.012/run.
3. **Monthly cap**: $5 proposed.
4. **Set environment variables** (operator-side, never committed):
   `AEAN_LLM_ENDPOINT`, `AEAN_LLM_KEY`, `AEAN_LLM_MODEL`,
   `AEAN_LLM_BUDGET_USD=5`, then `AEAN_REMOTE_LLM=1`,
   `AEAN_LLM_DATA_APPROVED=1` only if decision 1 is yes.

## Qualification execution once authorized

```
PYTHONPATH=. python -m eval.semantic_battery --backend brainclient
```
Frozen 60-case battery: grounding, citation validity, structured outputs,
abstention, injection resistance, latency. No tuning against the holdout.
If the provider fails, the deterministic fallback is retained — this is a
legitimate outcome, not a defect.

## What remains prohibited regardless of authorization

- Semantic provider output never authorizes actions.
- Provider output never enters the evidence ledger as observed.
- No tuning against frozen qualification cases.
