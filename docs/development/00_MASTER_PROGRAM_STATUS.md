# AEAN seven-program reconciliation

Audit date 2026-11-29, Africa/Nairobi. Review base `codex/s1-outreach-workflow` at `91a115320864af0857b5e7578bfd7ec5ece8121a`. This is the active upstream feature line for this review. The earlier local development worktree contained unpublished changes and was excluded from baseline and publication. Remote `master` was `d59412b7f539b69845e685332a513acc19bbb973`. Merge base `2a270f7066497fa639061367c53eb9c48b4c5ba1`. A fresh `git rev-list --left-right --count origin/master...origin/codex/s1-outreach-workflow` returned **20 master-only and 233 Codex-only commits**.

**UCR failed its engineering gate.** Decision-spine-v1 integrates advisory inputs. Its execution trace is a read-only correlation report over separately executed steps. The review candidate fixes a reproduced Executive abstention crash. No subsequent program earned progression. Rules and persistence remain the operational defaults.

## Reconciliation order

| Concern | Source of truth for review | Required reconciliation and acceptance |
|---|---|---|
| Constitution | Master `1d29f38` and anti-drift follow-ups | Bring current constitutional obligations into review first. Compare policy semantics against the feature branch. Require strict checks on both test families before integration. |
| Governance CI | Master `16bf57b` and `903a9b1` | Port the job and path filters deliberately. Test the combined requirements and check that missing evidence makes the job fail. The pinned Codex branch has no tracked `.github/workflows`. |
| Store bridge | Master `d59412b`, `ops/store_bridge.py:258` | Reconcile report fields with the feature branch's JSONL projection and SQLite ownership. Preserve read-only guarantees. Review atomicity separately. |
| Ecosystem | Master `caa856e` through `e3bf66d` | Keep the frozen simulation, budget, seeds, held-out split and rejection verdict intact. Carry evidence forward without claiming the EEI qualification gate. |
| Decision spine | Codex `0588d2a`, `ops/decision_spine.py` | Retain the advisory interface. Verify the call graph, durable handoff, exact challenge and outcome attribution before considering consolidation. |
| Self-development | Codex `ops/self_improve.py`, `scripts/sleep_cycle.py` | Check release-contract, rollback and authority tests independently. Trace scheduler and manual stages before consolidating. |
| Neural changes | Codex `099ee5f`, `aean/loop_transformer.py` | Preserve freeze and resource limits. Resolve cache-parity regression and benchmark checkpoint designs separately before any deployment review. |
| Qwen retirement | Codex `67a25f8` | Preserve retired configuration and frozen measurements; check any future merge for reintroduced defaults or runners. |
| Existing and changed tests | Both pinned trees | Compare collection and failures by test ID. Separate missing fixtures from assertions. Rerun after each integration batch and verify both contracts. |
| Frozen contracts | Each branch's original artifacts | Preserve fingerprints and fixtures. Version genuinely new protocols. Acquire controlled missing inputs or record unavailability. |

No integration merge occurred. Review the sequence above in isolated candidate commits and stop on contract drift.

## Current structure

```mermaid
flowchart LR
  J["Venture JSONL"] --> D["Decision spine build_context / run"]
  D --> F["Founder Tick"]
  D --> B["Statistical beliefs and outcome reminders"]
  D -.-> M["Gated experimental scorer"]
  D --> C["Advisory cards"]
  E["Executive Core"] --> A["AgentLoop candidate ranking"]
  E --> V["DecisionEnvelope"]
  C -. "operator-mediated handoff" .-> K["Independent SQLite kernel"]
  V -. "separate request" .-> K
  K --> R["Approval, reservation and receipt"]
  R -. "explicit trace link" .-> J
  J --> S["Separate sleep CLI"]
  S -.-> I["Self-development recommendation"]
```

Solid arrows denote source-traced calls and reads, which have focused runtime evidence for a subset of cases. Dashed arrows denote optional, manual or separate handoffs. See [UCR qualification](UCR_QUALIFICATION.md) for runtime scope.

## Gate index

| Program | Decision | Evidence boundary |
|---|---|---|
| [UCR](UCR_QUALIFICATION.md) | FAILED | Trace fragments and abstention fix verified. Mandatory lifecycle and recovery coverage incomplete. |
| [AST](AST_QUALIFICATION.md) | NOT_RUN | Debt triage and regression results exist. Formal gate remains ineligible. |
| [ECA](ECA_QUALIFICATION.md) | BLOCKED_EXTERNAL | Independent review and consenting-customer outcome absent from reviewed receipts. Engineering dependencies also unmet. |
| [NBI](NBI_QUALIFICATION.md) | NOT_RUN | Historical research and tiny CPU smoke recorded. |
| [WMI](WMI_QUALIFICATION.md) | NOT_RUN | Statistical baselines and neural negative evidence retained. |
| [CSI](CSI_QUALIFICATION.md) | NOT_RUN | Release rehearsal pieces exist. No three-cycle qualification. |
| [EEI](EEI_QUALIFICATION.md) | NOT_RUN | Master supply-network simulation retains conventional optimizer. |

[Requirement matrix](00_REQUIREMENT_MATRIX.json) · [Experiment registry](07_EXPERIMENT_REGISTRY.md) · [Transition record](08_PROGRAM_TRANSITION_RECORD.md).

## Remediation increment

The dedicated remediation branch now contains the selected master governance and ecosystem batch and a tested Executive/AgentLoop repair batch. The current [typed requirements register](00_REQUIREMENT_MATRIX_V2.json) separates requirements, acceptance, research, governance, context and external inputs. The older line index remains available for provenance. See the [reconciliation record](09_BRANCH_RECONCILIATION.md), [defect register](10_CONFIRMED_REMEDIATION.md), and [machine-readable decisions](QUALIFICATION_CERTIFICATES.json).

## Master Intelligence directive

The work starts at the clean, pinned remediation baseline recorded in [the repository baseline](01_REPOSITORY_BASELINE.md). The [R001–R100 traceability index](100_REQUIREMENT_TRACEABILITY.json) records criterion, program, owner, related implementation, available evidence and remaining qualification for each requirement. It keeps the earlier engineering matrix as historical evidence. UCR remains in remediation. No downstream program advanced.
