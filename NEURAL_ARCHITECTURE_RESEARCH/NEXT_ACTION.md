# NEXT_ACTION — resumable state for the autonomous research loop

Updated 2026-12-15 UTC (branch `devin/research-swarm-jepa-controls`; checkpoint baseline `bb55b2cc1397350f0a28ddc5e0e25edf11f699fe` IMAP fetch-stall observability checkpoint).
Registries of record: `AUTONOMOUS_RESEARCH_REGISTRY.md`,
`DAILY_RESEARCH_LOG.md`, `EXPERIMENT_MANIFEST.json`,
`RESEARCH_DECISION_LOG.jsonl`, `docs/awi/11_experimental_results.md`.



## Gate-1 reply-rate semantic disposition checkpoint (2026-12-15 UTC)

`gate1-reply-rate-semantics-disposition-v1` is adopted as bounded measurement governance, not a scientific experiment or new evidence. Artifact `data/gate1_reply_rate_semantics_disposition_v1.json` sha256 `913c2637b90ca58345334bc06dba520535ec78ace089b0243565aa5604a8d5aa`. Under ADR-013, “delivered” for proposal `7fa02021953d7d40` means SMTP/kernel-accepted and not known hard-bounced at the measurement cutoff — a presumed-reachable proxy, not confirmed delivery. The immutable close remains **0/25 accepted sends, Wilson [0.000,0.133]**; the preregistered delivered-send interpretation is **0/20, Wilson [0.000,0.161]**. Registry `min_n=10`/`stop_after=2026-12-15` is not a faithful encoding of the relative stop rule. The close may remain append-only low-resolution negative outcome history, but it is not provider-confirmed delivery, not statistically powered and not mature 14-day ascertainment.

The reporting repair is narrow: learning-readiness closed rows now freeze evidence as of result `known_at`, disclose hard-bounce unreachable/reachable context without rewriting the registered denominator, use the same superseded-evidence view as `metrics.compute`, label mixed close-time/present-tense bases, and prevent post-close evidence from rewriting the historical denominator display. Verification: learning-readiness **25 passed in 8.11s**; focused measurement/reporting selection **124 passed in 325.13s**; live scan k=0/n=25 with unreachable=5/reachable=20 `[MEASURED]`. The supplemental full-suite result is not acceptance evidence for this lane.

**Next executable action after this checkpoint:** do not reopen or rewrite the close, do not implement metrics-v2 speculatively, and do not treat this semantics decision as new evidence. The operator-gated semantic blocker is resolved, but the scientific program remains externally blocked. Await substantive dataset/reviewer evidence, authorized real venture/customer outcome evidence, or a newly discovered predeclared identifiable nonlinear/multistep bottleneck satisfying `identifiability-preflight-spec-v1`; otherwise preserve the external-evidence-blocked state without manufacturing synthetic experiments `[REPO]`.

## Gate-1 IMAP SEARCH-stall observability checkpoint (2026-12-15 UTC)

`gate1-imap-search-stall-observability-v1` is implemented as a small bounded reliability repair, not a scientific experiment. Artifact `data/gate1_imap_search_stall_observability_v1.json` sha256 `2b71f9487f5c4bb433d0fc0659373f331b0bc99df80e72a25dc1d84c8432fee8`. A non-OK IMAP `SEARCH` response now records `stalled_source=imap:search` plus `search_failed`; missing, non-list, non-bytes or all-nonnumeric SEARCH payloads record `malformed_search_response`. `poll_imap` appends a typed `kind=error`/`action=stalled` outcome naming `imap:search`. An empty byte SEARCH payload remains a clean no-mail result, stale diagnostics are cleared at batch start, and the watermark remains fail-closed; the mailbox search is retried rather than silently treated as empty. No automatic dead-lettering, skipping, deletion, suppression, network access or external action was introduced.

Fresh verification after the final implementation: focused Gate-1 selection **139 passed in 162.06s**; inbound+sync selection **52 passed in 20.50s**; registry/architecture selection **25 passed in 23.50s**; live read-only `reply_rate` dry runs remain n=25/censored=0 on 2026-12-09 and n=19/censored=6 on 2026-12-08. Full suite not rerun and not claimed `[MEASURED]`.

**Next executable action after this checkpoint:** do not redesign stop rules, writer semantics, transport-authentication policy or dead-lettering unilaterally. Await operator disposition of delivered-send/`stop_after` and hard-bounce denominator questions, substantive dataset/reviewer evidence, or a newly discovered predeclared identifiable nonlinear/multistep bottleneck satisfying `identifiability-preflight-spec-v1`; otherwise preserve the external-evidence-blocked state without manufacturing synthetic experiments. Residual stall limits are narrow: exception-level connection/login/search/fetch failures remain generic errors rather than typed poll outcomes, and persistent stalls still require retry/server recovery/operator intervention `[REPO]`.

## Gate-1 IMAP fetch-stall observability checkpoint (2026-12-15 UTC)

`gate1-imap-fetch-stall-observability-v1` is implemented as a small bounded reliability repair, not a scientific experiment. Artifact `data/gate1_imap_fetch_stall_observability_v1.json` sha256 `521c42d5914f5a8ff98ad695c713a24ab454870bf9678b05863f47b45a297bb4`. A failed or malformed per-UID IMAP `FETCH` now records `stalled_uid` plus `fetch_failed`/`malformed_fetch_response` through an optional diagnostics side channel, and `poll_imap` appends a typed `kind=error`/`action=stalled` outcome. The `(messages, watermark)` return contract is unchanged and the watermark remains fail-closed at the last successfully processed UID; the stalled UID is retried rather than skipped. No automatic dead-lettering, skipping, deletion, suppression, network access or external action was introduced.

Fresh verification after the final implementation: focused Gate-1 selection **134 passed in 49.55s**; inbound suite **43 passed in 20.59s**; inbound+sync selection **47 passed in 15.20s**; live read-only `reply_rate` dry runs remain n=25 on 2026-12-09 and n=19 on 2026-12-08. Full suite not rerun and not claimed `[MEASURED]`.

**Next executable action after this checkpoint:** do not redesign stop rules or writer semantics unilaterally. Await operator disposition of delivered-send/`stop_after` and hard-bounce denominator questions, substantive dataset/reviewer evidence, or a newly discovered predeclared identifiable nonlinear/multistep bottleneck satisfying `identifiability-preflight-spec-v1`; otherwise preserve the external-evidence-blocked state without manufacturing synthetic experiments. Residual stall limits are narrow: only the first stalled UID is typed per poll, and exception-level connection/login or non-OK SEARCH failures remain outside this per-UID taxonomy `[REPO]`.

