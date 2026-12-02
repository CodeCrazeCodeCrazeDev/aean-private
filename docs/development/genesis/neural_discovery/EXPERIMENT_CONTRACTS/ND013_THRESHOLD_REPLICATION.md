# ND013 replication and conservative calibration

Keep ND012's statistical fit, probability calibration and generator. Use seed block 20520 for threshold selection and 20530 for fresh holdout, with three pattern offsets and 1,024 worlds per pattern. Compare persistence tracker and persistence ridge on the same holdout in two arms:

- Frozen replication uses tracker 0.770 and ridge 0.787.
- Conservative calibration uses ND012's single-threshold objective on the new threshold set with a limit of 20 extra false alarms on each protected pattern versus the no-warning tracker at 0.50.

Freeze the calibrated pair before using holdout outcomes. Both arms judge recovering and ordinary patterns against the original +25 limit. Compare persistent shortfall catches only when both models qualify. If ridge equals or exceeds tracker catches in a jointly compliant arm, designate it the challenger for later neural research, with explicit scope if arms disagree. Preserve all pattern counts and thresholds. Neither arm can change operating defaults, and no neural training will run. One CPU thread, 120-second limit.
