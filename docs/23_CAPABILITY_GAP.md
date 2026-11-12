# Capability gap analysis — the four faces against the register

Companion to `docs/22_ONE_SPINE_FOUR_FACES.md` and
`docs/CAPABILITY_REGISTER.md`. The register is the per-capability
source of truth; this doc re-sorts its rows by the four product
framings and names the missing proof that would move each face
forward. Statuses are copied, not re-derived — see the register for
code pointers and eval artifacts.

Status scale: UNIMPLEMENTED / PARTIAL / IMPLEMENTED-UNTESTED /
SIMULATOR-QUALIFIED / QUALIFIED-FOR-SCOPE / REAL-WORLD-PILOT-QUALIFIED.
`real_ability` is `unmeasured` for all 20 catalog areas
(`[REPO]` `ops/entrepreneur_capabilities.py`).

## Face 1 — Enterprise operating system

The kernel primitives are the best-covered face: every row below is
QUALIFIED-FOR-SCOPE *for the local single-operator path*.

| Capability | Status | Missing proof |
|---|---|---|
| Task/delegate with receipts, dep ownership, cascade rules | QUALIFIED-FOR-SCOPE | multi-party real delegation |
| Consent before contact, injection defense (PARTIAL), auto-pause, source-version freshness, entity records, secrets hygiene (PARTIAL) | mixed QUALIFIED/PARTIAL | real consent enforcement end-to-end; a real vault + scoped credentials |
| Multi-tenancy (tenant boundary above venture) | UNIMPLEMENTED | per-tenant permission scopes, budget partitions, isolation tests |
| General job scheduler | UNIMPLEMENTED | founder_tick/sleep_cycle/brain_jobs are per-venture loops |
| Process isolation beyond model calls | PARTIAL | `ops/brain.py` pattern not extended to all adapter/provider calls |

## Face 2 — Human-like AI entrepreneur

Workflow machinery is broad; real-world proof is the gap everywhere.

| Workflow area (register section) | Best status in area | Missing proof |
|---|---|---|
| Discovery & opportunity (7 rows) | QUALIFIED-FOR-SCOPE ×5, PARTIAL ×1, IMPLEMENTED-UNTESTED ×1 | prospective opportunities checked against outcomes; real dated competitor map; real consenting interviews |
| Offering & business design (4 rows) | PARTIAL ×2, QUALIFIED ×1, UNIMPLEMENTED ×1 | any deployed artifact + incident record; market-tested pricing; real offer response |
| Evidence & learning (9 rows) | QUALIFIED-FOR-SCOPE ×5, SIMULATOR-QUALIFIED ×2, PARTIAL ×1, IMPLEMENTED-UNTESTED ×1 | real-domain calibrated forecasts; conflict surfacing (measured 0.0); matured 6/12/24-month Tier-3 decisions |
| Commercial execution (7 rows) | QUALIFIED ×2, IMPLEMENTED-UNTESTED ×3, PARTIAL ×2, UNIMPLEMENTED ×1 | a real accepted offer, payment reconciliation to statements, any real channel |
| Economics & resources (5 rows) | QUALIFIED ×2, SIMULATOR ×1, UNIMPLEMENTED ×2 | real capital deployed with outcomes; financing; capacity optimization |
| Delivery & organization (2 rows) | QUALIFIED ×1, UNIMPLEMENTED ×1 | multi-party delegation; human-dependent by design |
| Strategy & adaptation (3 rows) | QUALIFIED ×2, SIMULATOR-QUALIFIED ×1 | realized decision outcomes; calibrated defer on real distribution shift |

The single binding constraint across this face: **no real dated
decision rows at scale.** One weak-tier loop exists (`reply-time`,
prereg 0.55 = realized 0.55, n=20 public reviews). The model-scale
entry gate (≥500 real dated decisions across ≥20 ventures) is unmet
by design at this stage.

## Face 3 — Research-driven intelligence

The measurement machinery itself is the most complete face; its gap
is *input*, not method.

| Capability | Status | Missing proof |
|---|---|---|
| Outcome pairing / reopen / sleep-cycle consolidation | QUALIFIED-FOR-SCOPE | repeated measured improvement on fresh decisions |
| Frozen promotion protocols (canonical verdict, eval track, forgetting suite) | QUALIFIED-FOR-SCOPE | more than one promoted arm; currently `trt_w06_defer` only, ToM regime only |
| Uncertainty/defer | QUALIFIED-FOR-SCOPE (marked shifts) | unmarked-drift detection — measured information limit, bounded by outcome-side control instead |
| Model quality (backbone, tool-use, document QA, planning, vision, CUDA) | FLOOR/PARTIAL/NEGATIVE-RESULT mix | context-grounded extraction falsified at 2.3M scale; GPU correctness unverified (no CUDA hardware) |
| Real outcome corpus | IMPLEMENTED-UNTESTED | ≥500 dated decisions / ≥20 ventures before any larger-model claim |

## Face 4 — Universal software marketplace

The thinnest face; `docs/21_UNIVERSAL_AEAN_DESIGN.md` §10 already
lists the absent services. Gap analysis by stage:

| Stage (21 §11) | Exists | Missing |
|---|---|---|
| 1 — Trusted private registry | `ops/outcome_package.py` contract+eligibility; `ops/connectors.py`; `ops/package_registry.py` + `ops/work_orders.py` (registry + state machines); `ops/claim_graph.py` dependency invalidation; `ops/authorization.py` unified authz receipts; stage1-workflow-demo-v1 replay exit passed | stage exit met synthetically; multi-package load/untrusted-creator hardening unproven |
| 2 — One manually operated outcome | bounded providers + approvals + receipts; `ops/manual_outcome.py` consent/delivery/outcome/reopen records; `ops/outcome_orders.py` audited order lifecycle (corrections pause+cancel, withdrawal, tombstones, dispute/refund) — e2e-v2 13/13 gate `[MEASURED]` | one accepted *observed* customer outcome — machinery done, needs a consenting owner (`docs/24_OWNER_CALLBACK_PILOT_RECRUITMENT.md`; the `aean-beta` WP-B gate) |
| 3 — Private enterprise marketplace | kernel per-venture scoping (partial); `ops/quotes.py` + `ops/disputes.py` + `ops/settlement.py` (records only, `payment_executed:False`); `ops/marketplace_bridge.py` approval seam; cockpit `/marketplace` + `/orders` read views | org identity/roles, package search, chargeback, review queues, connector SDK, reputation service |
| 4 — External marketplace | — | creator onboarding, purchase/dispute/refund/settlement rails, fraud/tax/jurisdiction controls, portability SDK |
| 5 — Entrepreneurial discovery | entrepreneur engines propose packages | human-approved external goals; portfolio capital allocation; promotion solely on held-out + observed gates |

Cross-face dependencies worth naming:

- Marketplace reputation is only as honest as the receipt stream — it
  inherits Face 3's outcome-pairing machinery; without real outcomes
  it is a counter, not a reputation.
- Connector `autonomy_ceiling` inherits Face 1's permission levels;
  Face 4 cannot exceed Face 1's enforcement.
- Face 2's `real_ability=unmeasured` caps every commercial claim a
  package can make — `ops/outcome_package.py` already refuses listing
  without resolved cited evidence per subject.