## Gate-1 inbound arrival-provenance checkpoint (2026-12-14 UTC)

`gate1-inbound-arrival-provenance-v1` is implemented and post-commit hardened as bounded measurement infrastructure. Artifact `data/gate1_inbound_arrival_provenance_v1.json` sha256 `44fb91070ed79c1b7b092b7eb868b8396467dfa1681d531228bd274954d530fd`. Valid server-reported IMAP `INTERNALDATE` is now preserved as UTC-day `observed_at` with `reported_by_source` provenance; `known_at` remains local ingestion time aligned with the ledger validator; invalid, missing and future timestamps use distinct disclosed processing-date fallbacks; dropdir evidence honestly discloses ingestion time; sender `Date` and file mtime are not trusted. Malformed/extreme server timestamps and malformed fetch responses fail closed without silently skipping a UID through the watermark. Post-commit adversarial hardening repaired the UTC/local ingestion-date crash window, unknown-address bounce/opt-out suppression poisoning and missing/empty-Message-ID degenerate dedupe keys. Focused verification: **131 passed in 58.57s**; inbound suite **40 passed in 17.34s** `[MEASURED]`.

Live read-only dry runs are unchanged: `reply_rate` remains k=0/n=25 with zero censored rows on 2026-12-09 and n=19 with six censored rows on 2026-12-08. This lane does not resolve delivered-send/hard-bounce denominator semantics, intra-day ordering, dropdir original-arrival time or the dual meaning of `stop_after`.

**Next executable action after this checkpoint:** do not redesign stop rules or writer semantics unilaterally. Either await operator disposition of delivered-send/`stop_after` and hard-bounce denominator questions, or preserve the external-evidence-blocked state without manufacturing synthetic experiments. The per-UID stall-observability residual has since been repaired in the 2026-12-15 checkpoint above; automatic dead-lettering remains intentionally unimplemented. The previously reported full-system architecture failures were rechecked on 2026-12-14: the focused file is green (**13 passed in 20.66s**) and the historical failures are already classified as documentation/contract-index drift plus a retired-provider compatibility defect, not a current substantive architecture-contract violation `[MEASURED]`.

## Gate-1 temporal-provenance checkpoint (2026-12-14 UTC)

`gate1-temporal-provenance-repair-v1` is implemented as bounded measurement infrastructure. Artifact `data/gate1_temporal_provenance_repair_v1.json` sha256 `76adbfe8015043fd80431607d9df28c38b07e7cc08e324870178a58decfa710d`. Backdated metric closes now censor evidence rows by `known_at`; corrections apply only when visible at the cutoff; send/waitlist/operator-coded validation writers preserve available observed-time provenance with explicit fallbacks; adversarial hardening prevents pre-send reply dates, superseded-send qualification and waitlist crash-window double counting. Focused verification: **112 passed in 30.02s**, plus adjacent Gate-1 regression **80 passed in 22.29s**; full suite **4013 passed, 2 skipped in 2477.10s** `[MEASURED]`.

Live read-only dry runs: `reply_rate` remains k=0/n=25 on 2026-12-09 with zero censored rows; one day earlier the second-wave rows are hidden and n=19 with six censored rows. This does **not** validate or invalidate the preregistered delivered-send stop rule, rewrite the closed result, or disposition hard-bounce denominator semantics.

**Historical continuation state:** the post-verification metadata update was committed as `2130d10`; the inbound server-arrival lane was then predeclared as `d2b452b` and implemented as `0d1b445` and then hardened after post-commit adversarial review. Do not redesign stop rules unilaterally, do not reopen pricing/ranker endpoints, and do not treat these infrastructure repairs as architecture evidence.

## Identifiability-preflight checkpoint (2026-12-14 EAT)

`identifiability-preflight-spec-v1` is now the binding methodology gate for any future neural/latent-temporal architecture lane. Artifact `IDENTIFIABILITY_PREFLIGHT_SPEC_V1.md` sha256 `6e6248e438732f2110d083a86377bda5841747e0b2b9a11da2304c9f544a7564`. It supplies deterministic precedence and anti-loophole rules for endpoint validity, insufficient data, absent exogenous variation, endogenous assignment, futility/no-headroom, decision relevance and recoverable latent/temporal structure. It is methodology only: the retrospective desk-check is not validation, no positive lane is licensed, and positive use still requires pre-inspection thresholds plus reviewer/operator sign-off.

**Historical continuation state:** the bounded Gate-1 temporal provenance/censoring audit and the inbound-arrival lane have since been completed and hardened. Do not reopen synthetic neural endpoints or manufacture a synthetic positive merely to exercise the preflight spec.

## Autonomous architecture research state (2026-12-14 EAT)

`awi-mech-v30-randomized-instrument-probe` is measured: `RANDOMIZED_INSTRUMENT_IDENTIFIES_IRF` in narrow synthetic same-simulator estimator-consistency scope. Fixed probe timing added incremental rank 0 in every seed; independently randomized timing added rank 3 in every seed. Randomized observational impulse responses matched the paired snapshot oracle with normalized RMSE means 0.152 (flat) and 0.156 (regime), 8/8 seeds passing in both nonzero random cells. The zero-dose oracle placebo was exactly zero in all seeds among base-WAIT episodes. Artifact sha256 `6e0c5a3ac2e054d138bda71b9246c43299a8abac1f293240282539d1874e108a`; runtime 103.06s.

**Interpretation boundary:** this is not independent causal truth, passive-scan repair, decision-value evidence, real marketing evidence, production authorization or architecture qualification. The estimand is gated intent-to-treat; trailing marketing effects and post-terminal zero-flow encoding bound interpretation.

**Historical research decision:** the passive scan-repair continuation was closed and a further synthetic probe-adoption/value-of-information experiment was rejected before predeclaration on endpoint-validity grounds. The transferable lesson has been consolidated into Gate-1 infrastructure: `VentureWorkspace` supports optional closed-schema `experimental_design` metadata for randomized/nonrandomized causal experiment preregistration, UCR validates and forwards it, and the operator decision report renders it as declaration rather than execution proof. That infrastructure checkpoint has since been verified and committed; do not reopen scan repair or synthetic probe variants. Synthetic results do not count toward the frozen 500/20 evidence gate.

