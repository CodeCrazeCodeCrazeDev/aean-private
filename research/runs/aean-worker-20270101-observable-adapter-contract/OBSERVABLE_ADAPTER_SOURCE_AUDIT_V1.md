# AEAN observable-state adapter source audit v1

Date: 2027-01-01
Status: SOURCE_AUDIT_COMPLETE; ADAPTER_NOT_IMPLEMENTED; NO_TEST_EXECUTION; NO_TRAINING; NOT_QUALIFIED.
Repository: CodeCrazeCodeCrazeDev/aean-private (repository ID 1454963945).
Verified base commit: d13c1b5b4ac60c2d3623ada91315e3b1f3a19e0b.
Frozen NAD delivery contract: 7eb4f715cfc493c440e3517c700758004dce0e37; file blob 118f134043a1a0dd9e0c3132e62a325977909641.
Prior stable handoff blob at start: e0a87d50f9e1c12c636e666e6b5d3f6f2a4322e1.
Prior worker checkpoint: research/swarm-aean/worker-20261231-context-causal-discovery, commit 7e26b8e9894af71774684517925d37fbca8d6efe.

## Work-unit objective and acceptance criteria

Recover the authoritative adapter requirement and inspect the exact pinned K3/EFM/typed-decision source. Determine whether the existing code already exposes the approved observable economic state/action contract. A successful engineering delivery would require a source implementation tied to the approved schema, unit/mask/provenance tests, finite-value and temporal-cutoff tests, and a runnable CPU smoke test. Falsifiers include: treating missing observations as zeros without an availability mask; allowing future-dated observations into a decision state; treating observational association as an intervention response; emitting a causal mechanism claim without an identification status; or silently changing the frozen model/decision contract.

## Source identities and inspected files

All three files below were fetched from the exact Devin source commit 7777d80a638eb7f96baa5e883c679a8287d18dac, not from a mutable default branch.

1. aean/model_v1.py — blob 12c95daf852fadde6cc8a443082d362aaf912900.
2. aean/typed_decision.py — blob ac13f6edd4ed64bb4b2bd1e5dc62b64a43574ed2.
3. aean/model.py — blob 66ec74e022ab39aa7b1e3a19321c3477e6176ac0.
4. aean/config.py — blob 0d876fbc1b52eaebe459576b57dcf0e50e57e5a2.

The frozen delivery gate explicitly requires a justified adapter from observable economic state and action catalog to typed outcome/decision surface, explicit unknown and abstain status, and exact source/test evidence. It points to model_v1.py and typed_decision.py as reusable untrained skeletons. The current handoff still records the operator-approved observable schema/action catalog and authoritative adapter contract as absent. Devin NEXT_ACTION.md and IDENTIFIABILITY_PREFLIGHT_SPEC_V1.md at the guessed repository-root paths on devin/research-swarm-jepa-controls returned 404; no claim is made that the branch or documents do not exist at another path.

## Findings from source inspection

- model_v1.py composes the local K3 backbone, EFM heads and typed-decision head. Its own module documentation explicitly labels the machinery untrained and the doc-87 evaluation contract unmet.
- aean/model.py accepts token IDs plus an optional tensor state. Its EFM outputs include beliefs, action logits/parameters, value, regret, uncertainty, death-mode logits, reward prediction and generic binned world-model fields. This is a neural output surface, not an authoritative economic observable schema.
- aean/config.py defines generic dimensions such as 16 beliefs, 11 action types, 19 world-model state fields and 16 bins. These dimensions do not establish field identity, units, timestamp semantics, missingness semantics, source provenance, action preconditions, or whether a datum is observed versus intervened upon.
- typed_decision.py structurally guarantees a finite verdict vocabulary (recommend/defer/abstain), catalog-bounded candidate IDs, binned fields and a finite nonnegative epistemic scalar. It does not encode why a claim is unidentified, what source/time cutoff supports it, whether an action is observational or interventional, or whether a causal mechanism is known/unknown.
- The current code therefore provides reusable model machinery and a schema-valid decision grammar, but it does not close the frozen observable-adapter requirement. A tensor's shape is not a semantic contract.

This is a source-level audit only. No claim is made that the code fails its existing tests; tests were not executed in this environment.

## Proposed adapter contract (design only; not implemented)

Version: AEAN-OBS-ADAPTER-0.1-PROPOSED.

The adapter should be a pure, deterministic boundary between an operator-approved economic record and the existing typed decision surface. Required logical groups:

1. Identity: schema_version, entity_id, decision_id, ordered field IDs and units.
2. Time: observation timestamps, event-time versus ingestion-time distinction, decision_cutoff, horizon, timezone/clock policy.
3. Values: typed numeric/categorical values, explicit Boolean availability mask, quality/status code, optional measurement uncertainty.
4. Provenance: source ID, source version/hash, transformation ID, license/admissibility reference, and lineage per field. Restricted correspondence or personal identifiers must never be copied into public artifacts.
5. Action catalog: stable action ID, preconditions, allowed parameter schema/units, affected observable fields, reversibility, stakeholder constraints, and whether action is merely proposed or actually observed as an intervention.
6. Identification: claim class (predictive/associational/interventional), assumption-set ID, support diagnostics, confounding/selection warnings, mechanism status (identified/context-dependent/unknown), and reason-coded abstention.

