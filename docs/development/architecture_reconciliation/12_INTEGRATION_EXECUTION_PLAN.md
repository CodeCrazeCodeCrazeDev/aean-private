# Integration execution plan — megaplan spine onto ucr trunk

[REPO] 2026-12-03. Evidence: git diff devin/mdp-implementation-ucr..
devin/megaplan-v2 — 70 core files differ, exactly ONE purely additive
(ops/business_state_sources.py). This is a semantic merge, not a port.
Numstat format: megaplan-additions / ucr-removals per file.

## File classification (evidence-driven)

### Class M — megaplan-dominant spine (port wholesale, adapt ucr call sites)
business_state.py (+1388/-94), jsonl_bridge.py (+469/-87),
store_consistency.py (+374/-93), business_state_sources.py (+311/-0,
pure additive), tier3.py (+230/-48), ledger_read.py (+68/-31),
decision_corpus.py (+61/-18), waitlist.py (+46/-25),
capability_map.py (+45/-15), decision_trace.py (+42/-12),
store_adapters.py (+38/-23), inbound.py (+28/-2),
providers/send_guard.py (+26/-5)
These carry the authority/evidence/business-state spine: typed venture
records, store consistency, ledger infrastructure. Ucr-line barely
touched them — low semantic conflict, high volume.

### Class U — ucr-dominant research line (KEEP ucr versions)
cognitive_runtime.py is megaplan-extended (+164/-23) BUT the ucr
lifecycle qualification evidence (20/20 pinned) binds to the ucr
runtime semantics — cognitive_runtime needs three-way review, not
wholesale adoption. unified_core.py, env/economy.py, eval/baselines.py
neural research infrastructure: ucr wins (megaplan never developed them).

### Class C — true conflicts (manual three-way merge required)
1. aean/memory.py (+779/-114): BOTH lines heavily modified — megaplan
   added venture-memory infrastructure, ucr added episodic/research
   memory. Highest-risk file in the integration.
2. aean/planner.py (+45/-50): balanced divergence — semantic review.
3. ops/canonical_ownership.py (+32/-46): ucr extended MORE than
   megaplan here — contradicts the naive spine-port direction.
4. belief/* (causal_gate, forecast_scoring, residual_model, summary):
   both lines touched; ucr additions are measurement infrastructure.

## Execution order (dependency-safe, reversible per step)

1. business_state_sources.py — pure additive, zero risk [NOT RUN]
2. Class M spine in dependency order: store_adapters -> ledger_read ->
   jsonl_bridge -> store_consistency -> business_state -> tier3 —
   each step: port, run full test suite, commit separately [NOT RUN]
3. Class C three-way merges with both-authors review of intent —
   memory.py LAST (highest risk) [NOT RUN]
4. cognitive_runtime reconciliation: megaplan's extensions reviewed
   against pinned lifecycle qualification — acceptance requires the
   20/20 gate still passing post-merge [NOT RUN]
5. Document-contract re-pointing (8 regression-debt tests) only AFTER
   merge decisions — never before (would game the metric) [NOT RUN]

## Governance invariants for every step

no deletion of frozen artifacts; approvals/kernel/operator authority
semantics preserved verbatim; regression suite green per step;
qualification evidence re-run after step 4.
Estimated scope: multi-session engineering program; this plan is the
reversible first deliverable. Resource-bound execution begins on
operator confirmation of the ordering.
