# Unified decision envelope v1

Date: 2026-11-14. Contract: `decision-envelope-v1`.

AEAN's existing business gate, software-selection workflow, economic model and
Executive Core use different words for incomplete evidence, abstention, review,
stopping and pivoting. That fragmentation makes orchestration and human review
error-prone. This adapter normalizes those outputs without replacing or hiding
the complete source decision.

## Common dispositions

- `investigate`: gather consequential missing evidence;
- `clarify`: resolve a specific ambiguity or constraint;
- `review`: the result may enter operator review, but is not authorized;
- `defer`: evidence is directionally interesting but insufficient;
- `abstain`: no defensible choice exists, including unknown source statuses;
- `stop`: the current line should not continue;
- `pivot`: preserve learning and consider a different approach; and
- `blocked`: policy or attempted self-authorization prevents progression.

Every envelope preserves the full source result and a canonical SHA-256,
extracts visible missing inputs and conflicts where available, and records the
source-specific status. Unknown status values abstain rather than silently
mapping to action. Any source result that asserts its own build, purchase,
payment, action or external authority is changed to `blocked`; every authority
field in the envelope remains false.

This is a vocabulary and integrity bridge. It does not decide whether source
evidence is true, certify forecast quality, approve an experiment, or execute
an action. The independent kernel remains required.

## Executive Core integration

Every normal `ExecutiveCore.tick()` exit now carries a `decision_envelope` and
`action_authorized: false`. A `source_decision` input can route an existing
business-gate, software-selection or economic-model result through the same
normalizer. The full source output remains embedded and hashed. The route does
not call a tool, create an approval, or bypass the kernel. Unknown domain
statuses abstain, while attempted self-authorization returns `blocked`.

## Verify

```powershell
$env:PYTHONPATH='.'
python -m scripts.decision_envelope verify
python -m pytest tests/test_decision_envelope.py -q -p no:cacheprovider
```

Source: `ops/decision_envelope.py`. Frozen mapping:
`audit/decision_envelope_v1.json`. This work resolves vocabulary fragmentation;
real decision quality and appropriate abstention still require fresh held-out
and real-customer evaluation.
