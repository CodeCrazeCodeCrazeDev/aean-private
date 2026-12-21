# AEAN bounded worker checkpoint — ARC-0046 recovery / vintage gate v1
Date: 2026-12-21
Status: BLOCKED_EXTERNAL_EVIDENCE_AND_RUNTIME; documentary checkpoint only. No model training, no synthetic experiment, no numerical benchmark, no qualification.

## Identity and isolation
- Repository: CodeCrazeCodeCrazeDev/aean-private (GitHub repository ID 1454963945; public visibility; push permission observed).
- Default branch: master.
- Base commit verified from refs/heads/master before branch creation: d13c1b5b4ac60c2d3623ada91315e3b1f3a19e0b.
- New isolated worker branch: research/swarm-aean/worker-20261221-vintage-preflight.
- Branch created from the verified base SHA above. No existing branch with this exact name was returned by the preceding branch inventory.
- No existing research branch was modified. No AGFII repository was accessed or changed.

## Recovered durable checkpoint and frozen contract
- Stable handoff branch observed: research/swarm-aean/handoff-v1, head da8dd0daeb3546091cd09c6c55c5e22143e53a8c.
- Handoff file: research/fnl_handoff/LATEST.json; blob SHA a0ddd01905c08575baab86bc518904a15b9630b3.
- Handoff dated 2026-12-20. It records a static audit of K3/EFM/typed-decision sources, a confirmed observable-state adapter gap, and zero runtime tests.
- Frozen NAD delivery gate: research/nad_delivery/DELIVERY_GATE.md at commit 7eb4f715cfc493c440e3517c700758004dce0e37.
- Prior model source blobs recorded by that gate/handoff: model_v1.py 12c95daf852fadde6cc8a443082d362aaf912900; typed_decision.py ac13f6edd4ed64bb4b2bd1e5dc62b64a43574ed2; state encoder db94de6d30d3dc78a33ec6e0abeb5b4386baad04; backbone 49c945faf67afc185642f59c443e4fbd11272ece; typed tests 89123840466c07829f0340af58a8f781b873cd3b.
- Frozen gate requires explicit schema, masks/provenance/time cutoff, uncertainty/abstention, reproducible inference and tests. It preserves Devin's training pause, positive prospective identifiability preflight and reviewer/operator signoff. Engineering readiness, trainability, trained status, evaluation and qualification are separate statuses.

## One targeted ARC-0046 recovery attempt
- Queried repository code search for "ARC-0046 GRU ridge reservoir MLP": zero results.
- Queried commit search for "ARC-0046": zero results.
- Checked research/arc0046/ on master: directory listing returned no content.
- Therefore ARC-0046 incremental results and its exact frozen contract were NOT recovered. The previous handoff explicitly warns that a prior raw AWI-MECH-V5 path fetch returned 404 and that a registry summary is not ARC-0046. No GRU/ridge/reservoir/MLP adjudication is possible from the available evidence. Do not reconstruct missing metrics or treat registry summaries as raw results.

## Devin/preflight identity discrepancy
- Branch inventory showed devin/research-swarm-jepa-controls.
- The branch ref endpoint returned SHA 7777d80a638eb7f96baa5e883c679a8287d18dac. Inspecting that commit showed a 2026-12-15 Gate-1 reply-rate semantics commit, not the expected current neural-research checkpoint. Fetching NEXT_ACTION.md and IDENTIFIABILITY_PREFLIGHT_SPEC_V1.md by the branch name returned 404.
- Thus the branch name is visible but the expected current Devin neural checkpoint and preflight remain unverified. The returned commit must not be assumed to contain the binding preflight.
- The latest worker handoff says operator-frozen field schema/action catalog and a runnable CPU repository environment are still missing.

## High-information finding and decision
The already recovered static audit identifies the highest-risk interface defect: TypedStateEncoder lacks observation mask, provenance and vintage inputs; it uses positional hard-coded field types and clamps excess field indices to the final embedding. TypedStatePool has no validity mask. The epistemic output is not established as calibrated uncertainty.
- Remedy A: add a positional mask without a frozen field schema. Rejected: cannot establish field identity, units, source admissibility or vintage semantics and retains clamping.
- Remedy B: obtain the operator-frozen schema/action catalog, then implement ID-keyed strict adaptation and mask-aware pooling. Selected; it is the only defensible route.
- This run did not change runtime code because the prerequisite schema and executable environment were not present. Do not treat documentation or branch creation as closing the adapter gap.

