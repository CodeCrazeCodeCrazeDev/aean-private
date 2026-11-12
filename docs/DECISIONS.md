# Decisions log

| Date | Decision | Basis | Label |
|---|---|---|---|
| 2026-11-11 | Beta = deterministic operator ledger + rules/VoI + local-model draft assist, NOT a new foundation model | canonical-verdict-v1 NO-ADVANCE; local QA probes 0.20–0.25; owner brief model-scale gate (≥500 real decisions / ≥20 ventures) | [MEASURED]+[REPO] |
| 2026-11-11 | Cockpit = FastAPI+Jinja2 on 127.0.0.1, single-operator auth | already installed (0.133.1); zero new deps constraint | [MEASURED] |
| 2026-11-11 | First venture = `aean-beta` (AEAN as AI co-founder for solo online founders) | operator choice | [USER] |
| 2026-11-11 | External actions limited to research / Netlify publish / approved emails, each a discrete approval | operator choice | [USER] |
| 2026-11-11 | PII lives only in `data/private/` (gitignored); ledgers use aliases + sha256 | privacy design; `data/ventures/*.jsonl|*.md` are pushed to backup | [REPO] |
| 2026-11-11 | `*.json` under `data/ventures/` stays untracked (send-kit/targets contain scraped business contacts) | existing .gitignore only un-ignores `*.jsonl`/`*.md` | [REPO] |
| 2026-11-12 | Four product framings (marketplace / AI entrepreneur / enterprise OS / research intelligence) recorded as four faces over ONE hash-chained evidence spine, not four products | operator request; as-built map in `docs/22_ONE_SPINE_FOUR_FACES.md` complements target model `docs/21_UNIVERSAL_AEAN_DESIGN.md` | [REPO] |
| 2026-11-12 | Marketplace kernel starts as `connector-contract-v1`: declaration + lifecycle + preflight + reputation-derived-from-receipts in `ops/connectors.py` | smallest slice of 21 §10–11; grants nothing — kernel `execute_tool`/approvals still authorize every call | [REPO] |
| 2026-11-12 | Connector-registry work runs ahead of the `beta-a` WP-B real-world gate | operator directed "all in an order" after the deviation was flagged; catalog machinery takes no external action | [USER] |
| 2026-11-12 | Stage-1 marketplace slice = `package-registry-v1` (immutable versioned listing lifecycle) + `work-order-v1` (consent→kernel-receipt→acceptance→verified-outcome→settlement-ref gates) in `ops/package_registry.py` + `ops/work_orders.py` | implements the persistence/state-machine half of 21 §4.1–4.2; quote pins the listed version, settlement stays a recommendation — nothing moves money | [REPO] |
| 2026-11-12 | Work-order "kernel authorization receipt" interpreted as a `tool_receipts` row, venture-checked when the order names one | the only receipt type the kernel issues today; dedicated authorization-receipt type deferred | [REPO] |
| 2026-11-12 | Stage-1 bullet 1 = `claim-graph-v1` (`ops/claim_graph.py`): immutable claims, correction-as-new-claim, dependency index; package `evidence_qualified` auto-registers claims, `purchasable()` fails closed on invalidated deps | 21 §4.3 — stale/conflicting/deleted claims cannot authorize work; remediation is a new package version, not silent re-qualification | [REPO] |
| 2026-11-12 | Stage-1 exit demo = `scripts/stage1_workflow_demo.py` (`stage1-workflow-demo-v1`): ops.jsonl logged before each op; `--replay` rebuilds via the SAME executor and diffs structural state | "entirely replayable" is verified by re-execution, not asserted; timestamps excluded from comparison | [REPO] |
