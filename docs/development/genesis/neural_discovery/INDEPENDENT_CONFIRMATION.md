# Independent confirmation

ND001 is an isolated replay of the exact stored artifact in its published environments. An independent human reviewer and a fresh holdout are pending. The selected-instance upstream report describes a retrained seed, which is separate from the stored checkpoint used here. Preservation and hash checks do not prove training reproducibility. No acceptance gate has advanced.

The original K3Loop-with-uncertainty and rules aggregates matched to within 1e-12 in all four regimes. The exact stored weights used 177,743 transition parameters and 105,390 ranker parameters. Peak Linux RSS was 237,672 KiB and the replay took 46.2 seconds. This does not qualify the Windows target.

Run both probes from a detached checkout of the pinned Devin source with `PYTHONPATH=. OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1`. Use `python /path/to/neural_discovery/replay_frozen_champion.py /tmp/nd001.json` and `python /path/to/neural_discovery/probe_leaf_oracle.py /tmp/nd002.json`. Each checks the artifact digest and uses restricted checkpoint loading. [Champion replay](BENCHMARK_RESULTS/ND001.json) · [Leaf diagnostic](BENCHMARK_RESULTS/ND002.json)
