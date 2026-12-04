# Runtime and lifecycle verification

## REL-03 candidate and effect binding

The candidate's existing binding suite, run against original source in a separate workspace, reproduced three failures and one pass. Missing candidate hash, executing a deferred choice, and proceeding after the selected candidate failed its challenge all reproduced. The combined frozen candidate binding, substitution, portability and lifecycle test set passed **14/14**.

`ops/cognitive_runtime.py:801–829` now uses candidate-specific survival and filters wait, abstain and ask. The durable correlation check at lines 895–917 recomputes selected identity and checks it against challenge and task. Task lookup is venture-scoped. The tool remains a synthetic measurement selected by validated mode and spec. `run()` freezes the entire spec with a hash and rejects a different spec at the same run ID. The registry stores an idempotency key and request digest.

The independent normal-run observation recorded one completed tool receipt after replay, measured 0.43, and attributed it to simulated evidence. The candidate digest appears in the challenge and task. The durable operator review fields are reviewer, approved budget and proposal reference. The task anchor contains candidate digest, kind, metric, proposal and run IDs. Neither explicitly binds the effect envelope containing tool and measurement value. The later request digest proves what was invoked. It does not prove that the durable operator approval authorized those exact arguments. The run spec protects replay against changed inputs within the same run ID. That control addresses a different boundary from approval of exact effect fields. The outcome is linked by proposal and stage receipts within the run, while the result event is not a standalone exact effect authorization record.

Close the remaining P0 with a versioned immutable synthetic measurement envelope containing venture, proposal, selected candidate, tool and normalized arguments, independently revalidated immediately before registry invocation. Bind the durable approval and receipt to that envelope and show fail-closed denial when any bound input differs. The current findings do not establish an external-effect bypass or qualify external authority.

[Baseline failures](evidence/baseline-binding.log) · [Candidate suite](evidence/focused.log) · [Independent synthetic observation](evidence/binding_observation.json)

## REL-02 native lifecycle

`scripts/ucr16_lifecycle_runner.py` ran natively on Linux without a reporter shim. All **20/20** mapped cases and **16/16** success-path obligations passed. The acceptance map measured zero external effects across 20 cases, zero duplicate effects across six applicable cases, replay across 17 and reconciliation across four interrupted cases. It reported no missing evidence in those sets. Receipt order and replay validity are checked together. This is scoped synthetic evidence with one operation-coverage trace and does not assert 16 physical receipts or atomic cross-store writes.

Native peak RSS was **246,898,688 bytes**, median scenario 0.128 s, P95 0.159 s. The helper distinguishes Windows working set, Linux RSS and fallback current RSS. Windows implementation reports were read. Independent Windows native execution at the frozen revision is `NOT_RUN`. The original Linux portability finding is independently closed within the native tested scope.

[Runner output](evidence/lifecycle.log) · [Raw lifecycle evidence](evidence/lifecycle.json)
