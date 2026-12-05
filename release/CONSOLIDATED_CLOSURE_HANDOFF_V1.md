# Targeted authority and strict schema closure — handoff to independent review

Candidate: `0ce15702758ef2a264513eb77076825fbd34d68f`
Git tree: `17ca65eac056089e0e72c4434366a9858db46a97`
Canonical inventory identity (sha256-lf-canonical):
`6f64e5d0fe8bdf26f9859cadf20f937b4297f42e8dcd4c4fb1d4517bf1d5024a`
Mandatory node-list identity:
`5ebd441507d4e2b4ba508176bda396270fe752dd9cc6ed3c95addd3819dfb4cf` — 698 nodes
Frozen executable acceptance specification: `6ff2564ba93eedebb314f24d429bf505dceef18a`
Authorized acceptance contract: `4002c9a0df3c9078ede80cb7403767b6ea1b4b2e`
Independent rejection answered: `33ccaf8756d0cbd38bb8311e26e005d7e85c1183`

V1.0 remains NO_GO. This document confers no release authority. The final
mandatory acceptance sweep has NOT been run; it remains gated on independent
INVENTORY_RATIFIED. Codex retains final GO / CONDITIONAL_GO / NO_GO authority.

## Scope

One narrow release-integrity correction of the three independently reproduced
security defect classes. No verifier redesign, no architecture changes, no new
features. Complete diff: 4 files in scripts/, +597/−34 lines.

## The three corrections

### 1. Ratification decision binding (spec §6)
The attestation's ratification block decision must replicate the authenticated
record's exact `INVENTORY_RATIFIED` string — strict type equality. Missing,
null, boolean, `INVENTORY_REJECTED`, `NO_GO`, unknown strings and any
disagreement reject. Enforced in the production final CLI: the contradictory-
decision reproduction now returns exit 1 (was exit 0 with "ATTESTATION VERIFIED").

### 2. Acceptance contract authorization (spec §6.5)
The contract must be the pinned independently authorized revision
`4002c9a0df3c9078ede80cb7403767b6ea1b4b2e` (constant set in the verifier,
itself pinned by the candidate hash — any successor requires independent
review of a new implementation revision carrying it). Additionally: 40-hex
lowercase format, the commit must exist as a git object, and its content must
be retrievable. The forty-ones nonexistent SHA rejects even inside the trusted
review history. Two caller-provided values agreeing is not authority.