## Statistical-adequacy and architecture-archival checkpoint (2026-12-14 EAT)

`venture-metric-power-audit-v1` is measured: all three rate-based registered
`aean-beta` metrics fail even a coarse width-versus-threshold-span planning
screen at their registered minimum counts. Lifecycle is explicit rather than
implied: `reply_rate` is already closed at realized value 0.0, while
`problem_confirm_rate` and `pilot_optin_rate` remain approved and unclosed.
At the preregistered predictions, Wilson planning width / threshold-span pairs
are `reply_rate` 0.453/0.250 at n=10 (width-floor n=38; stricter
nearest-threshold half-width floor n=60), `problem_confirm_rate` 0.652/0.350
at n=5 (width-floor n=27; nearest floor n=89), and `pilot_optin_rate`
0.560/0.150 at n=5 (width-floor n=87; nearest floor n=196). `signup_rate` is
not assessable as a rate because no denominator is registered. Artifact
`data/venture_metric_power_audit.json` file sha256
`b206a1d85b5cb4a7f889c8d2f39999f4eb88ce8951a8e16fa3724fbf2d1f9f1f`;
deterministic payload sha256
`0c275fb9d6d6ea21b1cb9adc7eb7d99ef0d6eae567a3af0725a1a73d79f6a9d8` (the
wall-clock `generated_at_utc` is excluded) `[MEASURED]`. Live preregistrations
were not rewritten; width/span is only a coarse screening heuristic, neither
necessary nor sufficient for exact decision resolution. This is not power,
adequacy approval, evidence of effect or permission to act.

Architecture-search bookkeeping is consolidated in the same checkpoint: temporal
neural architecture search is archived for current synthetic endpoints; JEPA and
the modular router are terminal/deprioritized families; the contextual bandit is
a control rather than a candidate; the governed evidence-first operator is the
current evidence-supported operating architecture, while Candidates A/B remain
frozen conditional hypotheses. Reopening requires only the narrow predeclared
nonlinear/multistep residual trigger or licensed longitudinal evidence clearing
the gates.

This checkpoint also repairs regression integrity findings without weakening
guards: execution-fabric failure cascades now cancel dependents after the kernel
has already marked a task failed; tenant-bind tests exercise the hardened owner+
policy contract; the review-gap ledger pin is updated only after hash-validated
append-only growth; the activation cycle report separates byte-exact frozen
artifact hashes from as-of snapshots of living registries. The release-demo
blocked-close report was not reproducible in isolation, so the demo now preserves
the close reason in its log for future diagnosis rather than loosening closure
semantics.

**Denominator-dependency lane implemented in this checkpoint.** Learning
readiness now emits `metric-denominator-dependency-v1` blocks for exact selector
equality, and the operator decision report/founder cards/program status render
bounded non-authorizing warnings. Live scan `[MEASURED]`: `problem_confirm_rate`
and `pilot_optin_rate` remain `maturing` at n=0 with `feeding_evidence_count=0`,
sharing `reply_class=human` with the closed `reply_rate` numerator (selector
event count 0, result 0.0). This is not starvation, unattainability, closure,
causal proof or outreach authorization. Fixture tests verify late replies,
open upstream state, selector mismatch and superseded-correction exclusion;
focused verification is **134 passed** `[MEASURED]`.

**Full-suite regression outcome and correction of a stale frontier note.**
Full repository verification at `8485d4606667d8516cacb1fbdc1d86fa7c239b3c`
completed **3993 passed, 2 skipped, 1 failed**; no pass is claimed. The single
failure was the Windows send-state CAS race in
`tests/test_file_lock.py::test_send_state_cas_never_loses_an_update`. The repair
in this checkpoint serializes safety-cap read-modify-write under `file_lock` and
retries transient Windows sharing violations. The earlier "leading candidate"
sentence was stale: `econ-price-semantics-repair-validation-v1` and
`econ-price-repair-sensitivity-v2` are already measured, and pricing endpoints
remain closed as single-arm evidence. Do not predeclare another valuation-ranker
or pricing endpoint merely because it is cheap.

**Next executable action after this checkpoint:** commit this safety-cap repair,
rerun full repository verification, then decide whether any non-redundant lane
clears the evidence bar. Three read-only scouts found no legitimate synthetic
causal/mechanism follow-up; sensitivity-aware ranker attribution is low-value
unless a future learned candidate exists; temporal metric censoring is a real
Gate-1 measurement gap but is blocked on observed-at provenance and the dual
meaning of `stop_after`. Preserve the evidence-blocked state rather than
manufacturing synthetic experiments; external dataset/reviewer gates remain the
critical path. Do not reopen settlement-lag, ordering-endpoint, scan-repair,
synthetic probe-adoption or one-step temporal tuning lanes.

## Activation critical path (2026-12-13 UTC)

External activation preparation has now been reconciled with operator-connected
Gmail evidence. Dataset-clarification outgoing messages total four: CAUSEE/QUT
was transmitted twice (a duplicate that must not be repeated), PSED/ICPSR once,
and one combined World Bank request covered Kenya and Togo while seeking separate
permission determinations. All six independent reviewer invitations were also
transmitted. Total outgoing messages: 10; unique intended communications: 9.
ICPSR acknowledged ticket `USERS-34416` (Gmail message ID `1a26e30af10c048d`) —
an acknowledgment only, not licensing approval, neural-training permission or
institutional sponsorship. Complete sent/reply copies are not yet locally archived.
No substantive written licensing permission, reviewer acceptance, conflict
disclosure or independent review decision is verified.

The executable-research decision remains **no new neural training is
scientifically justified or authorized**. No neural training ran; no real evidence
collection is active; qualification is unchanged at `NO_QUALIFIED_ARCHITECTURE`
with 0 verified decisions / 0 ventures. Cycle state is
**`BLOCKED_EXTERNAL_EVIDENCE_AND_AUTHORIZATION`**. The hash-checked cycle report is
`RESEARCH_CYCLE_2026-12-12_NEURAL_ACTIVATION.json`; the resource report is
`RESOURCE_REPORT_2026-12-12_NEURAL_ACTIVATION.json`.

