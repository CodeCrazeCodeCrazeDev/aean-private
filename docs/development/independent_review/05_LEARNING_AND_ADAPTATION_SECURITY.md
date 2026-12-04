# Learning and adaptation verification

Source review of `ops/adaptation_verification.py` and `ops/adaptation_promotion.py` plus the existing offline tests supports an advisory gate only. No production call to `verify_and_evaluate` was found. No economic learning is demonstrated.

| Issue | Source-level finding | Acceptance criterion |
|---|---|---|
| A1 ledger integrity | Lines 37–92 parse raw JSONL, index by ID, check basis and a source ID, with no authoritative chain verification, venture/correction or uniqueness check | Consume the canonical validated ledger and enforce unique active venture-owned outcomes |
| A2 reviewer authentication | Lines 231–251 check caller fields and input digest | Verify identity and independence from authenticated operator store |
| A3 measurement provenance | Lines 211–225 compute supplied pairs independently of the verified outcome values, endpoint or window | Re-derive paired measurements from committed artifacts, units and windows |
| A4 binding | Lines 152–165 omit pairs and verification details; certificate identifier is a short digest | Seal canonical exact measured facts, protocol, source rows and reviewer |
| A5 consent | Lines 95–108 and 195–200 check reference presence, missing scope, subject, expiry, withdrawal and purpose | Verify date-valid scoped authorization from canonical consent state |
| A6 baseline | Lines 47–58 verify bytes against supplied pin, without provenance of the pin | Resolve baseline and pin from a trusted preregistered registry |
| A7 precommitment | Lines 110–128 accept caller commitment, optional artifact and string time comparison | Mandatory authenticated commit receipt, parsed timezone-aware times and precommitted windows |
| A8 statistics | Lines 131–149 use normal approximation at n=2, with no finite, unique unit, missingness or protected-metric checks | Match the frozen paired design, sample and independence rules; validate values and downside thresholds |
| A9 legacy path | `evaluate_adaptation` remains a distinct interface, with no audited production adoption route | Route any future decision through one verified gate |
| A10 authority | Certificate creation changes no mechanism; operator apply route remains outside demonstrated scope | Demonstrate separate operator authorization and trace exact application or disable activation |

The gate's synthetic flag and observed-basis checks are necessary, but do not verify semantic facts. “Promote eligible” has no external effect on this path. The requested activation remains P1 and must remain disabled.

A bounded numerical fixture passed two identical rows into the statistics helper. It reported n=2, SE=0 and both interval bounds 0.05, despite no second independent unit. This measures the missing unit validation without claiming that any real certificate or promotion was produced. [Raw observation](behavior.json)
