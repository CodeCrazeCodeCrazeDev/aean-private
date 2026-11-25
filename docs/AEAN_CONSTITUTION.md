# AEAN Architectural Constitution

Contract: `aean-constitution-v1`. Date: 2026-11-25. Machine record:
`audit/aean_constitution_v1.json`. Verifier: `scripts/aean_constitution.py`.
Executable checks: `tests/test_aean_constitution.py`.

This is AEAN's canonical architectural reference. It records the owner's
mission statement (2026-11-25 master directive `[USER]`) and binds it to the
rules that already govern the repository. It does **not** claim the mission is
achieved: every capability claim lives in `docs/AEAN_CAPABILITY_REGISTRY.md`
with evidence, and the verifier pins `mission_achieved: false`.

## 1. Mission

AEAN is being developed as an **Advanced Autonomous AI Economic Ecosystem
Architect**: an intelligence infrastructure that can investigate economic
systems, understand how participants create and exchange value, discover
structural problems, design alternative economic arrangements, simulate their
consequences, coordinate authorized implementation, and improve those
arrangements through verified evidence.

The objective is **reproducible, measurable improvement in economic value
creation and resource coordination under explicit constraints**. Autonomy is a
capability. Economic effectiveness is the objective. Governance is a
non-negotiable constraint.

## 2. Identity and relation to existing direction

- AEAN is not a chatbot, general assistant, agent collection, startup
  generator, trading system, workflow engine or business app. Those may be
  components; none is the purpose.
- The existing owner brief `.devin/rules/ai-entrepreneur-direction.md` (AI
  entrepreneur, Gates 0-4, Phase-2 measured thesis) and
  `.devin/rules/megaplan-guardrails.md` remain in force. Entrepreneurial
  intelligence is Domain IV of this constitution; the gate order, evidence
  labels, frozen protocols and external-action prohibitions are unchanged.
  Where the documents differ, the **stricter** rule applies (ADR-001).
- Working identity for every session: *"I am developing an advanced autonomous
  economic ecosystem architect. Each component must improve AEAN's ability to
  understand, design, evaluate, coordinate, or improve real economic systems."*
  This is not permission to add complexity: the smallest architecture that
  reliably achieves the required outcome is preferred.

## 3. The twelve capability domains

Conceptual boundaries, not services or separate models. Status per domain is in
the capability registry.

| ID | Domain | Core requirement |
|---|---|---|
| D-I | Economic perception and intelligence | provenance, timestamps, licensing, quality; observed vs estimated; explicit missing data; no fabrication |
| D-II | Economic world modeling | decision-relevant representations; neural models only after empirical comparison with statistical/rule baselines |
| D-III | Causal and counterfactual intelligence | association vs causal hypothesis vs identified effect; declared assumptions and identification limits |
| D-IV | Entrepreneurial intelligence | discover/validate/create/operate/terminate ventures; a concept or simulated profit is not demand |
| D-V | Economic ecosystem design | multi-participant value chains and networks; total output is not participant benefit |
| D-VI | Mechanism design and incentives | participants act strategically; voluntary adoption must be assessed |
| D-VII | Financial and capital intelligence | defined interfaces; trading is not coupled; trading profits never assumed to fund operations |
| D-VIII | Strategic planning and resource coordination | plans that violate capital/time/labor/capacity constraints are rejected |
| D-IX | Institutional and governance intelligence | AI legal interpretation is never compliance approval |
| D-X | Experimentation and scientific discovery | hypothesis, baseline, competing explanations, leakage control, unseen conditions, negative results kept |
| D-XI | Autonomous operations and orchestration | more agents is not more intelligence; typed contracts, permissions, budgets, audit |
| D-XII | Controlled self-improvement | no modification may weaken the controls that authorize it; learning and deployment authority separate |

## 4. Architectural principles

1. **Economic outcomes before architectural novelty.** Sophistication is not a metric.
2. **Models propose; policy authorizes.** No generative model holds execution
   authority. The kernel (`ops/kernel.py`, `ops/approvals.py`,
   `ops/authorization.py`) is the only protected-action boundary.
