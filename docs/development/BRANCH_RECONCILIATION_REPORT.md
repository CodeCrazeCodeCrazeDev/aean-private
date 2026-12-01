# Branch reconciliation report

Date: 2026-12-01. Branch: `devin/megaplan-v2`. Base commit: `e7adc8a58744bdc4466b915a0a1b332cae83e94a`.

`[MEASURED]` Merge base with `origin/master`: `2a270f7066497fa639061367c53eb9c48b4c5ba1`; branch divergence is 428 ahead / 20 behind by commit count. `git merge-tree` previews conflicts in at least `AGENTS.md` and `README.md`; `docs/PLAN_STATUS.md` and the contract index also differ. No blind merge, force-push, deletion, frozen overwrite, deployment or external action was performed. Donor checkout `C:/Users/peterson/aean-ucr` was reviewed at `devin/mdp-implementation-ucr` head `ae83f3e` as input evidence only.

## Retained donor remediation

`[MEASURED]` retained and verified in the active tree:

- evidence-gated `AgentLoop` candidate validation and explicit-stage transitions;
- venture-scoped executive state;
- UCR durable failure/skipped receipts and validated replay ordering;
- decision-time validated-outcome adjustment, subtractive only;
- append-only operator confirmation of attributed results;
- semantic validation of confirmation linkage on ledger reload;
- synthetic-local lifecycle, evidence-adjustment and outcome-to-decision manifests.

## Rejected or deferred donor remediation

`[REPO]` rejected for current integration:

- the donor canonical-ownership patch because it removed semantic ledger validation;
- donor business-state ownership promotion because the artifact is a versioned lifecycle-position projection, not an authoritative unified business-state record containing cash, customers, obligations, inventory, capacity and participant state;
- unused `Operator.batch_tx` scaffolding because active `ops/jsonl_bridge.py` already writes each artifact/report pair in one direct SQLite transaction and no caller used `batch_tx`.

`[REPO]` deferred pending a separately bounded reconciliation package: master-side constitution, capability registry, governance CI, eco-supply experiment and store-bridge series. Their absence is a reconciliation defect; the constitution was nevertheless read from `origin/master` and treated as binding.
