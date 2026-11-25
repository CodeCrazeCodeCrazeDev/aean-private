# AEAN Development Protocol

Contract: `aean-constitution-v1`. Mandatory for every substantial AEAN task.
Read with `docs/AEAN_CONSTITUTION.md`, `.devin/rules/ai-entrepreneur-direction.md`
and `.devin/rules/megaplan-guardrails.md` (all still in force).

## 1. Task lifecycle (Steps A-J)

| Step | Requirement |
|---|---|
| A. Restore context | Read the constitution, this protocol, relevant ADRs, the capability registry and subsystem docs. |
| B. Understand the task | Name the exact capability, defect, experimental question or requirement. |
| C. Mission alignment | State how it helps AEAN understand/design/evaluate/coordinate/improve an economic system; say so if indirect. |
| D. Inspect implementation | Reuse existing components; cite files actually opened. |
| E. Compare alternatives | Include the simpler deterministic/statistical/existing option; cost, security, performance, maintainability, expected economic utility. |
| F. Implement minimally | Smallest justified change; no rewrites to match a vision. |
| G. Verify | Run the affected tests, `python scripts/aean_constitution.py verify` and `check-diff --base origin/master`; compare against baseline behaviour. |
| H. Preserve evidence | Record actual results with evidence labels; keep negative results. |
| I. Update records | Capability registry (doc + `audit/aean_constitution_v1.json`), ADRs, `docs/24_CONTRACT_INDEX.md`, `docs/PLAN_STATUS.md`. |
| J. Next experiment | Recommend only what resolves a named limitation. |

## 2. Architecture-review questions (answer before any substantial feature)

1. Economic purpose — which economic capability improves?
2. Ecosystem relevance — does it improve understanding, design, coordination, evaluation or improvement of an ecosystem?
3. Evidence — which observed failure, validated requirement or measured limitation justifies it?
4. Architectural fit — can it use existing interfaces without new coupling?
5. Simpler alternative — could a deterministic method, statistical model, existing component or smaller design do it?
6. Validation — which experiment establishes meaningful improvement?
7. Economic consequences — effects on financial outcomes, resource use and each participant?
8. Governance — permissions, security boundaries, human approvals required?
9. Failure modes — what fails, how is it detected, how does it recover?
10. Maintainability — easier or harder to evolve?

Do not approve a component because it looks advanced or resembles a human
cognitive capability.

## 3. Maturity evidence rules (enforced by `scripts/aean_constitution.py verify`)

| State | Minimum evidence (paths must exist in the repository) |
|---|---|
| PROPOSED / RESEARCHING | a doc reference and a stated missing proof |
| EXPERIMENTAL / IMPLEMENTED | at least one code path and one test path |
| VALIDATED | code + test + a measured `results*`/`receipt*` JSON under `evaluation/` or `audit/` (a protocol or manifest alone does not qualify) + declared scope + ADR id (gitignored `data/` artifacts do not qualify: a fresh clone cannot replay them, G01) |
| PRODUCTION-ELIGIBLE | all of VALIDATED + an operator authorization receipt; currently refused (`production_eligible_authorized: false`) |
| DEPRECATED / REJECTED | a doc or artifact reference and an ADR id |

`real_world_evidence` must be `none` unless it points to an existing venture
record under `data/ventures/` (synthetic `evaluation/`/`audit/` receipts never qualify). Today it is `none` everywhere.

## 4. Review gates

- **verify** (runs inside `python -m pytest tests` via `tests/test_aean_constitution.py`):
  required docs and headings, agent instructions, 12 domains, maturity rules,
  ADR completeness, gap-register ordering, preregistered experiment integrity,
  protected-path pins, authority flags.
- **check-diff --base <ref>** (run before every PR; not yet automated — no CI exists, G06):
  1. source change (`aean/ belief/ env/ eval/ ops/ training/ awi/ cockpit/ scripts/`, `.py`) without a `tests/` change fails;
  2. protected-path or constitution change without an ADR-file change fails;
  3. maturity promotion without an ADR-file change and an `adr` on the capability fails.
- Re-pinning a protected path is an operator-reviewed act: add an ADR, then
  update the sha256 printed by `python scripts/aean_constitution.py hashes`.

## 5. Completion report format

1. Mission alignment 2. Existing evidence 3. Architectural decision 4. Implementation
5. Verification (actual tests and results) 6. Economic or technical value (measured, or the missing evidence)
7. Risks and limitations 8. Capability maturity 9. Next action. No aspirational
language in place of measured results.

## 6. Never

Confuse complexity with intelligence; call AEAN autonomous because it calls tools,
entrepreneurial because it writes plans, or an ecosystem architect because it
coordinates agents; treat synthetic profit as real; train bigger models without a
measured capacity bottleneck; add agents without measuring their contribution;
duplicate subsystems; fabricate results; claim documented-only capabilities;
let models approve their own high-impact actions; permit unrestricted financial
transactions or live market execution; modify safeguards through an uncontrolled
self-improvement loop; ignore individual participant losses; replace working
systems without regression evidence; add unjustified dependencies.
