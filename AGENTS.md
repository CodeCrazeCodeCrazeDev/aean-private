# Verification

- Use `python -m pytest tests`, not only `python tests/test_aean.py`: the direct runner occurs before some test definitions, and does not run the other test modules.
- Set `PYTHONPATH=.` when running scripts from the repository root. On this low-memory CPU workstation, use `OMP_NUM_THREADS=1`, `MKL_NUM_THREADS=1`, and `OPENBLAS_NUM_THREADS=1`.
- The shared Python environment has unrelated pytest plugins. For an isolated run, set `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` and explicitly load needed plugins with `-p pytest_cov -p pytest_timeout`. Coverage targets are `aean`, `belief`, `env`, `eval`, `ops`, and `training`.
- Windows pytest timeouts use the thread method and can terminate the entire test process. Instrumented neural tests can be slow under memory pressure; distinguish timeouts from assertion failures.
- `scripts/smoke_test.py` creates and removes `scripts/_hist.jsonl` relative to its working directory. Run it from a new temporary workspace containing a `scripts` directory, with the repository's absolute path in `PYTHONPATH`, to avoid touching an existing corpus.
- `scripts/commercial_demo.py --out <new-directory>` and `scripts/field_trial_demo.py --out <new-directory>` use fictional local fixtures. They do not demonstrate real customer outcomes.
- `scripts/device_audit.py` is a heuristic static check, not CUDA validation. Some intentional CPU tensor allocations are flagged; inspect findings rather than suppressing them to obtain a clean result.
- `scripts/baseline_bakeoff.py --load-ckpt <checkpoint> --seeds 1` can evaluate an existing checkpoint without retraining. Additional seeds after seed zero train fresh models; do not treat repeated evaluation of one checkpoint as independent training seeds.