**Next highest-value action:** preserve/supply complete Gmail sent copies and
replies in the private evidence directory; do not send further CAUSEE duplicates
or reviewer resends; await substantive written licensing/neural-training
permissions and written reviewer acceptances/independence/conflict disclosures.
Then complete independent review of
`AMD-2026-12-11-evidence-separated-nondecision-research` and independent
security/ethics/methodology review of the prospective system. Do not start neural
training on unresolved-license data. If those external gates remain unresolved,
the correct program state is evidence/authorization blocked rather than manufactured
synthetic experimentation.

## Loop status

- **Mechanism-detection arc (`awi-mech-v6`–`v24`, 19 experiments):
  CLOSED.** Every named regime classifies correctly through
  `classify_delivery` (`awi/pipeline.py`): stationary, jitter,
  conditional, latent-lane, step/ramp drift, leaky — all pairwise
  compounds and the 3-way non-separated compound. Cross-ontology
  transfer is measured and bounded (`v23`/`v24`): channel-quality-
  gated; per-order attribution needs more completeness than
  per-month identity scoring; each ontology keeps its detector.
- **Detection decision-value arc (`awi-dec-v1`–`v8`):
  MEASURED — transforms solved in all 3 ontologies.**
  Warehouse: +67.8/ep pooled, 24/24, HISTORY_CHEAP. Economy:
  +0.913 weak; transform search v4-v8 closed with the triple
  rule (promote+half+horizon-clip) — the only all-positive
  engagement rule; residual gap = (D,horizon)-coupled reserve
  fraction. Funnel (env/funnel.py, new): pacing beats reactive
  bullwhip +80 pooled; drop20 -228 = cash-exhaustion death at
  inflated spend; transform oracle = flag-gated detect+exploit
  (selection headroom 0). Program lesson [MEASURED]: detection
  transfers across ontologies; decision transforms do NOT —
  each ontology needs its own. The floor for any neural arm at
  re-entry is now fully specified at decision level.
- **E1–E4 queue**: all `[MEASURED]`; canonical verdict NO-ADVANCE
  (rules+VoI is operating policy).
- **Neural line**: SUSPENDED (OUTCOME C governance); re-entry needs
  >=500 real decisions — operator-gated.
- **Gate-0**: exit criteria met at code level (verified 2026-12-10,
  79/79 boundary tests green).
- **`houzz_negative_review_unanswered_rate`: STOP RULE MET
  2026-12-10** — 21 negatives coded (>=20), 15 unanswered = **0.714
  vs pred 0.55** (+0.164). Metro-stratified: small metros ~85%,
  Dallas ~25% — the gap is engagement-conditional, not platform-
  universal. Outcomes `9445f8e4`/`63162795`/`18f0afad`; formal close
  needs operator `result` on `3cf7d21d2e33bf74`.
- **`small_metro_unanswered_lift` `cf3bd3e2ddd3f758` queued** (pred
  0.70, >=10 negs/stratum or 8 metros): predeclared forward test of
  the stratification; agent-executable under read-only fetches ONCE
  the operator reviews it (lifecycle needs prior approval).

## Frontier state (2026-12-11)

Family 5 (regime threshold) opened and DETECTION is measured;
its decision-value channel is the live autonomous edge:

- **awi-mech-v25 [MEASURED] THRESHOLD_DETECTABLE** — reputation
  cliff (demand mu flips when hidden installed base crosses K)
  detected by `awi/funnel_scan.scan_demand_break`: pooled
  two-segment existence + PAIRED per-episode vote between
  customers-axis and week-axis breaks. 4/4 threshold cells
  promote on 3/3 seeds (incl. weak +50% jump); 6/6 week-step
  confounds classify time_step; 0 control false promotes.
  Transferable lesson: per-episode free-fit dispersion is too
  noisy for axis attribution — pooled-candidate voting works
  (same cross-episode argument as lag-drift segments scan).
  Probe requirement: per-episode constant spend rate.
- Family 1 (conservation lag): fully closed (awi-dec-v1..v10;
  CLASS_LABELS_LOAD_BEARING ratio 0.14).
- **awi-dec-v11 [MEASURED] SUPPORTED + AXIS_ATTRIBUTION_FREE** —
  threshold anticipation pays +48.6/ep pooled (4/4 cells,
  control 0), but misattribution is FREE under the paced regime:
  paced ordering saturates the demand cap -> customers ~
  mu_lo*week -> the policy itself re-couples the axes, so (a)
  the paired vote loses its evidence (aware misclassified
  'threshold' on 6/6 step seeds) and (b) a customers-axis K_hat
  is a correct week proxy — naive times the overbook for free.
  **Detection quality is policy-dependent** — a detector
  validated on probe records degenerates under deployment.
- **awi-dec-v12 [MEASURED] SUPPORTED + AXIS_ATTRIBUTION_FREE
  (second time)** — exposure-axis threshold (agent-controlled
  crossing) still can't make attribution bind: paced spend
  re-couples exposure ~ rate*week ~ customers. Naive's harm is
  DIFFUSE break position, not wrong axis; aware's misattributed
  time_step anticipation (modal crossing week) is a TIGHTER
  clock. Wrong-axis/right-time > right-axis/wrong-time.
- Threshold-class synthesis (v11+v12): break existence+timing
  IS the decision value; axis attribution is forgiven when all
  monotone state variables tick together. Detector policy-
  dependence is the standing bound (probe-validated !=
  deployment-validated).
- **awi-dec-v13 [MEASURED] SUPPORTED, pooled +138.8/ep** —
  REVERSIBLE regime (decayed ad-stock threshold, hidden decay).
  `scan_adstock_threshold` recovers exact decay on a grid
  (0.9->0.9, 0.85->0.85) and refuses the week-step confound.
  The maintenance transform decomposed itself during iteration:
  unbounded entry push DIED (solvency recurrence — bled ~400
  cash week 1), pure sustain lost easy regimes (early crossing
  was the value), final transform = max(est, 1.2*r*) +
  cash-fraction-bounded push + detector-level PROFITABILITY
  GATE (the scan's own segment means decide WHETHER to sustain —
  first transform with internal economics). Unprofitable cell
  gated to +0.0, confound +0.0, control 0.0, 0 deaths.
- Exploration rent measured: paced spend re-coupled ALL axes so
  the detector honestly deferred everywhere (all-zero deltas
  first iteration) — v13 needed a shared seeded per-episode
  spend multiplier (0.5-2.5x, identical sequence across arms for
  fair pairing) to restore identifiability. Spend diversity is
  the rent the detector charges.
