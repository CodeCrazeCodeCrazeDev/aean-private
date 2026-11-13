# External review v1 — bind reviewer evidence, preserve untested/independence (CG-06)

`external-review-v1` implements the CG-06 `next_change` from
`audit/cognitive_architecture_v1.json`: *"Adversarial review is
internal and automatic entailment is incomplete -> bind external
reviewer evidence and preserve untested/independence state."*

## What it is

`ops/external_review.py` adds the external leg to the
AdversarialFabric without laundering internal review into external
assurance:

- **`bind_external_review`** records an operator-supplied review
  (`reviewer_kind`: human / external_model / external_service /
  unknown) as an unverified claim — target, attack_class, verdict,
  findings, evidence ref + sha256, independence declaration.
  Vocabulary-validated; `independence` may only be `declared` or
  `unknown` — binding can NEVER assert verification.
- **`attest_external_review`** is the only path to
  `claim_status=attested` — an explicit verifier_id act, once per
  review. Attestation means "received and read", NOT independence
  proof (the return value says so).
- **`external_coverage`** projects attack-class cells into three
  honest states: `external` (a review is bound), `internal`
  (adversary fabric activity, no external review), `untested`
  (neither — stays visible). Every external cell carries
  `independence:"declared_unverified"`.

## Honest limits

- Binding records that a review EXISTS and what it SAID — the gap's
  "automatic entailment is incomplete" is preserved: verdicts are
  stored claims, `unverified` until attested, and attestation is
  receipt not truth.
- Reviewer independence cannot be proven by this schema — a bound
  "external" review from a related party still shows
  `declared_unverified`. Real independence evidence is an operator
  judgment recorded elsewhere.
- The agent binds nothing real; the operator supplies actual
  external reviews when they exist.

## Tests

`tests/test_external_review.py` — 5 tests: provenance/hash on bind,
vocabulary fail-closed, attestation explicit+once, coverage matrix
external/internal/untested states, no-fabric all-untested. **5
passed** `[MEASURED]`.
