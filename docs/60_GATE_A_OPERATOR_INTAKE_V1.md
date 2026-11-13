# Gate-A operator intake v1

## Purpose

`gate-a-operator-intake-v1` is the boundary for supplying the 46 real operator
facts that the participant pack and external-review briefs currently lack. It
only accepts fields already reported as blockers by those source contracts.
Approval fields, owner consent, legal conclusions and permissions cannot be
entered through this interface.

The committed intake template is intentionally blank. Its validity means the
question set is current; it does not mean the facts exist.

## Operator workflow

1. Copy `templates/gate_a_operator_intake_v1.json` to a private, access-
   controlled working location.
2. Replace each `null` answer with the actual operator fact. Do not enter
   customer or prospective-owner data.
3. Review field names without exposing answer values:

   ```powershell
   $env:PYTHONPATH='.'
   python -m scripts.gate_a_operator_intake questionnaire --input <private-intake.json>
   ```

4. Validate the facts:

   ```powershell
   python -m scripts.gate_a_operator_intake check --input <private-intake.json>
   ```

5. When validation reports zero blockers, create non-overwriting review
   candidates:

   ```powershell
   python -m scripts.gate_a_operator_intake assemble --input <private-intake.json> --out-dir <private-review-folder>
   ```

The output contains the completed participant pack, the two completed review
briefs and a hash manifest. The command prints paths and hashes, not supplied
values. The output folder must be a new path; the command refuses an existing
directory so retries or concurrent requests cannot overwrite a packet.

## What remains after assembly

Assembly does not complete professional review, record owner consent, create a
kernel readiness record, pass Gate A, authorize recruitment, authorize a pilot
or grant legal clearance. Applicable qualified reviewers must assess the actual
facts and current artifacts. Only reviewed evidence may then enter the kernel's
commercial-readiness workflow.

Zero new spending and no external actions remain enforced by the contract.
