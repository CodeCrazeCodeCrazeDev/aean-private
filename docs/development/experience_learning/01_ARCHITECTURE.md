# EECLA Phase 1+ — architecture

Verified chain (today):
observe → evidence → decision → receipt → synthetic outcome →
prediction-error/beliefs → decision adjustment  (ends here)

New architecture (this directive):
experience contract (Phase 1, DONE) → outcome verification/credit (P2)
→ versioned replay dataset (P3) → governed continual learning (P4)
→ retention/non-inferiority gates (P5) → closed loop trace (P6)
→ recursive cycles via SelfImproveLoop (P7)

Design decisions:
- No optimizer inside WorldSystem.step() — operational inference and
  candidate training remain isolated processes.
- Experiences carry evidence_class end-to-end; dataset manifests hash
  provenance; holdouts are experience-level, not row-level.
- Promotion reuses eval/track.py (Holm + non-inferiority); a new
  provider-version swap path must be built before any qualified
  candidate reaches inference — currently MISSING.
- Learning arms A–F map to existing measured baselines: A=frozen rules,
  B=memory/OD channel, C=statistical beliefs (persistence/ridge),
  D=ranker heads (105k params), E=adapters (not built), F=wm_pretrain.
