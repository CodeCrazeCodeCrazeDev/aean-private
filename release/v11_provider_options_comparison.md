# V1.1 semantic provider — options comparison and authorization decision [2026-12-05]

Status: decision-ready package for the operator. No expenditure, download, or external
call has been made or is implied. The deterministic rules fallback remains the
operating mode until a provider qualifies.

## What already exists [REPO]

- `ops/brain.py BrainClient`: the operating interface with three backends
  (scripted/local/remote). Remote calls are **triple-gated**: opt-in env flag
  `AEAN_REMOTE_LLM=1`, endpoint/key/model env configuration, and a price-table
  requirement — unknown price means refusal as unbudgeted spend. Monthly budget cap
  enforced **before** every call (`AEAN_LLM_BUDGET_USD`); every call logs tokens,
  latency, and cost to `llm_calls`. This is exactly the budget-controlled architecture
  the objective requires; it is already built.
- `scripts/w3_semantic_battery.py` now supports `--backend brainclient` [MEASURED
  2026-12-05]: the frozen 60-case qualification battery runs through BrainClient with
  per-case cost/token capture and unchanged scoring — any authorized provider can be
  qualified immediately without new harness work.
- Frozen qualification contract: `release/w301_semantic_capability_contract_v1.md`.

## Measured local results [MEASURED 2026-12-04, w302/w303]

| candidate | structured output | citations | injection | abstention | latency median | verdict |
|---|---|---|---|---|---|---|
| SmolLM2-135M | 0.0 | — | collapse | — | 16.0s | FAIL |
| Qwen2.5-0.5B | 1.00 | 1.00 | 20/20 | **0/20** | 63.5s vs 30s threshold | FAIL |

Qwen2.5-0.5B hallucinated the identical invented fact at confidence 1.0 in half the
unanswerable cases. Two independent failures: hallucination under unanswerability, and
latency above threshold even before accounting for the measurement-load confound.

## Local escalation analysis [EST — no download performed]

- Qwen2.5-1.5B-Instruct is the natural escalation: structurally better instruction
  following is plausible, but inference cost scales roughly with parameter count —
  ~3× the 0.5B's already-over-threshold latency. **On this CPU-only box the 30-second
  latency threshold is very unlikely to be met** regardless of quality.
- 7B-class models are outside the 8GB envelope in fp32 and marginal in quantized forms;
  latency would be worse. Not viable for the interactive use case.
- Honest conclusion: **the local path is unlikely to produce a qualifying provider on
  this hardware** for latency reasons alone, independent of hallucination behavior.
  Downloading escalation candidates would cost disk and time against a strongly
  negative prior; it is not recommended without operator direction.

## Remote economics [MEASURED price table + EST usage]

`data/llm_prices.yaml` gpt-4o-mini: $0.00015/1K input tokens, $0.0006/1K output.

- One full 60-case qualification battery: ~700 input + ~150 output tokens per case
  [EST] → **≈ $0.012 per full qualification run**.
- Operating usage at even 100 advisory completions/day: ≈ $0.60/month [EST].
- The $25/month LLM cap in the project rules is not remotely approached.

## The decision the operator must make

Remote inference sends prompt content — including venture evidence text — to an
external provider. That is a **data-classification and expenditure authorization**
decision the system cannot make itself:

1. Authorize remote inference expenditure (any amount; suggest cap $5/month for
   qualification + early operation), or decline.
2. If authorizing: select provider/model (gpt-4o-mini is the price-tabled default;
   others can be added to the price table deliberately), supply endpoint/key via
   environment, and confirm that advisory prompts may contain venture evidence text
   at the sensitivity level the operator accepts. PII redaction exists in BrainClient
   (`redacted_n`) but the operator owns the classification decision.
3. If declining: the deterministic rules fallback remains the V1 semantic mode — a
   legitimate, contract-accepted outcome — and Phase-3 extraction stays deterministic.

## If authorized, execution is immediate [NOT RUN]

```
AEAN_REMOTE_LLM=1 AEAN_LLM_ENDPOINT=... AEAN_LLM_KEY=... AEAN_LLM_MODEL=gpt-4o-mini \
AEAN_BRAIN_BACKEND=remote AEAN_LLM_BUDGET_USD=5 \
PYTHONPATH=. python scripts/w3_semantic_battery.py --backend brainclient \
  --out data/w3_battery_remote.json
PYTHONPATH=. python scripts/w3_battery_score.py data/w3_battery_remote.json
```

Pass/fail is decided by the frozen contract scorer; no tuning against the holdout is
permitted. Total qualification cost ≈ $0.012 [EST].
