# Contract validation and pilot-confound correction [2026-12-04]

[MEASURED] data/dca01_contract_validation.json, data/dca01_budget_scan.json,
data/dca01_margin_scan.json — probe-level, 9 stratified probes
(3 ordinary / 3 shifted / 3 crisis), decide_eligible typed contract,
rules_policy fallback. Corrects a misinterpretation in
31_DCA01_ECONOMIC_VERDICT.md.

## Finding 1 — the pilot arm F did not honor deferral (CONFOUND, corrected here)

scripts/dca01_economic_comparison.py puct_policy() unpacks
pr.action_idx unconditionally — escalation/deferral status is dropped
exactly as in the historical defect. The reported "corrected PUCT-8
survival 1.0/1.0" therefore measured *best-effort execution regardless
of confidence*, NOT the contract-compliant decision path. It remains
valid evidence that best-effort corrected selection is not actively
harmful in 4+4 paired episodes — nothing more. It is NOT evidence
about the contract-compliant neural planner, and it must not be cited
as a qualification result.

## Finding 2 — contract-compliant PUCT-8 is a dominated alternative

[MEASURED] At n_sims=8, depth=2, all 9 probes: status=fallback 9/9,
reason "visit margin 0 < 2". With 8 simulations spread over 11
candidates the winner never accumulates a visit lead of >=2 over the
runner-up — qualification is STRUCTURALLY near-impossible at the
historical budget. The contract-compliant low-budget planner pays
~0.17s/decision and executes rules 100% of the time: strictly
dominated by plain rules. ELIMINATED as a candidate configuration
(Task-9 smallest-diagnostic logic — no economic evaluation needed).

## Finding 3 — qualification is rare even at n_sims=32, and the cause shifts

[MEASURED] n_sims=32: qualified 1/9, fallback 8/9, mean latency 1.92s.
Dominant trigger is now score margin: best-vs-second gaps of
0.007–0.015 vs escalate_margin=0.02. The ranker's top-candidate value
landscape is nearly FLAT in most probed states (top-3 values cluster
within ~0.01–0.03 of each other, full spread 0.01–0.14).

Two interpretations, both hostile to promotion:
  (a) values are genuinely near-tied -> deferral is CORRECT and the
      neural planner has no decision advantage to monetize in those
      states; or
  (b) the ranker cannot discriminate -> neural signal too weak.

Either way: under honest contract semantics the deployed neural
planner defers ~90-100% of decisions at every budget tested. The
single qualified probe (crisis, margin 0.138) shows qualification is
possible where the value landscape is steep.

Additional observation: one shifted probe showed "visit margin -1"
(the score-ranked runner-up had MORE visits than the winner) — the
visit-margin criterion can fire spuriously even at high budget.

## Finding 4 — escalation-reason misattribution defect (FIXED)

planner.py reported "visit margin N" even when the true trigger was
score margin <= escalate_margin (the audit trail requires accurate
escalation reasons — protocol section 9). Fixed: distinct reason
strings per trigger, including numeric margins and both scores.
Regression 13/13 after fix.

## Consequences for the frozen protocol (addendum v1.1)

1. Economic confirmation must compare CONTRACT-COMPLIANT arms
   (deferral honored) — plus, at most, a clearly-labelled best-effort
   research arm. The pilot's arm-F construction is inadmissible as a
   qualification arm.
2. The n_sims=8 configuration is eliminated pre-confirmation; the
   minimum admissible budget must be derived from the visit-margin
   qualification criterion, not copied from history.
3. escalate_margin (0.02) was never justified against the measured
   value scale of realized economic outcomes. Before confirmation,
   the protocol needs a margin-calibration analysis: what score
   difference corresponds to a meaningful realized-outcome difference
   (or an explicit admission that margins are uncalibrated, with
   defer-rate consequences priced into the utility calculation).
4. A pure-fallback-with-latency configuration is never acceptable:
   the confirmation must measure valid-decision coverage and treat
   fallback frequency as a cost against the neural arm, per the
   frozen metrics.
