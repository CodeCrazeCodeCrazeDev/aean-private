# DATA-01 and STR-01 — explicit scoped limitations (accepted, documented)

Status: implementation disposition for independent review, 2026-12-05.
These are P2 findings — accepted as limitations rather than repaired, because
repair cost is disproportionate to restricted-profile risk. The limitation
must be explicit wherever the capability is presented.

## DATA-01 — independent stores with replay and no shared commit

**Finding**: `ops/jsonl_bridge.py` and `ops/cognitive_runtime.py` alternate
between SQLite and JSONL writes without a shared commit boundary. A crash
mid-write can leave the two stores inconsistent.

**Accepted limitation**: within a single lifecycle run, the receipt chain is
hash-chained and replay-verified — inconsistency is DETECTABLE, not silent.
The bridge is explicitly a draft-only reconciliation seam, never an authority
source. Risk window: a crash between the SQLite commit and the JSONL append
leaves the durable records inconsistent until the next reconciliation pass.

**Mitigations in place**: append-only JSONL discipline; hash chain integrity
verification on read; replay verification per run; the bridge never writes
back to SQLite.

**Explicit non-claim**: cross-store atomicity is NOT established. Any future
execution-authority expansion must repair this before relying on combined
SQLite+JSONL state for authorization decisions.

## STR-01 — template structural comparator

**Finding**: `ops/strategy_eval.py` scores recommendation quality
structurally (marker presence, diversity, falsifier presence) — a template
comparator cannot establish semantic usefulness.

**Accepted limitation**: already documented in the module itself and in
`audit/w5_strategy_quality_eval_v1.json` ("structural evaluation only — no
real outcomes, no semantic quality judgment"). The V1.2 profile verdict
QUALIFIED_WITH_SCOPE matches exactly this boundary: deterministic local
template drafts and assumption labelling, nothing more.

**Explicit non-claim**: structural quality scores are NOT evidence of useful
strategic judgment. Usefulness requires the human-comparison pilot protocol
(`release/w7_pilot_protocol_v1.md`) and independent review — both external.
