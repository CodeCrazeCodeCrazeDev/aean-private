# AEAN worker checkpoint — ARC-0046 recovery and vintage-contract adjudication
Date: 2026-12-22
Status: BLOCKED_EXTERNAL_EVIDENCE_AND_RUNTIME; documentation checkpoint only.

## Identity / isolation
- Repository: CodeCrazeCodeCrazeDev/aean-private; GitHub repository ID 1454963945; public; default branch master.
- Verified base commit: d13c1b5b4ac60c2d3623ada91315e3b1f3a19e0b.
- Branch inventory contained no exact branch named research/swarm-aean/worker-20261222-arc0046-recovery before creation.
- Created isolated branch research/swarm-aean/worker-20261222-arc0046-recovery from the verified base SHA. No existing research branch or AGFII repository changed.

## Frozen contract and checkpoint recovered
- NAD delivery gate: research/nad_delivery/DELIVERY_GATE.md at 7eb4f715cfc493c440e3517c700758004dce0e37; fetched blob SHA 118f134043a1a0dd9e0c3132e62a325977909641.
- Gate requires explicit input schema, masks/provenance/time cutoff, state encoder, interchangeable backbone, task heads, uncertainty/abstention, reproducible inference and tests. It separates engineering-ready, trainable, trained, evaluated and qualified. Training remains paused pending positive prospective identifiability preflight and reviewer/operator signoff.
- Stable handoff file fetched from research/swarm-aean/handoff-v1: research/fnl_handoff/LATEST.json, blob SHA 27f8f7f95b1a5e9486fe107b5752a15f9c094c08. It points to worker checkpoint commit 8510b3c215cd92c1373b17b7b596d19bf1af43a5 at research/runs/aean-worker-20261221-vintage-preflight/ARC0046_RECOVERY_AND_VINTAGE_GATE_V1.md.
- That prior checkpoint was read in full. It records ARC-0046 not recovered, expected Devin checkpoint/preflight unavailable, schema/action catalog and runnable CPU environment absent, and no runtime tests/training. Its identified model-interface defects remain unclosed.

## ARC-0046 adjudication
- Existing checkpoint documents a single targeted attempt: code search for ARC-0046/GRU/ridge/reservoir/MLP, commit search for ARC-0046 and master path check. All returned no artifact. The earlier raw AWI-MECH-V5 fetch at b90700f52a8305b11cae3053de0afe1bc1782e25 returned 404. No raw incremental results or frozen ARC-0046 contract are available.
- Current run performed no further blind ARC search, respecting the one-targeted-attempt limit.
- Therefore no frozen-weight GRU vs ridge/reservoir/MLP numerical adjudication can be made. Baseline convergence warnings cannot be reinterpreted without original logs, seeds, data, preprocessing, split and metric definitions. No missing metric was reconstructed.

## Current identity and evidence checks
- Repository default branch head confirmed by repository commit listing: d13c1b5b4ac60c2d3623ada91315e3b1f3a19e0b.
- Branch inventory confirms devin/research-swarm-jepa-controls exists, but the prior worker checkpoint reports its observed ref as 7777d80a638eb7f96baa5e883c679a8287d18dac, an unrelated Gate-1 reply-rate semantics commit; expected NEXT_ACTION.md and IDENTIFIABILITY_PREFLIGHT_SPEC_V1.md were not found at that ref.
- Searches for FNL-001 charter/taste ledger and ARC-0046 code returned no matches on default-branch code search. Do not infer these absent from repository as a whole; current connector search indexes the default branch only.
- Existing source blob IDs recorded in the frozen gate/handoff: model_v1.py 12c95daf852fadde6cc8a443082d362aaf912900; typed_decision.py ac13f6edd4ed64bb4b2bd1e5dc62b64a43574ed2; state encoder db94de6d30d3dc78a33ec6e0abeb5b4386baad04; backbone 49c945faf67afc185642f59c443e4fbd11272ece; typed tests 89123840466c07829f0340af58a8f781b873cd3b. These are identifiers only, not source/test execution evidence.

