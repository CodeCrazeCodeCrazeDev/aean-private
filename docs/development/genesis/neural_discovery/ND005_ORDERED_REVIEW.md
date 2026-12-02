# ND005 ordered comparison results

The four comparisons used one detached simulator checkout, disjoint train and holdout worlds, actual executed actions for the clean path, and three fixed training seeds. This is synthetic development evidence. No independent confirmation or live qualification took place.

| Comparison | Result | Disposition |
| --- | --- | --- |
| Corrected training records vs legacy records | 67 of 1,023 training actions differed from their legacy labels. Legacy held-out RMSE was 0.08396–0.08577 and corrected RMSE was 0.08546–0.08738. | The repair improves fidelity to the executed event. It did not improve error under this matched small-model test. Preserve the defect evidence and do not promote legacy mislabeled records. |
| Observable action history for settlement and refinancing | Adding five executed actions improved cash RMSE in one of four regimes and worsened approval Brier error in all four. | This representation provides no consistent information gain. The cash target includes all net cash changes after six steps, so settlement-specific identification is unmeasured. The extra features contain past actions, not a full past economic observation sequence. |
| Six-step intervention return vs immediate forecast | Ordinary-depth immediate-reward training had pooled oracle regret 0.04215–0.04734. With the six-step target, regret was 0.05141–0.05486. | The longer target did not improve paired action selection under the same training and evaluation inputs. This is a snapshot result under rules continuation, not closed-loop performance. |
| Shared vs ordinary depth | Shared two-block scoring had regret 0.04561–0.05959. Weight sharing beat ordinary depth in one of three seeds under the six-step target. | Both execute two equal-width residual blocks per forward pass. Shared uses 4,129 stored parameters, ordinary uses 5,185. This matches block compute, with parameter-matched confirmation still unrun. |

The rankers were compared descriptively with additive ridge and always-WAIT, both at 0.05843 pooled regret. The additive control has no state-by-action interactions and is insufficient to establish superiority. Previous stronger interaction-ridge evidence remains relevant. No validated candidate replaces the frozen experimental reference.

The run used 689 held-out transition rows and 159 held-out decision snapshots. Wall time was 13.37 seconds and peak process RSS was 319,568 KiB on Linux. Per-regime scores, optimization losses and timing are in the result receipt. Full episode return, calibration beyond the reported Brier score, retention and Windows performance were outside this scope.

Reproduce from the pinned Devin checkout with `PYTHONPATH=. OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python /path/to/neural_discovery/probe_ordered_comparisons.py /tmp/nd005-ordered.json`.

[Contract](EXPERIMENT_CONTRACTS/ND005_ORDERED_COMPARISONS.md) · [Results](BENCHMARK_RESULTS/ND005.json)
