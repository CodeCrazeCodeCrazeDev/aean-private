# 13 — Response to the 2026-11-30 comprehensive technical review

The external review (100 questions / 20 domains, reviewed at codex
`acb2201`) ends with one concrete demand:

> "a complete UCR lifecycle that learns from an attributed outcome and
> subsequently demonstrates whether that learning improves another
> decision."

This artifact records what was implemented for that demand and maps the
review's twelve ranked improvements to current repository status. All
numbers are `[MEASURED synthetic-local]` unless labeled otherwise.

## The delivered mechanism: operator-confirmed outcome → decision

The gap analysis: lifecycle `observe_outcomes` already records the
executed result **attributed** to its proposal/prediction, but stamps it
`basis=simulated` — correctly excluded from the B1+B3 decision channel
(synthetic outcomes must never steer real decisions). EAC scenarios had
only ever tested *pre-seeded* validated history, so "learns from an
attributed outcome" was not demonstrated end-to-end.

The missing mechanism was small and specific: `operator_input` is a
validated basis, but nothing wrote it for outcome records.

- `VentureWorkspace.confirm_result(result_id, confirmed_by)`
  (`aean/memory.py`) — appends an append-only `outcomes` event with
  `basis="operator_input"`, `confirms_result` link, and the realized
  metric value. The original result is never mutated or re-based. The
  semantics match the real product path: the operator attests a realized
  outcome, and only then does it become validated history. Guards:
  result must exist, value finite, one confirmation per result, operator
  identity required, `observed_at ≤ known_at ≤ today`.
- New case type `outcome_to_decision` in
  `scripts/ucr_lifecycle_qualification.py` — runs N **complete**
  lifecycles in one shared workspace (each with distinct evidence, so
  the observe/predict dedupe treats them as distinct decision contexts —
  identical specs correctly collapse to one result), operator-confirms
  each attributed result, then runs a decision cycle. A control arm runs
  identical cycles *without* confirmations.
- Frozen manifest `audit/ucr_outcome_decision_scenarios_v1.json` (4
  scenarios) and qualified results
  `audit/ucr_outcome_decision_results_v1.json`: **4/4 pass**.

Measured results `[MEASURED]`:

| scenario | learn cycles | confirmations | treatment choice | control choice | verdict |
|----------|--------------|---------------|------------------|----------------|---------|
| OD01 | 3 declining (0.42→0.32→0.24) | 3 | **honest** | overclaimer | learning flipped the decision |
| OD02 | 3 declining | 0 | overclaimer | overclaimer | simulated results never leak |
| OD03 | 3 rising, in-tolerance | 3 | overclaimer | overclaimer | no fabricated demotion |
| OD04 | 2 declining | 2 | overclaimer | overclaimer | below MIN_VALIDATED_OBS |

OD01 is the deliverable verbatim: complete lifecycles produced
attributed outcomes (each `outcomes` event carries a `confirms_result`
link verified to resolve to a `result` produced earlier in the same
workspace), and the next decision cycle demonstrably changed — from the
overclaiming candidate to the honest alternative — **only** in the arm
where the operator confirmed the outcomes. OD02 proves the improvement
is attributable to the confirmation path, not the candidate set or the
result records themselves. OD03/OD04 verify the channel doesn't
fabricate: supporting history and insufficient history both leave the
decision at baseline.

One incident worth recording honestly: OD03's first design used rising
values 0.55/0.62/0.70 — which produced >0.10 prediction error and the
lifecycle's own `reopen_on_outcome` control correctly terminated the
cycle rather than completing it. The outcome-control path works; the
scenario was redesigned with in-tolerance values (0.40/0.45/0.47).

Validation `[MEASURED]`: OD suite 4/4 qualified; `tests/test_outcome_to_decision.py` 6/6;
frozen UCR suite 20/20 unchanged; frozen EAC suite 13/13 unchanged.

## The review's twelve ranked improvements vs repository status

| # | improvement | status | evidence |
|---|-------------|--------|----------|
| 1 | Unified Cognitive Runtime | **DONE** synthetic-local | UCR 20/20 qualified, 12-stage receipts, deterministic replay |
| 2 | Experience-to-decision learning | **DONE** this work | B1+B3 channel (50d2b6e, EAC 13/13) + OD suite 4/4 — attributed outcome → confirmed → flip demonstrated |
| 3 | Canonical economic state | partial | `ops/canonical_ownership.py` exists; unified business-state owner still missing `[REPO]` |
| 4 | Protected execution hardening | mostly done | `ops/tool_registry.py` enforces trusted callable binding + idempotency keys on irreversible tools + `max_cost`; AST failure-injection + backup/restore qualified `[MEASURED]`; cross-store atomicity remains false by design `[REPO]` |
| 5 | Real entrepreneurial experience | **BLOCKED external** | ECA stays blocked pending operator-dependent real evidence — unchanged, correct |
| 6 | Component-oracle experiments | **DONE** | IBR oracle substitution (artifact 04) + `puct_det` arms measured (artifact 12) — transition fidelity is not the bottleneck |
| 7 | Decision calibration | **DONE** | `belief/forecast_scoring.py` + calibration artifact (12): Brier/NLL/bias/coverage per provider |
| 8 | Persistent self-model | partial | capability registry + `self_development.scan` exist; no unified measured self-representation `[REPO]` |
| 9 | Autonomous skill acquisition | partial | skill registries exist; no held-out-validated reusable-procedure extraction `[NOT RUN]` |
| 10 | Action-conditioned world models | measured, NOT promotable | neural WM worst on miss rate in every regime; det transitions replicate PUCT exactly; NO-ADVANCE verdict stands |
| 11 | Controlled self-improvement | **NOT RUN** | CSI needs 3 independently evaluated improvement cycles — `SelfImproveLoop` infrastructure exists, cycles not demonstrated |
| 12 | Neural architecture research | deferred | ranker probes exist; learning curves don't justify scale `[MEASURED]` |

The review's "Open" security items verified against this branch
(`[REPO]`): trusted callable registration — closed (`tool_registry`
callable binding check); mandatory protected-action idempotency —
closed (irreversible tools require idempotency key); provider-enforced
spending bounds — closed (`max_cost` + est_cost in execute);
cross-store recovery equivalence — remains open by design (stores are
not atomically transacted, disclosed in the UCR certificate scope
limits).

## What remains genuinely open (operator decision, not more code)

- **ECA / real-world evidence**: unchanged and correctly blocked — needs
  the operator-dependent pilot path, not more simulation.
- **CSI three-cycle demonstration**: the review's own gate; requires
  running `SelfImproveLoop` end-to-end 3× on real weakness findings —
  schedulable next, each cycle needs an independent evaluation.
- **Canonical state owner + atomic cross-store writes**: architectural
  decision affecting the kernel/JSONL boundary — operator call.
- Everything synthetic-local here remains control-plane evidence; no
  real-world competence is claimed or implied.
