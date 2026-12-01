# UCR defect and remediation register

Date: 2026-12-01.

| Defect / finding | Disposition | Evidence |
|---|---|---|
| Runtime exceptions could abort a lifecycle without durable bounded failure receipts and downstream-stage skip semantics | Fixed: failures are receipted, downstream stages skipped, terminal class `terminated_stage_failure`, replay validates the chain | lifecycle 20/20 |
| Replay validation originally accepted only all-completed chains | Fixed: exactly one upstream failure may be followed only by skipped stages; order/hash/owner/external-action checks retained | lifecycle 20/20 |
| Decision plane did not use outcome history at decision time | Fixed: lazy validated outcome source; minimum three validated observations; subtractive-only adjustment | evidence adjustment 13/13 |
| Simulated/inferred/proxy/missing outcomes could not be allowed to steer decisions | Fixed: inclusive validated set is `observed`, `reported_by_source`, `operator_input`; unknown bases fail closed | evidence adjustment tests |
| Attributed lifecycle results had no operator-confirmed path into the validated outcome stream | Fixed: append-only `confirm_result` creates `outcomes` with `confirms_result`; original result basis never changes | outcome decision 4/4 |
| Reloaded confirmation events were rejected because `outcomes` admitted only `reported_by_source` | Fixed: `operator_input` requires valid linked result, matching proposal/metric/value, valid chronology and no duplicate confirmation | 9 outcome tests |
| `AgentLoop.advance` implicit-stage API conflicted with explicit-stage controls | Tests updated to stronger API; terminal-stage coverage retained | 341 focused tests |
| `ExecutiveCore` required explicit venture context | Tests updated; unscoped access fails closed | 341 focused tests |
| JSON registries/private counters/watermarks could silently lose updates from stale writers | Fixed with snapshot freshness checks before replace/append and fsynced replacement | 62 ownership/bridge/staleness tests |
| Donor canonical-ownership patch weakened semantic validation | Rejected; active semantic validation retained | canonical ownership tests |
| Donor business-state snapshot overclaimed a lifecycle projection as unified state | Rejected/deferred; ownership remains honestly open | inventory O-7 |
