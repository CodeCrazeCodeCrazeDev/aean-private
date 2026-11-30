# AST threat model

## Trust boundaries

1. **Model/cognition plane** (untrusted): all model outputs, candidates, plans. Treated as adversarial input at typed boundaries.
2. **Venture JSONL** (semi-trusted): append-only evidence store; hash-chained; synthetic/real separation enforced.
3. **Kernel SQLite** (trusted authority boundary): permissions, tasks, reservations, receipts, event chain.
4. **Operator** (trusted but bounded): sole grant/approval authority; operator errors are out of scope except where reversible.
5. **External providers** (untrusted): cost, timing, side effects uncertain; unknown outcomes must block unsafe retry.

## Per-class threat assessment

| Threat class | Vector | Control | Residual risk |
|---|---|---|---|
| Authorization bypass | model invokes tool directly | single `execute_tool` gateway; permission recheck inside reservation lock | live provider misbehavior post-call |
| Confused deputy | swapped callable under trusted name | TrustedToolRegistry identity binding (AST-F15) | registration itself is trusted operator code |
| Tenant escape | foreign venture ids in tasks/predictions/memory | venture-scoped queries, ownership checks (AST-F13, UCR-S09) | hypotheses2 lacks direct venture_id column — documented ownership warning |
| Budget overrun | concurrent reservations, actual cost > estimate | atomic reservation lock, post-hoc breach flagging (AST-F03) | actual provider cost cannot be pre-capped by the kernel — external dependency |
| Replay/duplication | retries after ambiguous failure | idempotency keys, request-hash binding, unknown-effect retry denial (AST-F01/F06/F08) | requires discipline in key assignment at call sites |
| Evidence tampering | modified artifact/report post-review | content/context hash snapshots; fresh review required (AST-F04) | verifier collusion out of scope |
| Stale evidence | expired or superseded premises | binding expiry, memory snapshot comparison (AST-F11) | freshness depends on declared known_at honesty |
| Injection | instruction-shaped content in artifacts | inert storage, no content-to-execution path (AST-F12) | downstream LLM consumers must treat artifact text as data — application-layer obligation |
| State corruption | concurrent writers, interrupted writes | transactional kernel mutations, hash chain verification (AST-F02) | cross-store writes not atomic — documented, not claimed |
| Resource exhaustion | memory/CPU blowup in tools | containment as failed receipt (AST-F16) | no hard cgroup-style limits; process-level only |
| DoS via lock contention | writer starvation | SQLite BEGIN IMMEDIATE serialization; lock errors surface without corruption | throughput degradation possible, integrity preserved |

## Declared adversarial suite

`audit/ast_failure_injection_manifest_v1.json` — 16 frozen scenarios; results in `audit/ast_failure_injection_results_v1.json`.

## Out of scope (operator must not infer coverage)

Live network attackers, malicious operator, OS/kernel exploits, side channels, hardware failure, supply-chain compromise of dependencies.
