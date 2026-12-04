# DCA-01 closure

**Sustain suspension and close the operational adoption question for V1.** The integration routes in the reviewed operator CLI and UCR do not invoke neural PUCT. Research code remains separately callable. Prior SCLA probes at `ae14c0d0d5e49bb261e500f955702d9d1f7128ce` remain relevant to legacy `puct_plan`: the reviewed integration source still ranks zero-visit slots using a denominator floor at `aean/planner.py:840–847`. A remediation to another selector is not proof of general repair.

Reviewed the tracked closure and correction documents 34–39 under `docs/development/architecture_reconciliation/`. Document 33 and the raw episode-power artifact named by 39 were absent from the pinned tree. The historical reported values (mean -0.468, SD 1.089, n=24) imply SE about 0.222 and an approximate 95% paired t interval of [-0.928, -0.008], conditional on the illustrative summary and usual assumptions. This is a diagnostic after arm/protocol changes, not a confirmatory superiority or harm claim. Unrestricted execution is a different policy; it is not a mathematical upper bound on thresholded policies. The power correction makes the sample demand more feasible under assumed variance, but creates no demonstrated gain. No additional expensive run and no continual learning were initiated. Keep rules and statistical challengers.

## Separate pinned remediation branch

Reviewed closure register 33 and frozen contract 32 at `b97f026acb3210c2fe0653de4eaf7afc1a13af61` (`devin/pinned-candidate-v1`). It retains the legacy route while adding explicit eligibility and edge semantics. The small correctness battery plus unified-core tests passed **13/13** in the clean Linux environment. The exported checkpoint matched its SHA-256 and size manifest and loaded with weights-only deserialization. This verifies the export bytes, with the original legacy pickle identity still a provenance claim in that manifest. These results belong to the research branch and do not change the verified integration behavior.

```sh
git checkout --detach b97f026acb3210c2fe0653de4eaf7afc1a13af61
PYTHONPATH=. PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 OMP_NUM_THREADS=1 python -m pytest -q tests/test_planner_correctness_dca01.py tests/test_unified_core.py
sha256sum audit/ens_core_6003_export_v1.pt
```

The original confirmation freezes a paired survival target and protected-regime margin. The post-pilot return power diagnostic cannot substitute for power on paired survival discordance. The contract-compliant and best-effort arms must also remain distinct. These limitations reinforce closure without implying that a powered survival experiment rejected superiority.

[Focused log](dca_focused.log) · [Export identity](dca_export.json)
