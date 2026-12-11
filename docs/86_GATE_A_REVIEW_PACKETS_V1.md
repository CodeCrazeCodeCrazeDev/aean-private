# Gate-A review packets v1

Date: 2026-11-26. Contract: `gate-a-review-packets-v1`.
Module: `scripts/gate_a_review_packets.py`.
Executable checks: `tests/test_gate_a_review_packets.py`.

## Outcome

`gate-a-review-packets-v1` implements WP-S2.2 of `docs/MEGAPLAN_V2.md`: it
turns the exclusive output of `gate-a-operator-intake-v1` into the two private
reviewer packets Gate A needs, without contacting anyone or granting authority.

## What it does

- Requires the assembled intake directory to contain exactly
  `gate_a_participant_pack_candidate.json`,
  `gate_a_review_inputs_candidate.json` and `manifest.json`, with manifest
  hashes matching the candidate bytes.
- Requires the participant pack to be `candidate_ready_for_independent_review`
  and the review inputs to be `ready_for_external_review`; drafts and blocked
  candidates fail closed.
- Creates two packet directories under a new `data/private` output path:
  - `independent-reviewer/` — participant pack, rendered participant notice,
    intake manifest, frozen technical receipt, technical-review request and
    response template, runbook, participant-pack spec and
    technical-evidence/review docs.
  - `data-protection-professional/` — review-inputs candidate, intake manifest,
    Kenya/compliance and review-input docs.
- Writes `REVIEW_INSTRUCTIONS.md` in each packet stating what the review does
  and does not certify, plus per-packet `packet_manifest.json` and a top-level
  `review_packets_manifest.json` binding both packet manifests.
- `verify` / `verify --packet` recompute hashes, require the exact file set,
  regenerate instruction/notice content from the packet candidates, compare
  static repo sources when present, and keep every authority flag false.

## Safety boundary

Packets contain operator-supplied facts, so `assemble` requires `--out-dir`
under `data/private`. Assembly is exclusive: it refuses existing outputs.
The packet set never records owner consent, verifies reviewer independence,
creates commercial-readiness records, passes Gate A, authorizes recruitment,
pilot execution, external actions, payment or legal clearance, and preserves
`new_spending: "0"`. The operator sends packets; the agent does not contact
reviewers.

## Commands

```powershell
$env:PYTHONPATH='.'
python -m scripts.gate_a_review_packets assemble --input <private-review-folder> --out-dir data/private/gate-a-review-packets/<date>
python -m scripts.gate_a_review_packets verify --out-dir data/private/gate-a-review-packets/<date>
python -m scripts.gate_a_review_packets verify --packet data/private/gate-a-review-packets/<date>/independent-reviewer
```

## Next gate

Unchanged: WP-S2.2 prepares packets only. Gate A still needs the operator's 46
intake facts, the named independent reviewer, the qualified data-protection
professional, signed reviews recorded through `commercial-readiness-v1`, and a
current approved snapshot before any pilot recruitment.
