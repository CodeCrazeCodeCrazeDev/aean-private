# K3Loop temporal-provenance comparison

Run in detached source `b7b4a3f0f56fe3f0fcb61f5c3703bf5d8f245c2a`. The baseline is the original four-seed harness with Python and PyTorch seeded to 71. Use its original simulator settings, training schedules, PUCT and acceptance rules. One run per arm, maximum 420 seconds per process, one CPU thread. Canonical branches are outside the experiment.

The candidate changes only where history comes from. At data collection, save the simulator trace prefix with each observation. Build history from that prefix, including the action the simulator actually executed, and reset on each episode. At decision time, supply the same kind of executed-action history. Do not change the recorded current action, targets, models, optimizer or decision search. Keep no-history and architecture ablations separate.

The comparator's reconstructed histories come from matching quantized observations to next states. This permits noncausal matches and cross-episode collisions. The audit compares the reconstructed and verified trace histories on the identical training rows. This is an engineering comparison on the existing evaluation seeds, which will have been exposed by the baseline and published experiments. Treat its results as diagnostic. Any win would require a fresh frozen confirmation and simpler-control ablations before claims of superiority.

Report survival and returns for all four regimes, per-seed results, total time, peak RSS and the original verdict flags. Preserve all failures. Do not qualify any canonical gate from this run.
