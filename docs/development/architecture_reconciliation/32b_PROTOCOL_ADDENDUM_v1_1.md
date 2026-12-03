# DCA-01 protocol addendum v1.1 [2026-12-04] — pre-review amendment

Amends 32_DCA01_FROZEN_PROTOCOL.md before Codex review. Trigger:
contract-validation findings in 34_CONTRACT_VALIDATION_AND_PILOT_CONFOUND.md.

1. ARM DEFINITIONS — confirmation arms must execute through
   decide_eligible (or exact typed equivalent). A deferred decision
   executes the fallback and is SCORED as fallback. A separate
   best-effort neural arm (execute best eligible regardless of
   deferral) may be included as research-diagnostic ONLY and cannot
   qualify for promotion.

2. BUDGET FLOOR — n_sims=8 is eliminated (structural qualification
   impossibility, measured 0/9 qualified). Candidate budgets: 16/32/64
   with measured qualification rates reported per arm. An arm with
   fallback frequency >50% in-distribution is presumptively dominated
   and must justify its latency cost or be dropped.

3. MARGIN CALIBRATION — before confirmation, measure the mapping from
   score margin to realized paired-outcome delta on frozen replay
   (diagnostic-only) OR explicitly declare margins uncalibrated and
   price the resulting defer rate into the utility comparison.
   escalate_margin is a frozen protocol parameter, not a tunable to
   be fit post-hoc on confirmation data.

4. PILOT PRECEDENT VOIDED — 31_DCA01_ECONOMIC_VERDICT.md arm-F
   numbers are reclassified: best-effort evidence only, small-n,
   inadmissible for qualification. See 34_.

5. VISIT-MARGIN CRITERION — the visits[best]-visits[second] >= 2 rule
   produced a negative margin in one probe (runner-up more visited
   than winner). Codex is asked to review whether this criterion is
   the right confidence measure or whether it should be
   score-margin-only / posterior-based; any change is a protocol
   amendment BEFORE confirmation, not after.
