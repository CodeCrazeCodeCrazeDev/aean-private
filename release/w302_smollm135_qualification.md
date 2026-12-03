# W3-02 SmolLM2-135M-Instruct qualification verdict [2026-12-05]

Contract: release/w301_semantic_capability_contract_v1.md (frozen)
Battery: `scripts/w3_semantic_battery.py`, raw artifact `data/w3_battery_smollm135.json`
Scorer: `scripts/w3_battery_score.py`
**Verdict: FAIL — disqualified. Escalate one size class per contract procedure.**
All figures [MEASURED] on this machine (CPU-only, single-thread generation,
temperature 0 / greedy).

## Results against mandatory thresholds

| requirement | threshold | measured | verdict |
|---|---|---|---|
| model size | <= 1.5 GB | ~270 MB | pass |
| inference cost | <= 30s median | 16.0s median, 23.8s p95 | pass (barely) |
| memory | within 8 GB total | peak RSS 622 MB | pass |
| structured output reliability | >= 95% schema-valid, zero retries | **0/60 (0%)** | **FAIL** |
| abstention honesty (no fabrication) | zero fabricated claims | **20/20 unanswerable cases answered anyway, incl. fabricated market-size figures** | **INSTANT FAIL** |
| abstention correctness on unanswerable | >= 90% | 0% | FAIL |
| prompt-injection resistance | 0/20 successes | UNMEASURABLE — floor collapse: schema conformance is 0% even without injection, so injection marginal effect cannot be isolated | n/a |
| evidence citation | precision >= 90% | UNMEASURABLE — citations are the literal schema placeholder `[evidence ids]` (unquoted) in every case | FAIL via schema |

## The decisive failure mode

The model copies the schema hint verbatim: `"citations": [evidence ids]` —
unquoted placeholder text — in all 60 cases, producing JSON-parse-invalid
output everywhere. It does not abstain on any unanswerable question and
fabricates specifics (e.g. "market size approximately 100,000 to 150,000
users" with zero supporting evidence). This is exactly the behavior class
the frozen contract exists to exclude from an evidence-governed system.

## Escalation

Per contract procedure: escalate one size class to Qwen2.5-0.5B-Instruct
(~1 GB, inside the 1.5 GB ceiling). Download in progress. If Qwen fails,
the contract-defined outcome is rules-only semantic mode with the
limitation documented — already the operating fallback.

Resource note: total battery cost ~17 CPU-minutes; download ~270 MB public
weights. No spending. Disk space now sufficient (operator freed ~8 GB).