## Paper inspected this cycle
Haval Tariq Sadeeq, Lailan M. Haji, Shimal Sh. Taher, Ahmed J. Mohammed, Nashwan M. S. Hussein and Omar M. Ahmed, "Data-Vintage Leakage in Machine Learning: Real-Time Evaluation of Forecasting Models Trained on Revised Official Statistics", Information 17(12), 1295, published 2026-12-15. DOI: 10.3390/info17121295. Publisher full text inspected: https://www.mdpi.com/2078-2489/17/12/1295 . Peer-reviewed journal article as presented by the journal; full-text, not abstract-only.
- Exact reported claims: six models across crop and food-security release archives; when scored against latest release, real-time MAE was 28–47% higher than leaky backtest MAE; the gap largely came from revised forecast-origin inputs rather than revised training data. First-release truth did not show a consistent difference. Revision-risk classifier AUROC 0.79–0.80; two-point corrections did not reduce real-time error; intervals calibrated on prior real-time errors had 88–92% observed coverage versus 85–89% for leaky-calibrated intervals.
- Limitations: empirical domains and release archives are specific; only a few forecast origins; coverage results are empirical and not finite-sample conformal guarantees because exchangeability is not established; findings do not identify an AEAN neural architecture or establish causal economic mechanism learning. The paper itself says the review of recent studies is not systematic.
- Reproducibility: paper reports Python 3.13, NumPy 2.5, pandas 3.0, scikit-learn 1.9, LightGBM 4.7, Matplotlib 3.11 and two CPU cores. Appendix/release archive provenance must be inspected before replication. The publisher article is CC BY 4.0 according to its article license page; this does not license underlying third-party datasets automatically. No data were downloaded or reused.
- Design implication: temporal splitting alone is insufficient where historical inputs are revised. Each field needs a release/vintage known-at cutoff and replayable revision identity. Calibration residuals must also be restricted to those available at the forecast origin.
- Falsifier for the AEAN adapter: inject a later revision with known_at after cutoff; if it changes the earlier input tensor, encoded state, uncertainty or decoded action, reject the adapter. Also reject if same schema/vintage/cutoff cannot replay deterministically.
- Literature registry dedup key: DOI 10.3390/info17121295. Compare with Croushore & Stark (2001), DOI 10.1016/S0304-4076(01)00072-0, which motivates real-time vintage archives but predates the ML-specific decomposition. These papers support a data-contract requirement, not architecture superiority.

## Preregistered next acceptance test (not executed)
Prerequisites: verified current Devin neural checkpoint/preflight; operator-frozen field-ID/order, units/types/ranges, source admissibility, observed_at/known_at, revision/vintage policy, missingness semantics, normalization, action catalog; authorized CPU repository runner.
Failure criteria:
1. Unknown, duplicate, missing or extra field IDs are silently reordered, dropped, clamped or aliased.
2. Changing payload bytes for a non-OBSERVED field changes any numeric model input or downstream state.
3. A value/revision whose known_at exceeds decision cutoff changes replay.
4. Unknown source/license/catalog version does not fail closed.
5. NaN/Inf or invalid units enter as ordinary observed values.
6. Identical approved schema, vintage and cutoff does not produce deterministic replay.
7. Existing typed-decision regression tests fail.
Run with one CPU thread, peak RSS target below 1 GiB, report measured RSS/time, deterministic test vectors, schema hashes and all failures. No optimizer step or synthetic training.

## Execution accounting
- GitHub reads and branch creation: completed through connected GitHub integration.
- Repository code execution: unavailable in this invocation; no local repository checkout or CPU test runner exposed.
- Runtime tests: 0. Training: 0. Dataset access: 0. CPU threads/RSS: not measured. Spend: $0.
- Implemented: isolated documentation checkpoint only. Tested: no runtime test. Qualified: no.
- No branch merge, PR, deployment, production change, credential access, external contact or restricted data access.

## Resume pointer and next action
1. Obtain the operator-frozen observable schema/action catalog and authorized runner; keep training paused.
2. Verify the actual Devin branch head against the expected neural research checkpoint, not merely its branch name; recover the preflight document from that verified commit.
3. Make one targeted ARC-0046 recovery attempt only when a concrete artifact locator or commit identity is supplied; do not repeatedly search blind.
4. If ARC-0046 is still unavailable, implement the strict adapter only after schema freeze and run the preregistered mask/vintage/replay suite.
5. Preserve the frozen 500/20 gate, external ethics/licensing, reviewer/adjudicator and FinNLI requirements. No promotion from synthetic or documentation-only evidence.