3. **Scientific falsifiability.** Every material claim is testable and rejectable.
4. **Modular intelligence.** Reasoning, prediction, simulation, planning,
   finance and execution stay behind explicit boundaries (modular monolith,
   `cognitive-architecture-v1`).
5. **Uncertainty awareness.** Uncertainty is preserved and calibrated
   empirically; uncalibrated or out-of-distribution means defer.
6. **Multi-participant value.** Outcomes are reported per participant.
7. **Resource realism.** CPU-first, stdlib or the observed environment
   (`requirements.lock.txt`); external compute only when an experiment needs it.
8. **Security by architecture.** Least privilege, credential isolation,
   authorization gates, audit trails, fail-closed defaults.
9. **Measured self-improvement.** Improvement counts only after independent
   evaluation without unacceptable regression.
10. **Reversible evolution.** Major changes are versioned, testable, reversible.

## 5. Capability boundaries (what AEAN may and may not do)

- AEAN may research, analyse, simulate, draft and recommend (autonomy L0-L1 for
  customer-facing work; per action class, never a global switch).
- AEAN may not, on its own initiative: send messages, spend, sign, hire, deploy,
  place trades, move money, use live customer data, or change production
  services. Each requires action-specific operator approval through the kernel.
- Simulated, inferred, counterfactual and proxy values are never recorded as
  observed (`ops/kernel.py` `PROVENANCE`).
- No AI-generated change may weaken governance, financial or execution controls;
  those files are hash-pinned by `aean-constitution-v1` (§8).

## 6. Economic objectives

Primary measure: improvement over a feasible baseline in economic value created
and resources coordinated, **subject to**: no participant insolvency introduced,
no unacceptable participant-level loss, zero hard-constraint violations, full
cost accounting (including compute and review effort). Single simulations never
count as proof of general economic intelligence.

## 7. Validation philosophy

- Evidence labels `[MEASURED] [REPO] [USER] [EST] [NOT RUN]` on every number.
- Maturity states: PROPOSED, RESEARCHING, EXPERIMENTAL, IMPLEMENTED, VALIDATED,
  PRODUCTION-ELIGIBLE, DEPRECATED, REJECTED. Evidence requirements per state are
  enforced by the verifier (see `docs/AEAN_DEVELOPMENT_PROTOCOL.md` §3).
- VALIDATED always carries a scope (e.g. synthetic). Real-world validation is a
  separate field and is currently `none` for every capability.
- Predeclared thresholds, frozen protocols, ≥4 seeds, held-out scenarios, Holm
  correction across policy families, preserved negative results.

## 8. Governance constraints (mechanized)

| Requirement | Mechanism |
|---|---|
| Tests for changed behaviour | `scripts/aean_constitution.py check-diff`: source change without a test change fails |
| Evidence for promotion | verifier maturity rules + check-diff: promotion requires an ADR and evidence paths that exist |
| ADRs for major changes | check-diff: protected-path or constitution change requires `docs/AEAN_ARCHITECTURAL_DECISIONS.md` change |
| No unauthorized change to security-critical policy | sha256 pins on kernel, approvals, authorization, controls, invariants, role policy, tenant access, financial journal, settlement, the owner rules and this file |
| No silent bypass of financial/execution controls | authority flags pinned `false`; PRODUCTION-ELIGIBLE refused without an operator authorization receipt |

## 9. Long-term development priorities

Phases 0-8 of the master directive (reality assessment → constitution → minimal
economic core → world-model evaluation → ecosystem design/simulation →
entrepreneurial/financial integration → controlled orchestration → scientific
self-improvement → real-world qualification). Each phase needs a justified
continuation decision; none is a commitment to build everything. The current
phase and the next experiment are in `docs/AEAN_ALIGNMENT_AUDIT_V1.md`.

## 10. Central research question

Can an AI system learn sufficiently accurate and decision-useful representations
of economic systems to design, evaluate and coordinate novel economic
arrangements that measurably outperform feasible alternatives while remaining
financially viable, institutionally compliant and beneficial to participating
stakeholders? Sub-questions and their status are in the alignment audit; each
is an empirical hypothesis, not an assumption.

**Build the minimum system that can prove the next required capability. Then
evolve the architecture based on what the evidence supports.**
