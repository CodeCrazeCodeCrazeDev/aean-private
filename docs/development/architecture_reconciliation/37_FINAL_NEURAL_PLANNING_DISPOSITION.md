# DCA-01 final neural-planning disposition [2026-12-04]

**Verdict: SUSPEND neural planning. Rules/statistical methods remain the
operating baseline. Continual neural learning remains suspended.**
Evidence: data/dca01_margin_calibration.json (46 stratified states,
paired counterfactuals), data/dca01_margin_analysis.json. Diagnostic
only — no confirmation was run; no promotion claimed anywhere.

## What was measured (Tasks 3–6)

Design: 46 fresh stratified decision states (inD + shifted regimes,
steps 4/9/14 of rules-rollout worlds, seeds 30000+, never exposed to
the pilot). At each state: corrected PUCT best-eligible action at
n_sims 16/32 with full predictor receipts (margin, visit margin, value,
uncertainty, coverage); paired counterfactual outcomes of neural-best
vs rules vs ridge first-actions, rules continuation, horizon 15,
RNG-matched snapshots. Calibration/holdout split by seed parity
(22/24). Neural actions differ from rules in 45/46 states — the
measurement is behaviorally real, not agreement-inflated.

### Finding 1 — no confidence indicator predicts realized advantage
Spearman correlations with realized neural-minus-rules delta (ns32):
margin cal −0.03 / holdout +0.08; visit margin sign-inconsistent
(+0.07/+0.36 vs rules, −0.27/+0.23 vs ridge — unstable across splits);
value +0.15/+0.18; uncertainty +0.26/+0.16. No indicator replicates
sign and magnitude across the split. Coverage is constant 1.0 at these
budgets (no variance — uninformative).

### Finding 2 — calibration fails on held-out states
Margin gate (>0.02, no visit filter): calibration mean delta +0.02
(CI [−0.04, +0.09]) → holdout −0.09 with harmful rate 0.33. The
sign flips across halves. Calibrated-threshold search on calibration
data selected t=0.0 — i.e. NO positive margin threshold is justified
even in-sample; accepting everything was the best in-sample policy.

### Finding 3 — unconditional neural advantage is noise-centered
ns32 best-eligible vs rules: mean +0.25, CI [−0.15, +0.65]; vs ridge
+0.34, CI [−0.08, +0.75]. Harmful acceptance rate 0.11–0.17 across
splits; beneficial rate 0.13. ns16: mean −0.21 vs rules, CI includes
zero. Survival discordance rare (2/46 pairs) — survival cannot
discriminate at this horizon, confirming the Task-7 ceiling concern.

### Finding 4 — the contract gate accepts almost nothing
Contract-qualified rate at ns32: 4.5% calibration, 0% holdout. The
deployed contract-compliant system is rules with ~1s/decision overhead.

### Finding 5 — cost is real, benefit unmeasurable
Mean latency: ns16 0.47s, ns32 0.95s per decision vs ~0 for rules.
At 24 decisions/episode that is 11–23 CPU-s/episode of pure overhead
with noise-centered mean benefit and a non-trivial harmful tail.

## Termination-gate evaluation (Task 9)

| trigger | status |
|---|---|
| confidence indicators do not predict useful advantage | MET — Finding 1 |
| calibration fails on held-out states | MET — Finding 2 |
| neural decisions fail protected safety requirements | MET for any unconditional-acceptance variant (harmful rate 0.11–0.17); the contract gate avoids harm by accepting nothing |
| incremental benefit does not justify computation | MET — noise-centered mean vs ~1s/decision cost |
| confirmation unjustifiable within resource budget | MET — see below |

Power caveat honored: the precise mean neural-vs-rules effect is
INCONCLUSIVE (CI spans zero); what is decisive is the operational
question — there is no measured mechanism by which neural planning can
be selectively or unconditionally deployed for net benefit. The burden
of proof was on the neural substrate; it is unmet.

## Task 7 — confirmation feasibility review

The diagnostic makes powered confirmation unjustifiable: the only
pathway to a positive confirmation would be unconditional acceptance
(mean +0.25 noise-centered, harmful tail) or a gate that accepts
~0–4% of decisions (system == rules). Survival superiority as primary
objective is ceiling-limited (rules survival 0.79–1.0; discordance
2/46 in 15-step continuations); the correct primary would be economic
utility superiority with protected survival non-inferiority — an
amendment is drafted in principle but NOT submitted, because no
candidate arm survives the diagnostic for it to apply to. Report:
CONFIRMATION BLOCKED_RESOURCES-AND-DIAGNOSTIC — no powered experiment
is justifiable for a substrate with no selective deployment mechanism.

## Disposition

1. **Neural planning SUSPENDED** as a research direction. The corrected
   planner infrastructure (eligibility contract, versioned configs,
   typed decision receipts, stochastic semantics) is retained in-tree
   as verified-correct machinery — it is not the bottleneck; the
   decision content is.
2. **Rules + Ridge-MPC remain the operating baseline** — cheaper,
   deterministic, and undefeated in every paired measurement in program
   history.
3. **Continual neural learning remains suspended** — the prerequisite
   (a decision substrate converting world-model improvements into
   economic outcomes) does not exist.
4. **Negative result preserved in full**: raw per-state data,
   predictor receipts, paired outcomes, analysis script
   (scripts/dca01_margin_calibration.py, dca01_margin_analysis.py).
5. Resurrection conditions (explicit, no new program authorized): if
   future independent evidence shows neural value predictions correlate
   with realized economic outcomes on held-out states at |rho| > 0.3
   with replication, the suspension may be re-examined. Loss
   improvements, action diversity, and world-model sensitivity do not
   count.
6. Engineering resources redirect to the primary delivery objective:
   D5 runtime integration, lifecycle qualification, Gate A preparation.
