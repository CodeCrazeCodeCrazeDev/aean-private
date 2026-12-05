# Executable acceptance specification — acceptance-spec-v1

V1.0 remains NO_GO. This directory is the frozen executable acceptance bar
for the next candidate. It confers no release authority; a fully passing
suite is necessary but not sufficient — independent ratification and
measured platform qualification remain required.

## Contents

| file | role |
| --- | --- |
| `SPECIFICATION.md` | the frozen written specification — lanes, schema, evidence coverage, typed outcomes, ratification trust anchor, modes, preflight integrity, CLI integration |
| `acceptance_suite.py` | the consolidated executable battery (sections A–E); authoritative where prose and code disagree |
| `original_probe.py` | the original 28-case probe, preserved byte-exact from the 5b369e1 review round |
| `final_checks_historical.py` | the 849bd58 review conformance checks, preserved verbatim as historical input (its bare-mapping trust fixture is superseded by the authenticated-commit fixture in the suite — see SPECIFICATION.md §6) |
| `SHA256SUMS` | checksums freezing this specification |

## How the implementation owner runs the battery

In a clean checkout of the proposed candidate, with the declared test
dependencies installed:

```
git checkout <proposed-candidate>
PYTHONPATH=. python <path-to>/acceptance_suite.py acceptance_results.json
```

Exit code 0 means every case matched its frozen expectation. The report
lists every case individually with expected outcome, observed outcome and
rejection reasons — aggregate counts alone are not acceptable evidence.

The suite is expected to FAIL against candidate `849bd58` and earlier:
the defects it encodes are exactly the corrections in progress. Do not
submit a candidate until the complete suite passes in a fresh isolated
checkout, alongside the inventory rebuild, startup verification and the
mandatory pytest suites.

## What the suite covers

- **A** — original 28-case probe (refreshed-digest substitutions, evidence
  omissions, deferred bindings, LF/CRLF equivalence, foreign working
  directory) via the preserved probe as a subprocess.
- **B** — mode separation: preflight without measurements accepted; the
  same package rejected as final; complete authenticated synthetic final
  accepted; preliminary rejected as final.
- **C** — final conformance: the 21 defect classes observed at 849bd58
  (lane tree/inventory provenance, missing Linux lanes, evidence-map subset
  and unrecognized substitution, empty typed fields, caller lane-coverage
  override, attestation-only candidate, every ratification binding-field
  omission/mismatch, self-generated and out-of-history trust records).
- **D** — preflight source integrity: changed mandatory test file rejects;
  missing Git objects fail closed.
- **E** — production CLI integration: preflight acceptance of
  pre-measurement data, final rejection of incomplete data, final acceptance
  only with the trusted candidate and ratification supplied as separate
  inputs, documented generation entry point existence.

## Isolation notice

Every fixture is synthetic and confined to disposable scratch repositories.
The manufactured ratification records are test authority only and can never
authenticate a production attestation: production verification requires the
ratification record resolved from the independent review branch history.