- **awi-dec-v14 [MEASURED] BAND_VALUE_NOT_SUPPORTED, pooled
  -124.9** — hysteresis band (enter K_up, exit K_dn): a
  STRUCTURAL negative. The cheap-hold edge can't bind when
  serving spend >= sustain rate (order=mu_hi holds A>>K_dn
  free); the only binding geometry (K_dn*(1-d)>mu_hi) is
  undetectable (regime never entered, flat 3/3); the band edge
  is observable ONLY by lapsing — monotone-ramp spend produces
  ZERO exits, and a deliberate descent costs more than the edge
  saves, scaling with band DEPTH (b80 -235 vs b40 -139). The
  predicted single-K band-trap did NOT materialize (pooled break
  lands ~K_up, band traversed too fast). Detector: entry/exit
  medians invert under wrong d_hat -> guard to break_at.
- Threshold class FULLY closed: permanent (v11/v12), reversible
  (v13), hysteresis (v14). Honest negatives count — the class's
  last named remainder measured to a structural bound.
- **awi-mech-v26 + awi-dec-v15 [MEASURED] SEASON_DETECTABLE +
  SUPPORTED +292.4/ep** — THIRD fingerprint class (periodic
  demand): quadrature sinusoid fit, exact P recovery
  (8/8/12/16), amp ~2%, aperiodic confounds (steps+threshold
  ramp) all reject; NO spend multipliers needed (demand
  exogenous — week IS the causal axis; the policy-dependence
  bound does not apply). Transform = forecast-ahead ordering
  (order for demand at arrival t+D): +181..+545/ep amplitude-
  scaled, controls exactly 0, 0 deaths — largest single-protocol
  delta in the program. Phase anticipation is a THIRD distinct
  transform channel.
- **awi-dec-v16 [MEASURED] COMPOSED_SUPPORTED +237.3/ep** — the
  composed mechanism-aware arm (all four scans, dispatch by
  precedence season>adstock>threshold>lag>baseline). 3/3 scored
  cells positive (season +623, adstock +530, threshold +24 via
  misattributed-but-forgiven time_step dispatch), zero
  misattribution harm, control 0. Two composition-level findings:
  (a) anticipation must be sized to the FORECAST demand level
  (`mu_hi_hat`), not a multiplier — `2x est` measured -62/ep on
  the step confound, forecast-sized turned it +9.6; (b) a
  runner-up-axis adoption hedge (customers clock under a
  time_step dispatch) costs nothing and covers the axis call.
  Two families are zero-delta BY CONSTRUCTION: lag (paced
  transform = paced baseline) and adstock cells where serving
  sustains the regime (v14 bound) — design, not failure.