Required invariants:
- Missing != zero; unavailable values are masked and cannot silently become evidence.
- No feature timestamp later than decision_cutoff may enter the decision state.
- Entity and time split metadata must be fixed before evaluation; preprocessing is fit only on training partitions.
- A change in action catalog or field order must fail schema validation, not silently reinterpret logits.
- Observational predictions must not be relabeled as do-intervention outcomes.
- Unknown/unsupported mechanisms must map to defer/abstain with a reason, not a confident causal claim.
- Provenance and admissibility are checked before data reaches a model.
- The adapter has no execution authority and cannot submit actions.

## Literature-to-hypothesis update

New dedup key: arXiv:2609.11897v1 (10 Sep 2026).

Zi-Rong Li, Si-Yang Liu, Tian-Zuo Wang, Han-Jia Ye, “CausalArena: Benchmarking Causal Discovery in the Foundation Model Era.” 47-page full PDF inspected at https://arxiv.org/pdf/2609.11897. arXiv preprint v1; no peer-reviewed venue established in the inspected record. The paper describes 1,200 executable SCMs across synthetic, semantic-operational and formula-grounded families, with observational and interventional protocols, and reports substantial rank shifts across families. It argues for breadth, freshness, grounding and diagnosability, and warns about pretraining/evaluation overlap. The benchmark's initial public release is described as half of each family with the remainder reserved for held-out leaderboard updates. These are the authors' claims, not AEAN results.

Limitations for AEAN: SCM/DAG recovery is not equivalent to economic planning, stakeholder equilibrium or policy counterfactual identification. The paper's benchmark is not an authorization to train AEAN. Public benchmark exposure creates contamination risk; synthetic and public SCM success cannot qualify real-world causal claims. Dataset/code/model licensing was not established from the inspected paper PDF. No benchmark assets were downloaded or reused.

Project hypothesis H-AEAN-OBS-01 (proposed): AEAN's observable adapter must preserve time, availability, provenance and intervention status as typed first-class data; a model that receives only untyped values/tokens cannot safely distinguish missing evidence, stale evidence and intervention response. The first test should be contract-level and untrained, then authorized matched-information diagnostics can compare pooled statistical controls, explicit rules/VoI and any neural candidate. CausalArena's multi-family results argue against one-family-only qualification, but do not establish that its benchmark should be adopted wholesale.

Future falsification tests:
- Inject unavailable values and prove they cannot be interpreted as zeros.
- Inject post-cutoff observations and prove the adapter rejects or excludes them.
- Permute field order or change schema version and prove a hard validation failure.
- Mark a record observational while supplying an intervention label and prove the mismatch is rejected.
- Remove support or violate the declared identification assumptions and prove the output becomes unknown/abstain.
- Verify identical observable information across ridge, rules/VoI, pooled ERM and candidate-model arms; report entity-disjoint and chronological results separately.

## Execution and resource record

No local checkout, Python process, test suite, forward pass, CPU benchmark, training, dataset acquisition or inference was available/performed in this run. CPU thread count, peak RSS, latency and throughput are therefore NOT MEASURED (not zero). No synthetic dataset was generated. Additional spend: USD 0.

## Blockers and safe alternatives

Blocker classification:
- Scientific/governance: approved observable schema and action catalog absent.
- Interface/coordination: authoritative Devin adapter contract not recovered at known root paths.
- Approval: neural training pause and positive prospective preflight remain binding.
- Data/legal/ethics: CAUSEE/PSED and other restricted sources remain inadmissible absent source-specific permission and ethics determination.
- Review: independent reviewers/adjudicator and operator signoff remain required; FinNLI still requires two reviewers plus adjudicator.

Remedies considered:
A. Invent an economic schema and implement against it. Rejected: violates operator approval boundary and creates a misleadingly concrete but non-authoritative adapter.
B. Implement a generic adapter with guessed fields. Rejected: field IDs, units, cutoff and action semantics are exactly the missing contract; guessed defaults could cause silent semantic corruption.
C. Preserve exact source audit and propose testable invariants, then wait for the authoritative contract while doing separately authorized work. Selected.

## Next action

Coordinator/operator: provide the approved observable schema, action catalog, authoritative Devin adapter contract, and permitted source/admissibility matrix. Then implement the smallest deterministic adapter with the invariants above, test it against the frozen typed-decision interface, and run CPU smoke tests only after confirming the exact source tree and test environment. Keep all weights untrained until positive prospective identifiability preflight and operator/independent reviewer authorization. Separately continue ARC-0046 recovery only when an exact raw object/contract reference is supplied; do not repeat the already failed guessed path.