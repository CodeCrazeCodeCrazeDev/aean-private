# AEAN Architectural Decisions

Contract: `aean-constitution-v1`. Each ADR is mirrored in
`audit/aean_constitution_v1.json` `decisions`; the verifier requires every
field. The older chronological log `docs/DECISIONS.md` stays in force; this file
holds decisions taken under the constitution. Changing a protected path or
promoting a capability requires a new or amended ADR here
(`scripts/aean_constitution.py check-diff`).

## ADR-001 — Adopt the Economic Ecosystem Architect constitution as a layer over the existing owner brief

- **Problem:** The 2026-11-25 master directive redefines AEAN's identity; the repo already has an owner brief, megaplan guardrails and ~25 mandate/coverage contracts.
- **Alternatives:** Replace the owner brief and megaplan; Rewrite the architecture to match the twelve domains; Prose-only constitution with no checks; Constitution layered on existing rules, stricter rule wins, mechanized checks
- **Selected:** Layered constitution (docs/AEAN_CONSTITUTION.md) with the stricter rule applying on conflict; existing gates, frozen protocols and labels unchanged.
- **Evidence:** [REPO] .devin/rules/*.md, docs/33, docs/38, docs/61 already encode the same governance; directive forbids destructive conformance.
- **Rejected:** Replacement loses the measured Phase-2 thesis and gate order; rewrite violates 'preserve working functionality'; prose-only cannot be enforced.
- **Known risks:** Document sprawl: a fourth mission/coverage document. Mitigated by making this the entry point and indexing the older ones.
- **Reversal criteria:** Operator revokes the directive, or a later ADR consolidates mission documents.

## ADR-002 — New capability registry with directive vocabulary, mapped onto the existing register

- **Problem:** docs/CAPABILITY_REGISTER.md uses a different status vocabulary (QUALIFIED-FOR-SCOPE, SIMULATOR-QUALIFIED, IMPLEMENTED-UNTESTED) over 20 entrepreneur catalog domains.
- **Alternatives:** Rename statuses in the existing register; Replace the existing register; New domain-level registry citing the old one, with a vocabulary map
- **Selected:** New docs/AEAN_CAPABILITY_REGISTRY.md generated from audit/aean_constitution_v1.json; old register kept unchanged and mapped.
- **Evidence:** [REPO] existing register is cited by older contracts' verifiers; changing it would break them.
- **Rejected:** Renaming breaks dependent verifiers; replacing requires deletion (operator disposition).
- **Known risks:** Two registers can drift.
- **Reversal criteria:** Operator approves consolidating into one register.

## ADR-003 — Structured state + statistical baselines are the world model; neural forecaster rejected

- **Problem:** Domain II requires world models chosen by empirical comparison.
- **Alternatives:** Neural world model; Persistence/EWMA/ridge structured state; Ensemble
- **Selected:** Structured state + statistical baselines (econ-wm-baseline-v1).
- **Evidence:** [REPO] docs/80: persistence 0.08-0.14 and ridge 0.10-0.20 vs neural 0.30-0.49 1-step bin miss; neural wins 1/19 fields; audit/econ_wm_baseline_v1.json neural_wm_justified:false.
- **Rejected:** Neural forecaster loses on 18/19 fields; ensemble shares the backbone and is not independent evidence.
- **Known risks:** The measured artifacts are in untracked data/ (G01).
- **Reversal criteria:** A neural model beats persistence and ridge on held-out, decision-relevant metrics with interval coverage under a frozen protocol.

## ADR-004 — Review gates as a stdlib verifier inside pytest, plus an opt-in diff gate

- **Problem:** The directive requires automated gates for tests, promotion evidence, ADRs, and protection of security/financial controls.
- **Alternatives:** GitHub Actions CI; pre-commit framework; pytest-run verifier + git-diff gate script
- **Selected:** scripts/aean_constitution.py verify (run by tests/test_aean_constitution.py) and check-diff --base <ref>; sha256 pins on control files.
- **Evidence:** [MEASURED] no .github/, .githooks/ or .pre-commit-config.yaml in the repo; no new dependencies allowed (requirements.lock.txt).
- **Rejected:** CI needs repo settings the agent does not control; pre-commit adds a dependency.
- **Known risks:** Pins create re-pin churn on legitimate security edits; check-diff only runs when someone runs it.
- **Reversal criteria:** CI is added (then run check-diff there), or pin churn exceeds its detection value.

## ADR-005 — Do not expand multi-agent orchestration

- **Problem:** Domain XI warns that more agents is not more intelligence.
- **Alternatives:** Multi-agent topologies; Single deterministic workflow
- **Selected:** Single deterministic workflow; multi-agent topologies REJECTED for now.
- **Evidence:** [REPO] evaluation/mass001 results and docs/81: multi-agent topologies cost more calls with no accuracy gain.
- **Rejected:** Multi-agent: higher cost, correlated self-checks.
- **Known risks:** Some future task may benefit from decomposition.
- **Reversal criteria:** A preregistered experiment shows a measured accuracy gain at bounded cost.

## ADR-006 — First ecosystem experiment is a new stdlib supply-network simulator, preregistered before it is built

- **Problem:** Domain V has no implementation; the directive asks for the smallest end-to-end ecosystem design experiment.
- **Alternatives:** Extend env/economy.py to many firms; LLM-agent population; New small deterministic stdlib network simulator (env/supply_network.py) with three arms
- **Selected:** Preregister eco-supply-v1 now (audit/aean_constitution_v1.json reference_experiment); build and run it as the next work package.
- **Evidence:** [REPO] env/economy.py has one controllable firm and a 19-field obs layout pinned by sealed checkpoints (AGENTS.md); no multi-participant code found.
- **Rejected:** Extending env/economy.py risks frozen-protocol dynamics; LLM agents are costly and unvalidated.
- **Known risks:** A toy network can be designed so AI wins; mitigated by predeclared thresholds, held-out families and an optimization arm.
- **Reversal criteria:** Experiment shows no arm beats the deterministic baseline: record the negative result and stop Domain V work.

## ADR-007 — Trading system stays decoupled

- **Problem:** Domain VII allows interfaces to a separate trading system but forbids coupling and assuming trading profits fund operations.
- **Alternatives:** Import trading_bot; Defined read-only interface later; No interface
- **Selected:** No coupling now; any future interface read-only and behind kernel authorization.
- **Evidence:** [MEASURED] no AEAN module imports trading_bot; it appears only as an editable install in requirements.lock.txt.
- **Rejected:** Direct import couples deployment and risk domains.
- **Known risks:** None now.
- **Reversal criteria:** A justified Domain VII experiment needs market data, approved by the operator.


## ADR-008 — eco-supply-v1 selects conventional optimization; AI surrogate trailed by 4.0 pp

- **Problem:** Preregistered experiment eco-supply-v1 (ADR-006) tests whether a bounded intervention on a 5-firm, 3-segment, 26-week simulated supply network reduces unmet demand without insolvencies or unacceptable participant loss, and whether AI-assisted design beats a deterministic rule and a conventional optimizer under identical conditions.
- **Alternatives:** Keep deterministic_baseline; Keep conventional_optimization; Promote ai_assisted_design; Stop Domain V on negative result.
- **Selected:** Keep conventional_optimization (simplest sufficient accepted arm); record eco-supply-v1 as simulated-only evidence; promote C08 to IMPLEMENTED, C14 to EXPERIMENTAL, and C22 to VALIDATED (synthetic scope only, real_world_evidence: none).
- **Evidence:** [MEASURED] evaluation/eco_supply_v1/results.json (5 preregistered levers, 6 dev seeds, 6 held-out seeds across demand_shock/supplier_outage/credit_tightening, 2000-call budget): all three arms accepted on held-out — conventional_optimization achieved +21.8% relative unmet-demand reduction (95% CI [+12.7%, +30.9%], Holm p=8.64e-06, 0 new insolvencies, -1.8% median participant profit delta, 0 violations, 1560 calls); ai_assisted_design achieved +17.8% (95% CI [+9.8%, +25.9%], Holm p=3.01e-05, 0 new insolvencies, +1.9% median profit delta, 300 calls); deterministic_baseline achieved +13.0% (95% CI [+2.5%, +23.5%], Holm p=0.0155, 0 new insolvencies, -3.0% median profit delta, 0 calls).
- **Rejected:** Promoting ai_assisted_design (trailed conventional_optimization by -4.0 pp, missing both the +5.0 pp margin and the equal-at-half-compute rule) or post-hoc tuning after seeing held-out results.
- **Known risks:** Results are purely simulated (provenance: simulated, simulation_counts_as_real_outcome: false) and do not establish real-world supply-chain validity or economic profitability.
- **Reversal criteria:** A future preregistered experiment with an improved AI designer beats conventional_optimization by >=0.05 abs on held-out or matches it at <=50% compute/calls, or real-world supply-chain pilot data invalidates the simulator dynamics.

## ADR-009 — Reconcile master governance with the hardened feature-line control plane

- **Problem:** The master constitution/store-bridge batch pins master-era hashes, while the active feature line contains later security hardening in `ops/kernel.py`, `ops/approvals.py`, `ops/controls.py` and the Megaplan-v2 guardrails. Without a reviewed re-pin, the constitution verifier reports protected-path drift even when the drift consists of stricter controls.
- **Alternatives:** Revert the feature line to master-era control files; keep the constitution unintegrated; silently edit hashes; review the concrete diffs and re-pin only after documenting why the feature-line versions are at least as strict.
- **Selected:** Review and re-pin the reconciled feature-line control files. Master governance is layered on top; the stricter Megaplan-v2 sequencing and the feature-line kernel/control hardening remain in force.
- **Evidence:** [REPO] `ops/kernel.py` adds bounded tool results, venture ownership projections and hash-chain canonicalization; `ops/controls.py` rejects non-finite caps/spend and missing ledger amounts instead of uncapping spend; `ops/approvals.py` counts failed approved-path receipts when checking orphan execution; `.devin/rules/megaplan-guardrails.md` retains stricter Megaplan-v2 stage gating. `ops/authorization.py` carries a behaviorally inert pre-existing import-only workspace delta preserved rather than silently discarded.
- **Rejected:** Reverting to master-era files would remove measured hardening; leaving governance absent violates the master directive; silent hash edits would bypass review.
- **Known risks:** Hash pinning is not semantic proof. The re-pin records the reviewed integration state and requires future protected-path changes to carry their own ADR/evidence.
- **Reversal criteria:** A concrete security regression is demonstrated in any re-pinned file, or the operator directs a different branch reconciliation after inspecting the diff.

## ADR-010 — Venture-scoped event ownership and batch transaction atomicity in ops/kernel.py

- **Problem:** The constitution verifier reports `protected_path_drift: ops/kernel.py` because two post-ADR-009 commits changed the kernel: `620205b` (venture-scoped event projections, `venture_id` threaded through artifact/task transactions) and `2895c6a` (`batch_tx` atomic batching with `_tx_depth` tracking, closing a defect where a multi-row jsonl import could land partially). Without review the drift is indistinguishable from unauthorized control-plane modification.
- **Alternatives:** Revert both commits and lose memory isolation plus atomicity; re-pin silently without review (violates the review mechanism's purpose); review the concrete diffs and re-pin only if both changes preserve or strengthen the kernel's invariants.
- **Selected:** Review and re-pin. Both changes strengthen kernel invariants: (1) venture-scoped event projections close an ownership gap — cognitive memory reads can no longer conflate cross-venture events, and unattributable legacy rows are excluded rather than guessed; the authoritative audit chain itself is unfiltered; (2) `batch_tx` enforces all-or-nothing semantics for multi-mutation batches — a state change can never land without its audit event, and now a batch cannot partially land. Commit/rollback deferral preserves hash-chain ordering because `_append_event` still runs per operation inside the batch.
- **Evidence:** [REPO] diffs inspected line-by-line in this review: `620205b` adds `_event_venture_id`/`events_for_venture` (read projections, no write-path alteration) and threads `venture_id` through `store_artifact`/`spawn_task` transaction data; `2895c6a` adds `_tx_depth` counter and `batch_tx` contextmanager with correct decrement-on-exception in both paths. [MEASURED] per the commit records: UCR 20/20, EAC 13/13, OD 4/4, AST FI 16/16, 315/315 kernel-adjacent tests passed after the `_tx` change; the full-suite failures observed 2026-12-02 are in unrelated frozen-artifact areas (nanbeige availability, gate-A review packets), not kernel behavior.
- **Rejected:** Reverting would reopen the jsonl-import atomicity defect (partial import states with intact-looking audit chains) and the cross-venture memory conflation. Silent re-pin without this record would normalize unreviewed control-plane drift.
- **Known risks:** Hash pinning is not semantic proof; `batch_tx` correctness depends on `_tx_depth` never leaking across exceptions — the decrement in both the `try` and `except` paths was verified in review, but nested-batch edge cases beyond two levels are covered only by the cited test suite, not proof.
- **Reversal criteria:** Any demonstrated case where `batch_tx` commits partial state, where `events_for_venture` alters the authoritative chain, or operator direction after inspecting the diffs.
