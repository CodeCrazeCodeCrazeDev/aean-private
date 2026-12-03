# DCA-01 Task-1 configuration-fidelity audit [REPO/MEASURED 2026-12-04]

## Discrepancies in the SCLA-01 sensitivity diagnostic vs the historical
decision configuration (scripts/scla01_planner_sensitivity.py)

1. DETERMINISTIC vs SAMPLED imagination — MAJOR, acknowledged in-place:
   the scan used persist_step directly (deterministic), while the
   historical harness sets distributional_imagination=True (sampled).
   Consequence: the claim "behavioral variation came from sampling
   noise" was inference, not faithful measurement. Corrected reading:
   the constant-action outcome is fully explained by PD1 (selection
   defect) in the deterministic case; the sampling question remains
   genuinely open and requires a controlled comparison.
2. decision-path bypass: the scan called puct_plan directly rather than
   core.decide(); memo_edges=True matched, but decide() also manages
   episode history (hist conditioning) — the scan did not reproduce
   execution-history conditioning. hist_dim=60 means the transition IS
   history-conditioned: scan inputs lacked episode history entirely
   (fresh _ephist each call). Material fidelity gap for the transition
   model's inputs.
3. continuous vs tokens: scan used obs_tokens — matches the historical
   default (continuous flag unset in phase7 harness). Not a discrepancy.
4. uncertainty-penalized evaluation: not used historically in phase7
   (unc_weight unset) — correctly absent from scan.
5. action-index-only comparison: scan compared action types, params
   only in the first probe round — a sensitivity limitation, recorded.
6. oracle fidelity: depth-1 oracle scoring uses ranker value of the
   real next state — mixing real transitions with learned values; a
   hybrid anchor, documented as such.
7. probe representativeness: 6 probes (2/stratum), rules-manifold
   states only; candidate-generated trajectory states underrepresented.
8. checkpoint config: ens_core_6003 verified identical across uses.

## What survives the audit

the PD1 defect reproduction does NOT depend on any of these gaps — it
is arithmetic in the selection rule itself. The 0.833 corrected-planner
divergence used the same scan harness, so it inherits gaps 1-2: it is
evidence that the WM CAN matter at deployed budget, not yet proof of
its effect in the exact historical configuration.
