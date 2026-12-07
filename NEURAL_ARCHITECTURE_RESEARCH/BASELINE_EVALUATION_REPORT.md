# AEAN Baseline Evaluation Report

## Operating baselines

- Deterministic rules controller.
- Persistence forecast.
- Per-field EWMA/ridge statistical belief state.
- Human/operator review where evidence is external or action is consequential.

## Measured baseline evidence `[MEASURED]`

Repository baseline and canonical-verdict evidence summarized in `AGENTS.md` and `.devin/rules/ai-entrepreneur-direction.md`:

- PUCT beats rules only under ToM/adaptive competitors in the synthetic economy; in-distribution performance is tied and citizen-demand performance collapses unless gated.
- Persistence and ridge beat the neural world model on 17–18 of 19 fields for one-step held-out forecasting; the learned model misses even deterministic counters.
- `trt_w06_defer` is the first ranker arm to clear the canonical promotion rule: replicated ToM survival advantage, exact citizen ties by construction. This is simulator evidence only and depends on a defer gate.
- `ranker-gated-write-decision-v1` and `ranker-gated-write-defer-v1` failed to beat the ordinary GRU under paired raw-PUCT and defer contexts; learned-mechanism ordering gains do not yet justify changing the decision baseline.
- `ranker-inkling-ordering-v1` supports embedding RMSNorm only as a substrate-level mechanism (+0.0476 mean vs identical LoopTF control); no tested LoopTF arm beat the GRU baseline under the architecture rule.
- `ranker-embnorm-ordering-v1` shows embedding RMSNorm does not clear the same mechanism threshold inside the GRU (+0.0182 mean; no seed >=+0.05), so the ordinary GRU remains the learned ordering baseline.
- Environment oracle leaves substantial headroom, so better decisions remain possible, but current learned state prediction is not the mechanism capturing it.

## Scientific conclusion

Rules + statistical state + narrow learned action ranking is the strongest defensible AEAN baseline. A neural foundation or monolithic world model is not presently justified.