### 3. Trust anchoring hardening (spec §6)
- `--review-ref` can no longer substitute the anchor: disagreement with the
  trusted reference refuses with exit 2 in both the verifier CLI and the
  generation entry point (the frozen suite's agreeing usage still passes).
- Optional immutable `review_anchor_commit` in the trusted reference: when
  present, containment is verified against the immutable commit and the
  refname must agree with it — a branch name is not a credential.
- Ratification source commits reachable from the candidate reject:
  implementation-controlled history can never be independent review authority.
- Trusted reference field types strictly validated (source 40-hex, paths safe).

### 4. Strict evidence schema (spec §5)
- Lane `exit_code`: `type(x) is int and x == 0` — bool/float/string reject
- Lane `command`: non-empty non-whitespace string — arrays/objects/numbers reject
- Lifecycle counts: exact integers (bool is not int), exact boolean true,
  valid count relationships
- `test_environment`: named `python_version`/`os`/`platform` non-empty strings —
  arbitrary mappings reject
- `restricted_operating_profile`: exact `mode: restricted`, exact boolean false
  `external_effects`, no empty values, no enabled-capability declarations
  (activation restrictions REM-01/RES-01/ADP-01/DCA-01 enforced)
- `platform_verification_scope`: typed windows + linux declarations required

## Independent reproduction results (unmodified independent_controls.py)

Baseline against rejected 8e6e1db [MEASURED]: all seven defect classes
reproduced — decision removal/contradiction accepted, wrong contract accepted
with arbitrary ref and inside trusted history, malformed typed outcomes
accepted, non-integer exit/non-string command accepted, CLI exit 0 for
contradictory decision. (`wrong_contract_correct_pinned_ref` and the source-
integrity controls already behaved correctly, matching the reviewer's log.
Environmental note: this machine's autocrlf=true degrades the CRLF fixture
conversion; controls were reproduced with core.autocrlf=false matching the
reviewer's LF environment.)

After correction [MEASURED]: every control correct —
remove/change decision REJECT, all three wrong-contract cases REJECT,
malformed typed outcomes REJECT, non-integer/non-string lane REJECT,
CLI exit 1, CRLF equivalence accepted, source-integrity controls REJECT.
Raw outputs: controls_baseline/controls_fixed evidence files.

## Verification at the exact candidate [MEASURED]

| check | result |
| --- | --- |
| Frozen acceptance suite (42 cases) | **42/42 matched, exit 0** (`acceptance_suite_integration_0ce1570.json`) |
| Targeted pytest battery (8+24+5) | 37/37 passed in 493 s |
| Systematic schema-validation battery | **296/296 matched** — 31 requirements, full type matrix per scalar field plus identity attacks; production CLI: valid package exit 0, nine attack classes exit 1, review-ref substitution refused exit 2 |
| Mode-separation battery | 17/17 matched |
| Production CLI rehearsal | 6/6 matched |
| Inventory rebuild | byte-identical, 698 nodes, node-list hash unchanged |
| Manifest verification | MANIFEST VERIFIED — 24 documents, canonical hashing |
| Startup verification | STARTUP VERIFIED |

Evidence files: `audit/inventory_preflight/schema_closure/`
per-case machine-readable reports — requirement-to-test matrix with individual
outcomes, not aggregates.

## Systematic schema battery coverage (TASK 6)

Every required scalar field exercised across missing/null/boolean/integer/
float/string/numeric-string/empty/whitespace/array/object — one defect per
case on an otherwise valid package. Identity fields additionally: wrong
identity, malformed, nonexistent git object, unauthorized-but-existing commit.
Trusted-reference authority: malformed/nonexistent/typed source, record-path
traversal, unresolvable/empty/out-of-history refs, anchor malformed/
unresolvable/disagreeing, absent trusted input — plus the positive control
that an immutable anchor agreeing with the ref still accepts. All enforcement
additionally demonstrated through the actual production CLI.


## Preservation (TASK 7)

All 698 mandatory node IDs, 672 baseline IDs, 56 test-file pins, 29 artifacts
unchanged — no test files touched, no inventory inputs modified. Inventory
rebuild byte-identical. The correction touches only release tooling: `verify_release_attestation.py`,
`generate_release_attestation.py`, `final_freeze_and_attest.py` and the new
supporting `schema_validation_battery.py`. No mandatory test files changed, no
inventory inputs changed, no test node IDs added or removed. The canonical
inventory identity and node-list identity are byte-identical to the rejected
candidate's — correct, not stale: inventory content is a pure function of
mandatory test selection, artifacts, fixtures and dependency identity, none
of which the correction modifies. Rebuild byte-identical verified in a
disposable clone. The 672 baseline IDs and 56 test-file pins are unchanged.

Exact implementation diff `9a02fbf..0ce1570` (3 commits):

- `6f2b29c` verifier+generator+freeze-entry corrections (the substantive diff)
- `e81e657` schema validation battery (new supporting script)
- `0ce1570` schema battery parallel case execution

Complete diffstat: 4 files, +597/−34 — all under `scripts/`.

## Isolated clean-checkout verification (fresh GitHub clone detached at the exact candidate) [MEASURED]

| check | result |
| --- | --- |
| Independent controls (unmodified independent_controls.py) | **ALL CORRECT** — every defect rejects, CLI exit 1, CRLF equivalence accepted, source integrity rejects (`independent_controls_isolated_0ce1570.json`) |
| Frozen acceptance suite | **42/42 matched, exit 0** (`acceptance_suite_isolated_0ce1570.json`) |
| Targeted pytest battery | 37/37 passed (`pytest_battery_isolated.txt`) |
| Systematic schema battery | **296/296 matched** (`schema_validation_battery_isolated.json`) |
| Mode-separation battery | 17/17 matched |
| Production CLI rehearsal | 6/6 matched |
| Startup verification | STARTUP VERIFIED (`startup_verification_isolated.txt`) |
| Inventory rebuild | byte-identical, 698 nodes (`inventory_rebuild_isolated.txt`) |
| Source tree after all probes | pristine — zero modified entries |
| Fresh GitHub retrieval | commit `0ce1570…`, tree `17ca65ea…` confirmed by independent fetch |

## What remains open

- Independent INVENTORY_RATIFIED for this candidate
- Post-ratification per DEVIN_WINDOWS_CONTINUATION.md: Windows qualification,
  independently measured Linux evidence, detached cross-platform attestation
