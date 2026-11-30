# CSI — Controlled Self-Improvement and Continual Learning

Source commit measured: `6928f64` (devin/mdp-implementation-ucr).
Verdict: **PARTIALLY_QUALIFIED** — the improvement lifecycle machinery
executes end-to-end and one measured improvement cycle completed; the
gate requires **at least three independently evaluated successful
cycles**, which is not yet demonstrated.

## Lifecycle machinery `[REPO]`/`[MEASURED]`

| Stage | Implementation | Status |
|---|---|---|
| Weakness detection | `ops/self_improve.py` SelfImproveLoop + self-development scans + capability records | `[REPO]` present |
| Reproduction | lifecycle harness re-runs any frozen scenario by id | `[MEASURED]` (IBR-1 reproduced every diagnosis) |
| Competing root-cause hypotheses | IBR-1 protocol: B1/B2/B3 competing hypotheses ranked before remediation | `[MEASURED]` |
| Frozen evaluation | `audit/ucr_*_scenarios_v1.json` manifests; eval/`*/frozen/` protected | `[REPO]` |
| Fresh-case evaluation | treatment vs control arms inside frozen scenarios | `[MEASURED]` |
| Independent review | review-response artifact 13 + protected-kernel authorization | `[REPO]` |
| Authorized release | operator-controlled promotion; no self-promotion path | `[REPO]` |
| Rollback | pinned-version restoration verified in AST backup/restore | `[MEASURED]` |
| Outcome monitoring | `confirm_result` → validated stream → decision channel | `[MEASURED]` OD 4/4 |

## Completed improvement cycles

| # | Cycle | Evidence | Counts toward gate |
|---|---|---|---|
| 1 | B1+B3: integration zero-multiplier diagnosed → evidence-adjustment channel → frozen-confirmed 13/13, UCR 20/20 no regression | `11_B1B3_REMEDIATION_RESULTS.md`, `data/eac_*.json` | yes — `[MEASURED]` |
| — | OD channel: outcome→decision mechanism + 4 frozen scenarios | `audit/ucr_outcome_decision_results_v1.json` | machinery, not a capability-improvement cycle |

Harmful-candidate rejection: demonstrated — the EAC unconfirmed/simulated
control arms correctly produce zero adjustment (OD02/OD04), i.e. the
loop rejects insufficient evidence. No-change decisions: deferred
promotions are recorded throughout the audit trail.

## Missing for the gate `[NOT_RUN]`

- Two further **independently evaluated** successful cycles with fresh
  held-out confirmation.
- Fresh preregistered non-inferiority margins on previously qualified
  capabilities per cycle.
- Learning-cost ledger consolidation.
- Genuine L4/L5 evidence (skill/code/architecture improvement through
  the loop) — L1–L3 demonstrated only.
- The real-world cycle: a cycle that improves a decision on
  `OBSERVED` (not `SIMULATED`) evidence — blocked on ECA.

## Progression verdict

`REMEDIATE` — run two further improvement cycles through the same
frozen machinery to reach the gate minimum. Candidate next cycles:
citizen-regime value-estimation defect (largest measured gap, 0.876);
demand-shift detection arm (T2 flat vs baseline — a real, diagnosed
weakness with a measurable improvement criterion).