- **awi-mech-v28 [MEASURED] ENDOGENOUS_MISATTRIBUTION** — the
  confounded-channel tier (economy): demand<-revenue is moved
  by the agent's own price/spend actions, so control_flat
  promotes 'adstock' 2/3 (the agent's own causal footprint) and
  price confounds promote as mechanisms; exogenous regime step
  partially survives (time_step 2/3), the demand_shock sinusoid
  never surfaces (0/3). Transfer taxonomy closed: free-rename /
  channel-gated / confounded — the arm would learn its own
  actions on confounded channels.
- **awi-dec-v17 [MEASURED] COMPOSED_TRANSFER_SUPPORTED
  +48.4/ep** — the DISPATCHER transfers to warehouse: detected
  params re-parameterize an ontology-native base-stock policy
  through the same precedence (4/4 mech cells). Two measured
  transform failures fixed: point-forecast -> horizon integral;
  pooled level -> episode-local (per-episode demand_mu draws).
  Grace: L set before dispatch -> lag correction rides any
  family label. Detect->decide->compose->transfer now fully
  measured in TWO ontologies.
- **awi-mech-v27 [MEASURED] TRANSFER_DETECTABLE** — the
  season/threshold families transfer to the warehouse ontology
  via a pure field-rename adapter (awi/warehouse_scan); the
  v23/v24 channel-quality gate does NOT bind them — week+demand
  for season, one monotone cumulative per axis for break3. Axis
  attribution goes finer (exposure, not generic threshold) on
  the orders-axis cell; an exposure threshold is the d->1
  adstock limit (adstock promotes 2/3 — mechanistically right).
  Confounds + control clean.
- Three fingerprint families now fully closed AND COMPOSED
  (lag v1-v10; threshold mech-v25 + dec-v11..v14; season
  v26+v15; composition dec-v16), and detector transfer is
  measured across ontologies for all three families (v23/v24
  lag; v27 season+threshold). Remaining named candidates:
  none — further classes (competition, censored demand,
  cross-coupled stocks) or warehouse decision-transform
  transfer (v1-v8 already measured transforms as
  ontology-specific) would be new predeclarations at
  diminishing returns.
- Families 2/3/4: still declined at compose.
- Neural line: SUSPENDED (>=500 real decisions — operator-gated).
- Venture metrics/proposals: all operator-held (see
  OPERATOR_INBOX.md).


## 2026-12-11 input-integrity research-swarm update

The terminus double pass correctly said integrity-gate decision utility
was assumption-dominated, but it left one methodological loophole in
the *detector evidence*: `channel_gate.json` had only aggregate JEPA
rates, no simple-control baselines, and same-clean thresholds. The
research-swarm cycle predeclared and measured two bounded controls
experiments on branch `devin/research-swarm-jepa-controls`:

- `jepa-channel-controls-v1` [MEASURED] SIMPLE_CONTROL_SUFFICES_SCREEN
  — schema+KNN beat frozen aggregate JEPA small-corruption detection
  in 3/3 configs under the legacy matched methodology.
- `jepa-channel-controls-v2` [MEASURED] INCONCLUSIVE_SCREEN — paired,
  split-calibrated measurement found union detection much higher
  (0.8031/0.8864/0.6306 vs JEPA 0.1742/0.2576/0.2793), but union clean
  FP worse in aggregate/tom and better in citizens. Frozen rule: 0/3
  JEPA support, 1/3 simple-control sufficiency. Oracle-matched
  non-deployable diagnosis isolated detection power: JEPA only
  0.1288/0.1288/0.1171 vs KNN 0.2954/0.3636/0.5856.

Consequence: JEPA channel consistency is NOT retained as residual
input-integrity machinery. This does not make schema+KNN a deployable
gate (aggregate/tom calibration instability is real), and utility still
needs a corruption/false-positive cost model. Re-open only with that
cost model plus paired detection-power and calibration advantage. The
first v2 attempt terminated silently after entering training under
memory pressure; the second completed in 162.957s script runtime.
Evidence: `data/jepa_channel_controls.json`,
`data/jepa_channel_paired.json`,
`NEURAL_ARCHITECTURE_RESEARCH/SWARM_TASK_REGISTRY.json`.

## 2026-12-11 critical-path recovery update

The continuation cycle recovered the checkpoint at `81303d7` and executed
the highest-value bounded work that did not require bypassing the
500-real-decision gate:

- **Resource governance [MEASURED/REPO]**: `ops/research_resources.py`,
  `scripts/resource_preflight.py`, atomic checkpoint writes and a local
  memory-heavy-work lock now support bounded resumable experiments.
- **Input-integrity cost surface [MEASURED]**:
  `data/input_integrity_cost_surface.json` is a conditional decision surface,
  not a deployment choice. It identifies dominated detectors and cost-dependent
  break-even regions, but no real corruption prevalence or cost preferences
  exist, so no threshold may be selected autonomously.
- **Real-world evidence registry [MEASURED/REPO]**:
  `NEURAL_ARCHITECTURE_RESEARCH/REAL_WORLD_EVIDENCE_REGISTRY.json` validates 11
  candidate sources. `any_source_currently_counts` is **false**; CAUSEE and
  PSED remain strongest candidates but require access/license/privacy/schema
  review. No public source currently counts toward the 500-decision/20-venture
  neural re-entry gate.
- **Ordering SSM draft [NOT EVIDENCE]**: `ranker-ssm-ordering-v1` was
  abandoned before evidence because it would have re-measured the saturated
  myopic ordering endpoint. Do not resurrect or analyze its smoke/partial rows.
- **Hidden-lag dynamics diagnostic [MEASURED]**:
  `ssm-dynamics-hidden-lag-v1` tested the first non-ordering sequence-memory
  bottleneck. At primary scale 8, exact next-bin cash miss was persistence
  0.2903, ridge 0.5188, MLP 0.7124, GRU 0.6935, SSM 0.7312. Verdict
  `SEQUENCE_MEMORY_NOT_SUPPORTED_SCREEN`; SSM was cheaper and stable but not
  accuracy-competitive. This is a small-sample synthetic negative, not proof
  that larger sequence models cannot learn economic dynamics.
- **Critical path after the diagnostic**: no further autonomous state-space or
  sequence-memory tuning is justified on this endpoint. Highest-value next
  actions are operator-dependent: access/license/privacy/schema review of a
  real decision-outcome source, prospective evidence collection, or a declared
  input-integrity cost model.

The formal neural line remains SUSPENDED for qualification. Exploratory
synthetic diagnostics are permitted only when they attack a bottleneck other
than ordering and are predeclared; they cannot establish real-world economic
intelligence. Program qualification remains `NO_QUALIFIED_ARCHITECTURE`.

## 2026-12-11 real-world evidence deep-audit update

The continuation cycle moved the critical path from metadata speculation to
measured schema reality without weakening the frozen gate:

- **CAUSEE public CSV [MEASURED]** — direct public file acquired locally for
  read-only aggregate audit only: 1,998 rows, 2,728 columns, 1,998 unique IDs,
  sha256 `0bd6a0c2bcfc32a1426d7d7e840d3491c2ab628cc8e887a9b3b0de37fa528446`.
  The raw microdata file is gitignored and not redistributed.
- **CAUSEE linkage upper bound [MEASURED]** — 731 nascent-filter ventures have
  at least one valid timed activity; 11,054 unique venture/action instances are
  timed; 7,980 have at least one later numeric sales/profit/loss outcome under
  conservative interval ordering; 479 ventures have at least one timed activity
  plus later numeric outcome. 19,886 certainly ordered action/outcome pairs are
  **not a sample count**. Activities are not decisions: decision timestamps,
  alternatives, motivations and causal relationships are not inferred.
- **Gate count [MEASURED]** — verified eligible decisions **0**, verified
  eligible ventures **0**. License, privacy, schema, overlap and independent
  review remain unresolved; PSED/World Bank microdata are not acquired.
- **Methodology [MEASURED]** — hidden-lag identifiability audit verdict
  `PASS_WITH_WARNINGS`. Controlled continuous observations support structural
  lag identifiability (5/6 correct controlled episodes), but exact-bin
  discretization, persistence dominance and very few independent episodes make
  the original endpoint weak. `SEQUENCE_MEMORY_NOT_SUPPORTED_SCREEN` remains
  preserved bounded negative evidence; no tuning reopened.
- **Infrastructure [REPO/MEASURED]** — streaming decision-corpus validator,
  exact field mapping, access/license matrix, prospective protocol/interface,
  bottleneck-first candidate registry and resource report now exist. They are
  coordination/methodology artifacts, not evidence of a superior architecture.

Highest-value next actions are unchanged but sharper: operator/legal review of
CAUSEE/PSED/World Bank access and decision-time semantics, or approval of the
prospective evidence protocol. A continuous cash-flow-residual endpoint may be
predeclared as exploratory methodology only; do not train it merely to show
activity. Program qualification remains `NO_QUALIFIED_ARCHITECTURE`.

## 2026-12-11 evidence-separated acceleration update

The current cycle separated the learning problem instead of selecting another
architecture by novelty:

- **Evidence-separated architecture [REPO]** —
  `EVIDENCE_SEPARATED_ARCHITECTURE.json` and
  `LEARNING_PROGRAM_DEPENDENCY_MATRIX.json` define eight learning programs.
  Observational representation, probabilistic world modeling and temporal
  forecasting do **not** require the frozen decision corpus as input, but they
  cannot establish decision authority or qualification. Decision intelligence
  and autonomous policy learning remain hard-gated behind 0 verified decisions /
  0 ventures and independent qualification. A proposed non-decision research
  amendment is explicit and **inactive**.
- **Access package [REPO]** — `DATASET_ACCESS_CLARIFICATION_PACKAGE.json`
  contains exact operator-ready CAUSEE/PSED/World Bank clarification requests
  and access actions. Nothing was sent, no account was created, no terms were
  accepted.
- **Expanded alternatives [REPO]** — `ALTERNATIVE_DECISION_EVIDENCE_REGISTRY.json`
  assesses process logs, intervention studies, operational records and internal
  venture ledgers. Every entry remains at zero verified eligible decisions; BPI
  process logs may support sequence/process modeling but are not automatically
  venture-operator decision evidence.
- **Prospective backend [MEASURED/REPO]** —
  `ops/prospective_evidence_system.py` implements synthetic-fixture-only,
  hash-chained validation workspaces. It validates consent/enrollment/decision/
  outcome/review/withdrawal events and refuses real participant records before
  approvals. It is infrastructure, not activated evidence collection.
- **Candidate specifications [REPO]** — five competing neural/hybrid candidates
  are specified in `NEURAL_CANDIDATE_ARCHITECTURE_SPECS.json` as hypotheses only.
  None is implemented or trained. JEPA input-integrity and hidden-lag sequence
  negatives remain preserved.
- **Compatibility repair [MEASURED]** — the learning rehearsal no longer depends
  on mutable live ledger state; it uses immutable pre-close fixtures and regression
  coverage against later operator evidence. This repairs test infrastructure only.
- **Execution infrastructure [REPO]** — only one Devin session is available;
  cloudflare/dockerhub MCP names are visible but tool discovery failed and neither
  establishes authorized compute. Logical worker assignments remain sequential.

Highest-value next action: the operator must choose the licensing/amendment/
prospective-review path in `docs/OPERATOR_INBOX.md`. If the non-decision amendment
is approved and a source is license-cleared, predeclare a leakage-controlled
observational representation or forecasting evaluation before any training.
Program qualification remains `NO_QUALIFIED_ARCHITECTURE`; verified eligible
counts remain **0 decisions / 0 ventures**.

## If you are a fresh agent resuming this loop

1. Read `OPERATOR_INBOX.md` top-to-bottom — the live frontier is
   there, not in this file.
2. `PYTHONPATH=. python scripts/program_status.py` for live gate
   states; `pending_items` in `data/kernel-beta.sqlite` for grants.
3. Do NOT reopen measured experiments. The manifest's `status`
   field is authoritative; `data/awi_mech_v*.json` are the raw
   artifacts.
4. Governance: predeclare in `RESEARCH_DECISION_LOG.jsonl` +
   `EXPERIMENT_MANIFEST.json` BEFORE results; commit predeclarations
   separately; `--smoke` then full run; **path-scoped `git commit --
   <files>`** (a parallel operator session keeps WIP staged);
   `data/*.json` is gitignored.
5. Env-seeding gotcha fixed at `3553124`: `WarehouseConfig(seed=None)`
   is unseeded — `collect_warehouse_records` seeds the env rng from
   the collection seed. Any new probe must go through that collector
   or replicate the seeding.

## Open flags

- RESOLVED 2026-12-10: `ops/kernel.py:1024` `actor=agent_id`
  restored — the branch had threaded it; the merge took master's
  older call. Re-pinned, ADR-010 amended, 92/92 commercial tests
  green.
- `batch_tx`/`_tx_depth` is absent from this lineage — if it merges
  in later it needs its own re-pin review (ADR-010 covers only
  `620205b`).
- Constitution reconciled 2026-12-10 (`e40032e`): ADR-010 written,
  8 drifted pins reviewed + re-pinned, `validate_contract` valid.

## Operator-gated (no autonomous path — verified 2026-12-10)

| item | state |
|---|---|
| mail_poll | #36 executed Dec-10 (noreply quarantined; no replies/bounces). **#37 queued** for the Dec-11/12 horizon — transient-retry sends resolve ≤46h there; approve in cockpit |
| houzz metric | STOP RULE MET 0.714; close = `result` on `3cf7d21d2e33bf74` |
| small_metro_lift | draft `cf3bd3e2ddd3f758` awaiting `review --approve`; agent runs scan batch after approval |
| reply_rate | CLOSED 0/25 falsification (result `132fa327828553a3`) |
| problem_confirm / pilot_optin / signup | n=0, mature Dec-22/31 only if a conversation happens |
| review-gap coding | operator desktop coding (their metro, their eyes); bridge verified `ok:true` dry-run |
| E-1 sibling reviews | 2 commands, unblocks 3 metrics |
| Gate-A intake | 46 operator facts, `/gate-a/intake` |
| reviewers | independent + Kenyan DP professional needed |
| venture economics | `record_operator_time.py` needs operator minutes |
| corpus re-review | `corpus_review_refresh.py --attest` after operator reads the file |

## Next autonomous candidates (if a fresh cycle finds them still open)

- **`cf3bd3e2` forward batch** (after operator review): scan fresh
  metros split small/large, code ≤3-star review objects. Method:
  review objects are `"<id>":{...}` id-keyed (the `reviews:[` array
  is IDs not objects); extract each object's own span and check
  `comments` — absent = UNANSWERED. Fetch via
  `research_adapter.py --dir data/ventures houzz-scan`; dedupe
  flagged profiles already coded (ledger `flagged_profiles` claims).
- `awi-mech-v29` (self-knowledge deconfounding) MEASURED
  2026-12-11: PARTIAL_DECONFOUNDED. Delta(customers) flow +
  action-mask removes transient endogeneity (control/probe cells
  clean 2/3) but persistent repricing survives 2/3 — a state
  change is not maskable; residual promotes cluster on the
  exposure axis (instrument channel not de-confounded).
  The repair bound is now itself measured.
- `awi-dec-v18` (decision value on confounded ontology)
  MEASURED 2026-12-11: MISATTRIBUTION_HARM — aware arm loses
  -0.55 to a detection-free null tilt on the flat cell; the
  +0.07 attribution margin on the mech cell cannot pay the
  false-dispatch tax. Mechanism-aware < detection-free on
  the confounded channel.
- The program is COMPLETE: 3 fingerprint families x 3
  ontologies x detection/decision/composition all measured,
  including the confounded-tier bound AND its decision
  half. Nothing named remains autonomous — the queue is
  operator-held (neural re-entry, cf3bd3e2 review, houzz
  close, venture desk, disk cleanup).
- **Verified-terminus double pass (2026-12-11)**: (a)
  six-lane sequential census (candidates/endpoints/
  gating/literature/HF/outcome-side) — every cell
  measured, bound-covered, or operator-gated; two lanes
  declined explicitly (integrity-gate decision utility =
  assumption-dominated; citizen-conditioned head =
  bound-covered capacity variation). (b) COORDINATED
  swarm pass through ops.orchestrate
  (swarm-hypothesis-scan-v1, 6 attributed branches):
  36 coverage cells enumerated, 0 new falsifiable
  surface. Instrument: scripts/swarm_hypothesis_scan.py
  (idempotent — excludes own artifact), 4 tests green.
  Artifact: data/swarm_hypothesis_scan.json.
## Post-report simulator-validity checkpoint (2026-12-13 late) `[MEASURED]`

`econ-price-semantics-repair-validation-v1` is measured. Formal verdict: `REPAIR_MECHANISM_FAILED` because the auxiliary legacy-no-downward-moves assumption was false; exact legacy replication max diff was 0.0. Secondary readout strongly supports the core price-endpoint artifact hypothesis: ratio-only and churn-only separately attenuate repeated hikes, and shifted-ToM h72 moderate-hike excess falls from +43.735 legacy to -3.510 full repair. Do not relabel v1 as a clean validation. Next scientific step, if this lane continues: predeclare a corrected v2 gate that treats legacy downward moves as possible, counts only cells with positive legacy hike excess, and separates moderate adaptive pricing from extreme open-loop monthly price moves.

## Price-sensitivity v2 closure (2026-12-13 late) `[MEASURED]`

`econ-price-repair-sensitivity-v2` is measured: `PRICE_ENDPOINT_SEMANTICS_SENSITIVE`, exact legacy overlap max diff 0.0. Positive repeated-moderate-hike excesses became negative under ratio-only, churn-only and full repair. One-shot controls show ordering itself is semantics-dependent; repaired arms are sensitivity bounds, not validated economics. Do not run further valuation-ranker probes as evidence of economic intelligence until ranker evaluation is redesigned around declared sensitivity bounds. Next frontier action: synthesize architecture lanes and select a non-redundant mechanism-isolation or decision-valid experiment; do not open another pricing endpoint merely because it is cheap.

## Architecture-drift hygiene correction (2026-12-13 late) `[MEASURED]`

The final 10-hour report listed four `tests/test_full_system_architecture.py` failures as unresolved. That statement is now corrected: the failure cluster had already been traced to documentation/contract-index drift plus a stray zero-byte retired Qwen file in earlier work, and the current verifier is green. Focused rerun at post-price-sensitivity HEAD: **13 passed in 7.89s**. No substantive architecture contract violation is currently indicated by this test file.

## Post-price ranker sensitivity audit selected (2026-12-13 late) `[PREDECLARED]`

Three scout lanes were synthesized. The continual-learning forgetting probe is rejected for now because there is no stable decision-valid learned baseline worth preserving. Constructor residuals remain useful (especially a deterministic `(D,horizon)` settle-lag reserve-transform sweep and whale-churn hedging), but they primarily strengthen the structured-constructor baseline. The highest-information non-redundant architecture question is the residual of Q-VALIDITY-001: whether the frozen `trt_w06_defer` shifted-ToM survival edge survives the declared full price/churn sensitivity bound.

`ranker-price-semantics-sensitivity-v1` is therefore predeclared and implemented as an eval-only audit. It reuses exact legacy cells from `ranker-tom-response-ablation-v1` only after hash/protocol validation, measures full-repair semantics with fresh paired rules, and classifies robust/sensitive/mixed under frozen thresholds. It is not a valuation-ranker promotion probe and cannot support independent qualification. A full run is in progress. If the edge is sensitive, close this ranker evidence further and move to constructor residual work. If robust, interpret only as narrow strategic adaptation inside the sensitivity family and inspect behavior before any further architecture investment.

## Ranker sensitivity closure and next constructor residual (2026-12-13 late) `[MEASURED]`

`ranker-price-semantics-sensitivity-v1` is measured: `RANKER_EDGE_SEMANTICS_SENSITIVE`, artifact sha256 `11853e22c27255a142bb86385a727b8d600b2acce74f228f0bac0d08f291dadf`. The frozen `trt_w06_defer` survival delta moved from +0.3889 under exact legacy semantics to -0.1389 under full repair (CI -0.2938..+0.0160), with negative return gap and worse cash-negative tail. Full repair remains a sensitivity bound, not validated economics. Do not run further valuation-ranker probes on any single simulator-semantics arm and do not retrain merely to chase this repaired bound.

Highest-value next autonomous experiment: predeclare a deterministic `(D,horizon)` settle-lag reserve-transform sweep with a frozen grid and held-out seeds, as recommended by the mechanism-constructor scout. This is cheap, closes the last known negative cell in the detect-to-decide chain, and sharpens the structured baseline any future neural candidate must beat. Whale-churn hedging is the next family-level decision surface after that. The continual-learning forgetting probe remains deprioritized because no stable decision-valid learned baseline exists to preserve.

## Reserve-transform held-out closure and whale-hedging frontier (2026-12-13 late) `[MEASURED]`

`awi-dec-v19-reserve-transform-sweep` is measured: `TRADE_OFF_REAL_HELDOUT`, artifact sha256 `75a84ac791c14b9ff81cad0edab9a6bf2311c51909fb730b3a5b7a09ab9d6c1f`. Development-selected `f1_none` did not transfer to disjoint held-out seeds; no frozen-grid arm passed. Detection was exact and control drift zero, so same-seed reserve-transform gains are demoted to seed-local evidence. Do not tune another reserve grid post hoc.

Highest-value next autonomous experiment: predeclare a whale-churn hedging decision probe. The scientific question is sharper than forecasting: whale timing is ex-ante noise, but a `w_hat`-informed reserve or segment-diversification tilt may still reduce named whale-churn deaths under paired RNG. This tests prediction-versus-robust-control value without re-opening closed detection endpoints.

## Whale-hedging bounded negative and next causal-identifiability lane (2026-12-14) `[MEASURED]`

`awi-dec-v20-whale-hedging-probe` is measured: formal `INCONCLUSIVE`, artifact sha256 `870f45f822ab01ea1a0682de4e6d64ee711bfc0bc2bebab379d5f7a4ff5fa4d7`. Detection and controls were clean, but oracle/null/detected hedges produced no whale-death reduction and no positive reward gate; oracle benefit is bounded above by about +0.003/ep. Do not strengthen or grid-search the whale reserve post hoc.

Highest-value next scientific lane: design and predeclare a small exogenous-instrument identifiability probe. The question is whether agent-independent exogenous variation can deconfound demand-mechanism detection where self-knowledge masking leaves the instrument channel autocorrelated. Before implementation, inspect v28/v29/v18 and define exactly what exogenous variation is legitimately independent of the founder. In parallel, investigate the four `tests/test_full_system_architecture.py` failures because they remain an explicit repository scientific weakness.
