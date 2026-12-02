# Phase 0 and Phase 1 review

Scope is read-only branch audit, synthetic integrity fixtures and checkpoint inference. No new training or architecture trials ran. The tested branch for simulator source remains `6f7ba428bd4f1d8a1b16b5eefdde47cfa5b78fb6`. The research adapter is isolated from the protected runtime and existing checkpoint bytes.

## Measured references and challengers

| Reference | Measured result | Scope |
| --- | --- | --- |
| Continuous K3Loop, frozen checkpoint | Citizens and combined survival 77.8% / 72.2% | ND001, 18 worlds per regime, synthetic only |
| Rules | Citizens and combined survival 94.4% / 94.4% | ND001 same worlds |
| Continuous persistence with the same ranker | Citizens and combined survival 5.6% / 5.6% | ND001 same worlds |
| EWMA | Unmeasured on the matched episode or action-effect tasks | Available as a time-series baseline |
| Compact-history ridge | 0.03704 pooled RMSE | Delayed-effect data-dose, matched on 374 snapshots |
| Interaction ridge | +0.135 mean return versus additive ridge, ahead of all neural seeds | Fixed-opening simulator task, 192 fresh worlds |
| Existing AEAN GRU | 0.03706–0.03751 pooled RMSE | Delayed-effect data-dose, three seeds |
| Compact Kimi-inspired EFM | 2,237,393 parameters, 24.4 ms median | Random-init CPU smoke, no decision benchmark |
| Loop Transformer | 1,479,542 parameters, 16.7 ms median | Random-init CPU smoke, no decision benchmark |

## Integrity findings

| Check | Disposition |
| --- | --- |
| Chronological history | Confirmed. The legacy join matches equal observation values across episodes and can give a terminal-row predecessor to an episode start. The adapter records time-ordered history directly. |
| Proposed versus executed actions | Confirmed. Under a forced WAIT, the original collector retained the proposed BUILD in the training tuple paired with the executed outcome. The adapter retains both identities and uses the executed action and parameters for its training features. The checkpoint comparison changes inference history only. |
| Paired action-effect labels | Order-independence passed for the tested snapshot fixture. This rules out an ordering-dependent restore defect in that case. Sequence-wide leakage and the effect of forced actions on all targets remain unverified. |
| Citizens failure and excessive PRICE | The closed-loop outcome and action counts were reproduced in the earlier direct-value case. An opening override improved outcomes even with a fixed choice. Objective mismatch and repeated exposure are plausible. Because the checkpoint's training data contains the two confirmed defects, their contribution to the continuous champion remains unmeasured. |
| Interaction ridge | Source review found shared observable inputs and seed blocks separated between train and holdout. Ridge additionally receives explicit products that the neural model must learn. No obvious split overlap or unequal observation access was found. This does not certify all historical pipelines or isolate scaling from model variance. |

Legacy temporal-history and mislabeled-action comparisons are **invalid for architecture attribution**. Keep the original numeric receipts for their exact implementations. Do not reinterpret them as a clean architecture comparison. The corrected feature-preparation adapter is tested, but the original legacy optimizer and its stored checkpoints were not retrained from corrected records. A fair architecture reranking therefore remains open. The frozen policy can still serve as a versioned behavioral reference.

[Prior experiment evidence](../K3LOOP_INDEPENDENT_REVIEW.md) · [Integrity contract](EXPERIMENT_CONTRACTS/ND003_DATA_INTEGRITY.md)

## Reproduction and stop point

The five integrity fixtures passed, including fixtures that explicitly reproduce the legacy defects. The corrected-history-only replay reproduced every recorded return and survival outcome for all three arms on all 72 worlds. The continuous K3Loop remains the measured policy reference, with no cleanly retrained challenger to rerank. This is a negative result for an inference-only fix and leaves training contamination unresolved.

From a detached Devin checkout with the ND001 environment, run:

```sh
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest -q -p no:cacheprovider /path/to/neural_discovery/test_transition_integrity.py
python /path/to/neural_discovery/replay_frozen_champion.py /tmp/nd003.json --executed-history
```

[Replay](BENCHMARK_RESULTS/ND003.json) · [Ranked next experiments](NEXT_RESEARCH_TASK.md)
