# V1 acceptance assessment — implementation-side evidence summary

Status: DRAFT for independent verification, 2026-12-05. This document is NOT
an independent verdict. It assembles the exact evidence an independent
reviewer needs to re-verify efficiently, and states the honest structural
limits of same-agent verification.

## Reviewed source and remediation chain

| item | revision |
|---|---|
| original review base (NO_GO) | `3378d54` — verdict document `bf0780c` on `origin/codex/v1-independent-qualification` |
| REL-01 manifest reproducibility | `4b1e598` |
| REL-02 memory portability | `fa601f9` |
| REL-03 candidate binding + three-way anchor | `fa601f9` + `4f3bcd1` |
| REL-02 fail-closed obligations | `6ec40c8` |
| REL-04 scope classification + pin restoration | post-`6ec40c8` batch |
| SEM-01 strict parsing + exclusions | `a44e37d` |

## Acceptance-criteria mapping (original review language → evidence)

**P0 release reproducibility**: "One tip-bound manifest with canonical bytes
and necessary artifact provenance, portable lifecycle report, clean Linux and
declared Windows sweeps with all mandatory assertions green. Disclose excluded
research tests only through a reviewed scope classification."
- canonical bytes: YES — LF-normalized text / exact binary, verifier nonzero-on-stale [MEASURED]
- artifact provenance: YES — drill + selection-pilot restoration chains archived
- portable lifecycle report: YES — platform-labeled memory metric [MEASURED Windows; POSIX simulated]
- declared Windows sweep: YES — verdict recorded with revision
- clean Linux sweep: **NO — unavailable in this workspace; mandatory and absent**
- reviewed scope classification: PROPOSED, awaiting reviewer decision

**P0 runtime qualification**: "Verify exact selected candidate and rejection
through challenge and authorization. Bind committed plan inputs to the
execution receipt. Assert every frozen obligation and reject missing report
evidence. Exercise restart at each declared effect boundary."
- candidate verification: YES — three-way anchor, substitution fails closed [MEASURED 8/8]
- rejection binding: YES — non-executing selections produce no task/execution [MEASURED]
- frozen obligation assertions: YES — fail-closed, zero evidence gaps, 20/20 [MEASURED]
- restart at effect boundaries: YES — crash-before/after/unknown/restart cases carry measured recovery evidence

**P1 rows**: features remain disabled — exclusion is STRUCTURAL (no import
path), proven 5/5. SEM-01 additionally repaired (strict parsing, 8/8).

## What the evidence does NOT establish

1. Linux verification of the final candidate — the original Linux sweep is
   the only Linux measurement; it measured the pre-remediation tree.
2. Independent confirmation — all verification here is implementation-side.
   Same-agent verification is structurally weaker regardless of care taken.
3. Class-C numerical defects — real on Linux, disclosed, unfixed by design
   (suspended research; correction would be a new research task).
4. Usefulness of generated strategy — structural quality only, ever.

## Assessment

The substance points one way regardless of who signs: the four P0 release
blockers have verified corrections on Windows with frozen regression intact,
but the review's own gate requires clean-Linux mandatory verification of the
final immutable candidate, which this workspace cannot produce. The honest
verdict-shaped statement: **remediation evidence supports CONDITIONAL_GO
pending (a) Linux re-verification of the frozen candidate, (b) reviewer
acceptance of the REL-04 scope classification, (c) independent reproduction
of the acceptance tests. Until all three, NO_GO stands.**
