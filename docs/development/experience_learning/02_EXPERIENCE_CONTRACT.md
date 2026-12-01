# EECLA Phase 1 — experience contract (implemented)

`ops/economic_experience.py` — `EconomicExperience` dataclass,
`CONTRACT_VERSION = 1`.

Fields: experience_id, venture_id, environment_id, env_mode
(synthetic | historical_replay | live_observational | shadow_decision |
authorized_intervention), evidence_class (simulated | inferred |
reported_by_source | observed | operator_input), observed_at, known_at,
initial_state, objective, candidates, selected, authorization_reference,
execution_receipt, predicted, realized, outcome_maturity
(pending|partial|mature|unverifiable), verification_status
(unverified|duplicate|verified|conflicting), attribution_uncertainty,
economic_costs, policy/model versions, provenance, data_use_restrictions.

## Enforced invariants (tests 5/5)

- `authorized_intervention` REQUIRES `authorization_reference` — refuses otherwise.
- `known_at < observed_at` rejected (future information).
- `simulated` evidence can never be `verification_status=verified` nor carry
  realized basis `observed` — synthetic ≠ observed is structural.
- `provenance.source` mandatory; attribution uncertainty bounded [0,1].
- Cross-venture isolation: venture_id is a required, non-optional field.

## Exit gate: QUALIFIED_WITH_LIMITATIONS

Contract + provenance + leak test + unauthorized-intervention rejection +
synthetic/observed separation all enforced at construction. Live/
shadow modes are *representable* but no live adapter exists yet.