## Paper examined
Haval Tariq Sadeeq, Lailan M. Haji, Shimal Sh. Taher, Ahmed J. Mohammed, Nashwan M. S. Hussein and Omar M. Ahmed, “Data-Vintage Leakage in Machine Learning: Real-Time Evaluation of Forecasting Models Trained on Revised Official Statistics,” Information 17(12), 1295, 2026-12-15. DOI 10.3390/info17121295; https://doi.org/10.3390/info17121295. Publisher full text inspected via https://www.mdpi.com/2078-2489/17/12/1295; peer-reviewed journal article; not abstract-only.
- Exact claims reported: six forecasting models over crop and food-security release archives; real-time MAE against latest release 28–47% higher than leaky latest-vintage backtests; most gap came from revised forecast-origin inputs rather than revised training data. Against first-release truth, differences were not consistent. Revision-risk AUROC 0.791/0.798 at two origins; flag-only AUROC 0.648. Point corrections tested did not reduce real-time error; past-real-time-residual intervals had empirical 87.8–91.7% coverage at two origins.
- Limitations: only a few release/test origins; empirical coverage is not a finite-sample conformal guarantee; domains and archives are specific; does not establish causal identification or neural architecture superiority.
- Reproducibility stated: Python 3.13, NumPy 2.5, pandas 3.0, scikit-learn 1.9, LightGBM 4.7, Matplotlib 3.11, two CPU cores; supplement contains scripts/results. Publisher article is CC BY 4.0; third-party dataset licenses remain separate. No dataset was downloaded or used.
- Hypothesis for AEAN data interface: each observed field and calibration residual must carry source, release/vintage and known-at cutoff. Later revisions must not affect earlier replay. This is a data-contract hypothesis, not a backbone hypothesis. It is falsified if post-cutoff revision changes earlier input tensor, encoded state, uncertainty or decoded action.
- Dedup key: DOI 10.3390/info17121295. Prior foundational comparison: Croushore & Stark (2001), “A real-time data set for macroeconomists,” DOI 10.1016/S0304-4076(01)00072-0. Both support real-time vintage control, not model superiority.

## Preregistered closure criteria (not run)
Do not implement the adapter until operator freezes field IDs/order, units/types/ranges, source admissibility, observed_at/known_at, revision policy, missingness, normalization and action catalog, and an authorized CPU checkout/runner is available.
Reject implementation if any unknown/duplicate/missing/extra field is silently reordered, dropped, clamped or aliased; any non-OBSERVED payload changes numeric inputs/state; any post-cutoff revision changes replay; unknown source/catalog version fails open; NaN/Inf/invalid units pass as observed; deterministic replay fails; or existing typed-decision regressions fail.
Then run exact-schema, mask noninterference, as-of leakage, revision replay and existing regression tests. Profile one thread and RSS below 1 GiB. No optimizer step.

## Work executed and limits
- GitHub connector reads: repository identity, branch inventory, frozen gate, latest handoff, prior worker checkpoint; code search for FNL/ARC terms and recent commit listing.
- Branch creation succeeded from verified SHA.
- Runtime tests: 0. Neural training: 0. Datasets: 0. CPU thread count and peak RSS: not measured. Spend: $0.
- Implemented: documentary recovery checkpoint only. Tested: no runtime test. Qualified: no.
- No merge, PR, deployment, production change, credential access, external contact, restricted data access or live action.

## Blocker classification and remedy comparison
- Primary: evidence/provenance (ARC-0046 raw results/contract and current Devin preflight identity absent); operator approval/schema; runtime infrastructure.
- Remedy 1: create positional mask adapter now. Rejected: cannot resolve field identity, source admissibility, vintage or cutoff semantics and retains hard-coded positional assumptions.
- Remedy 2: obtain frozen schema/action catalog and verified preflight, then implement strict ID-keyed adapter and mask-aware pooling with replay tests. Selected.
- A second blind repository search is not a valid remedy. Obtain exact artifact commit/path from the operator/coordinator, or use an authorized public dataset only after its terms/ethics and endpoint preflight are positively cleared. No outreach or terms acceptance performed.

## Resume pointer
Next action: coordinator/operator supplies exact ARC-0046 artifact/contract commit+path and current Devin neural checkpoint/preflight commit, plus operator-frozen observable schema/action catalog and authorized CPU runner. Then inspect source and run the preregistered adapter tests without training. Keep 500/20, FinNLI, licensing, ethics, reviewer and adjudicator gates intact.
