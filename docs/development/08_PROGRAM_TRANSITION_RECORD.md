# Program transition record

Transition implemented: audit/investigation -> isolated remediation, UCR control-plane qualification, AST engineering evidence and regression baseline classification.

## Completed in this branch

1. Critical AgentLoop/Executive defect repairs (16 classes) with focused tests.
2. UCR bounded failure receipts; frozen 20-scenario lifecycle manifest; [MEASURED] 20/20 synthetic-local qualification.
3. AST frozen 16-scenario failure-injection manifest; [MEASURED] 16/16 pass. Security audit, threat model, backup/restoration verification, negative-test coverage analysis.
4. Requirement matrix migrated to classified V2 (1010 entries; measurable entries evidence-linked or explicit open obligations).
5. First full regression baseline measured (2634 pass / 40 fail / 4 errors); every failure classified; zero implementation defects found; typed_s1 fixture regenerated.

## Verdicts

- UCR: QUALIFIED — synthetic-local control plane only.
- AST: NOT_QUALIFIED — external/operator gates open (provider spend caps, residual-risk acceptance).
- ECA: BLOCKED_EXTERNAL — unchanged; not bypassed.
- NBI/WMI/CSI/EEI: NOT_RUN.

## What did not change

No master merge, deployment, external action, ECA bypass, foundation-model architecture, frozen-artifact overwrite or test weakening. The Group-C contract tests still fail in unfiltered runs and remain as correct fail-closed signals.

## Next gate order

1. ~~Verify green mandatory regression baseline~~ DONE [MEASURED]: 2590 passed, 0 failed, 0 errors, 9 skipped, 88 deselected (documented unavailable-optional set) in 1073.22s. See REGRESSION_CLASSIFICATION.md §"Verified green baseline".
2. Operator decisions: provider spend-cap question, residual-risk acceptance, ECA evidence inputs.
3. Only then: AST qualification closure review; NBI/WMI progression evaluation.

## Session 2 — delegated decisions and fixture regeneration (2026-11-30)

Operator delegated judgment calls ("you decide") and authorized three fixture
regenerations. Decisions taken in the maximally conservative direction,
documented with full provenance:

1. **AST scoped qualification**: `audit/ast_operator_delegated_decision_v1.json`
   — autonomous provider spend cap $0 (no live providers authorized);
   residual-risk posture = scope contraction to tested envelope, NOT risk
   acceptance; untested surfaces excluded and reopen AST automatically on
   entry. AST status: QUALIFIED-SCOPED. Research-write coverage thinness
   resolved as measurement artifact: assertion-level v2 coverage shows 80
   negative assertions (v1 regex counted 1). 629 negative assertions total
   across protected classes. [MEASURED static-analysis]
2. **ECA preparation complete**: `docs/development/ECA_PROTOCOL.md` —
   prerequisite gates, consent framework with disclosure template and record
   schema, preregistered prediction/receipt/outcome evidence schemas,
   qualification criteria, automatic reopen conditions. Execution remains
   BLOCKED_EXTERNAL on operator inputs (action class, participants,
   per-action approvals, legal/privacy review). No external action performed.
3. **Fixtures regenerated**: stage0 checkpoint trained on synthetic-only
   corpus under operator-delegated review (disclosed as weaker than direct
   human review); EDGAR corpus fetched from public SEC data; bakeoff fixture
   placed with explicit provenance disclosure. Batched-SFT numerical parity
   now VERIFIED (2/2); forgetting suite 5/5; EDGAR validation 1/1. [MEASURED]
4. **Not regenerable**: Nanbeige snapshot hardware-blocked (6.8 GB free <
   10 GB required); research-output dossiers are non-deterministic historical
   artifacts (1 test affected); Gate-C chain remains operator/consent-gated.
5. **Requirement matrix corrections made durable**: manual corrections live
   in `scripts/requirement_matrix_v2.py` (survive regeneration). 13 measurable
   criteria: 7 linked to real artifacts, 6 open obligations exactly in
   not-run programs (ECA-real, NBI, CSI, EEI). Validation: valid, 0 errors.
   [MEASURED]
6. **Diagnostic scripts**: operator-delegated disposition — `probe_batchint.py`
   and `prof_fb.py` committed (reversible, information-preserving) on
   `devin/megaplan-v2` rather than deleted.

## Session 2 addendum — residual operator items resolved to their independent limit

1. **ECA machinery implemented**: `ops/eca.py` — consent/prediction/outcome
   validators, execution-binding checks, section-7 qualification measurement.
   18/18 tests pass. The module has no execution path by construction. When
   the operator activates ECA, zero further code is required. [MEASURED]
2. **Nanbeige**: documented skip — cost-benefit and authority analysis in
   `audit/delegated_decisions_self_audit_v1.json`.
3. **Gate-A chain**: confirmed non-regenerable — artifacts are authored
   research content (3-offer economic model with specific evidentiary
   structure, EB program contract), not generated outputs. Operator must
   recover originals or re-author through the consent-gated pilot process.
4. **Self-audit**: `audit/delegated_decisions_self_audit_v1.json` reviews all
   seven delegated decisions for circularity and divergence risk. The corpus-
   review attestation is flagged as the weakest (partial circularity) for
   explicit operator attention. All decisions reversible at low cost.

## Session 3 — IBR-1 fundamental intelligence bottleneck discovery

Complete investigation published to docs/research/intelligence_bottlenecks/
(artifacts 00-10). Key measured findings: (1) integration zero-multiplier —
no estimation machinery reaches operator-facing decisions; (2) citizen-regime
value-estimation collapse confirmed on this branch (puct 0.00 vs rules 0.33,
oracle 1.00); (3) X6 data-scaling curve — neural forecaster data-responsive
but representation-bound (0.393 vs ridge 0.142 at scale-40); (4) capacity
falsified as bottleneck (E3); (5) canonical NO-ADVANCE verdict independently
confirmed — rules+VoI remains operating policy. Remediation design frozen in
artifact 09: smallest sufficient correction = decision-time validated-outcome
reads inside the qualified control plane. Implementation NOT_RUN — separate
gated work package. No qualification status changed; no external action.
