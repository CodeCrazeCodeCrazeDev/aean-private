# DIL14 / DIL15 action-conditioned predictive control — 2026-12-09
Parent 4604f2744dbd9a284d39316d6f590eabe6acd0c5. Master remains 9b1991cf9de5fa3a1f3120e36abb22a203380a1d at inspection. Parallel Devin 5e236d8 replication reports combo vs GRU sign gains +.032/-.086/-.022, 0/3 pass, MSE ratios 1.085/1.037/.919; pooled 6 seed mean ~+.03 below +.05. Substrate-only mechanism, no promotion; recovered log not independently replicated. No production change or incremental spending.

## Acquisition
Local git ls-remote failed DNS, Actions artifact inventory previously empty; permissions endpoint unavailable. Successfully manually transferred exact standalone env/tanks.py (6734 bytes), verified Git blob 4f0996c723904ef359b551066cf75d922d8d2019 before execution. Initial text copy mismatched one docstring line, corrected using raw base64 line verification; exact blob then passed. Actual non-economic simulator, not EconomyEnv or entrepreneurial proof. DIL12 64-episode pilot, DIL13 economic planner comparison and PyTorch checkpoint parity remain pending.

## DIL14
Frozen protocol d0244d80ff072b1870b3aa3b920e66caee2a745e. 48 train worlds / 48 test worlds, 1120 train branches/1290 test branches, 5 constant valve actions, 4-step branch targets, 3 observed frames, 3 seeds. Snapshot equality asserted after each collection group. Ridge vs 25->32->32->9 MLP (2185 parameters per member) and state-only neural ablation. Test regimes normal, delay2, leak.08, combined held out. Torch2.10.0+cpu, numpy2.3.5, sklearn1.8.0, Python3.13.5. 240 closed-loop arm episodes; CPU run wall 4.6068 s; neural fit 2.1030 s. Local runtime not owner hardware.
|Regime|Ridge level MAE|Neural level MAE|No-action level MAE|Ridge reward MAE|Neural reward MAE|Neural ordering|Ridge ordering|
|---|---:|---:|---:|---:|---:|---:|---:|
|normal|.074743|.056877|.184899|1.183040|.918062|.834559|.963235|
|delay|.080325|.058672|.171084|1.441624|.876378|.684411|.693916|
|leak|.051610|.035308|.181530|1.301260|.584693|.889785|.741935|
|combined|.076650|.071388|.184073|1.693641|.926329|.762219|.611625|

|Regime|Fixed reward/breach|Feedback reward/breach|Ridge reward/breach|Neural reward/breach|
|---|---|---|---|---|
|normal|-9.881638/1|-13.305336/.083333|-30.743487/0|-4.742618/0|
|delay|-10.953218/1|-15.236477/.666667|-31.936047/0|-15.080931/1|
|leak|-13.122975/1|-6.015396/0|-31.889851/0|-3.057671/0|
|combined|-13.242860/1|-9.055062/0|-33.023762/0|-8.361587/0|
State-only action tie first produces same policy outcomes as ridge. Neural gains vs strongest raw-reward nonneural +.5200575/-.3768493/+.4916926/+.0765843; gate false. Heldout level MAE gate passes. Raw cumulative reward distorted by early breach termination; strongest raw reward comparator in delay was fixed, itself 100% breach, so formal breach comparator passed there but absolute safety unacceptable. No threshold changes or promotion. Actual simulator outcomes not real economic events.

## DIL15
Protocol 43bed1b2a2f18d26ae3281fc873333ed54e6162f frozen after DIL14 before new test. Frozen weights, 96 new worlds (24/regime), 288 arm episodes. Safety filter max predicted L2 across ensemble and horizon <=.9, if empty minimize predicted max. Safety vs unconstrained actions identical in 96/96 worlds; 12 fallback steps total in delay (mean .5 per world), no other fallback. Delay breach neural and safety both 22/24, feedback 21/24. Other regimes all zero breach. Feedback mean reward -12.988266/-16.040127/-5.796604/-8.798183; safety and neural -4.825400/-14.564691/-2.909218/-8.048327. Relative gains .628480/.091984/.498117/.085228; all unmet zero. Fixed-horizon diagnostic penalty 5 per missing post-breach step: delay feedback -36.665127 vs neural/safety -21.231358; not a promotion endpoint. Gate FALSE; reject filter for promotion. Wall 2.4435 s. Ensemble maximum is not calibrated uncertainty; clipped observed levels cannot measure overflow magnitude, training target does not explicitly predict breach hazard, four-step constant-action model may miss delayed longer-term effects.

## Reproducibility
Conversation archive AEAN_DIL14_DIL15_reproducibility.zip 330603 bytes SHA256 47623e69a4caf9b3d5154196e5d3dc48077abe3be9c947c4a06b1e5b0676087f, ZIP integrity pass. Full code, exact simulator, data, weights, predictions, per-episode actions, logs, manifest in archive, not raw files in GitHub. SHA256:
tanks.py 67be83cfbedc14a2f92eb35d3f546e64bf06828cc64c3199d5723b09e1e864c9
experiment.py be1f0d0430922e50a60e1414c16d292c2eb8869d6cab149fb6d0cc173312fda1
data.npz 7429522fdb8f2afe8fb08ad78f6ea7c9acf00819beff9d30dfe844049e177b1e
weights.npz eaf61232859337349582b07374f1a8d102c51a1a6cfc8941ada25d978d59eab0
predictions.npz 0aa4485059bb60fde10b8e454bff127e7b8fed301655984484eaecbf726dbf3f
result.json 16f56c1c359b6c23e71d731b8bafb7c529f1a756421b98d147362ab67cb8038e
safety.py e7e0bd12b7f5bbba7fa33c13d3614124ff6d9527fa8d928ac58303750bf19577
safety_result.json 1e85aceda01cceb1b52e12f108c70efb724bc925907a388617cbeeb0a17540fd
Run after extraction: OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python experiment.py ; python safety.py. Windows equivalent set env vars then run. No independent replication; tiny sample, fixed scenario params, no full AEAN neural backbone tested, no causal or entrepreneurial claims.

## Next executable action
Prioritize completing pending EconomyEnv actual pilot using a verified full checkout on authorized CPU environment; direct clone blocked here. In parallel, use exact standalone TanksEnv for a materially new mechanism test only if needed: infer latent delay/queue from observable conservation identities, learn explicit breach hazard / unmet loss with horizon long enough to capture delayed dynamics, compare strong conservation-based statistical controller vs neural residual and baseline, freeze fresh seeds/regimes and termination-aware primary objective before fitting. Avoid further threshold tuning on DIL14/15 test worlds. No production promotion; mission remains active, NO_QUALIFIED_ARCHITECTURE.