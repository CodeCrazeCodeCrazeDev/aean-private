# AEAN EconCausal admissibility and hypothesis record v1

Date: 2026-12-28
Status: SOURCE-VERIFIED CANDIDATE; NOT ACQUIRED, NOT EXECUTED, NOT TRAINED, NOT QUALIFIED.

## Identity and isolation

- Repository: CodeCrazeCodeCrazeDev/aean-private (repository ID 1454963945).
- Verified master SHA: d13c1b5b4ac60c2d3623ada91315e3b1f3a19e0b (fetch_commit("master")).
- New isolated branch: research/swarm-aean/worker-20261228-econcausal-admissibility, created from that exact SHA after a branch collision search returned zero matches.
- Existing research branches and the stable handoff were read only before this artifact. The stable handoff will be updated separately using its fetched blob SHA.
- Frozen NAD delivery gate remains 7eb4f715cfc493c440e3517c700758004dce0e37. No change to its training pause or qualification rules.

## Critical-path recovery

- Stable handoff at research/swarm-aean/handoff-v1/research/fnl_handoff/LATEST.json was fetched; blob SHA before this run: fa27a465789f2a0ff80db4b6cf8bc8e7a44539bd.
- Its latest checkpoint is 2026-12-27 and records ARC-0046 raw results, frozen contract, split/seed provenance, frozen GRU identity and baseline convergence warnings as unavailable.
- One targeted ARC-0046 search this run ("ARC-0046 awi_mech_v5") returned zero files. No result was reconstructed from summaries.
- Devin branch head recorded in handoff is 7777d80a638eb7f96baa5e883c679a8287d18dac; the required NEXT_ACTION.md and IDENTIFIABILITY_PREFLIGHT_SPEC_V1.md were recorded 404. No positive preflight or training authorization inferred.
- Therefore no GRU/ridge/reservoir/MLP adjudication or model training was attempted.

## Primary paper and benchmark source inspected

Donggyu Lee, Hyeok Yun, Meeyoung Cha, Sungwon Park, Sangyoon Park, Jihee Kim, "EconCausal: A Context-Aware Economic Reasoning Benchmark for Large Language Models," arXiv:2510.07231. First public posting: 2025-10-08. The project site identifies an October 2026 manuscript snapshot, generated 2026-10-13, and explicitly distinguishes it from the earlier public preprint. Links:
- arXiv: https://arxiv.org/abs/2510.07231
- project/version notes: https://econai.kaist.ac.kr/econcausal/
- benchmark source repository: https://github.com/econaikaist/econcausal-benchmark
- mirrored dataset card and license details: https://huggingface.co/datasets/qwqw3535/econcausal-benchmark

Inspection level: abstract, project page, repository overview and dataset-card metadata only; no PDF/full-paper inspection or code execution. The 2026 manuscript page describes the snapshot as an anonymized manuscript for review; no accepted venue or peer-review status for that version was established. The earlier arXiv preprint is not itself proof of peer review.

Exact reported benchmark scope: 10,490 context-annotated causal triplets from 2,595 empirical studies; four labels (positive, negative, nonsignificant/none, mixed); tasks include causal sign prediction, context-dependent sign revision and robustness to misleading source-sign information. The project page reports pronounced degradation on context-sign reversal and poor recognition of nonsignificant effects. These are author-reported benchmark results, not independently replicated here.

Important version discrepancy: the October 2026 project/Hugging Face snapshot describes Task 2 as 415 pairs and Task 3 as 1,245 variants; the GitHub overview search result still describes an earlier 284-instance/852-variant Task 2/3 version. Do not mix files, counts, prompts or results across versions. Pin one exact snapshot and verify manifest hashes before any future evaluation.

## License and admissibility

- Dataset: CC BY-NC 4.0 according to the current dataset card. Non-commercial use only; attribution and license conditions apply. This is not a commercial-training license.
- Companion evaluator: dataset card identifies MIT for the software archive; verify the exact LICENSE_SOFTWARE.txt at the pinned snapshot before copying or modifying code.
- Underlying source papers remain third-party intellectual property; the dataset card expressly notes this. Dataset licensing does not grant rights to redistribute source papers or imply permission to use restricted underlying materials.
- Decision: potentially admissible for a strictly non-commercial research-only evaluation after exact-version/hash and source provenance checks, but not authorized for training under AEAN's current pause. Not admissible as a commercial dataset without a separate grant.
- No dataset files were downloaded or copied. No credentials or restricted content were accessed.

## AEAN relevance and limits

This benchmark is a useful context-conditioned causal-reasoning diagnostic, but it is not an economic world-model benchmark. It primarily evaluates text-based sign judgments from study context. It does not establish:
- temporal state estimation or sequential prediction;
- intervention effects under an identified structural model;
- causal mechanism discovery from raw observations;
- counterfactual outcome validity;
- stakeholder strategic response or equilibrium;
- resource-allocation regret, planning quality or realized economic outcomes.

Consequently, do not use its accuracy as a proxy for AEAN economic competence or as evidence that a learned simulator is identified.

## Falsifiable hypothesis H-EC-CTX-01

A context-aware AEAN decision interface should represent institutional/market context and source-study identification metadata explicitly, and should abstain when a requested cross-context causal sign is unsupported. It should not blindly transfer the sign from a source context.

Proposed future evaluation (requires training/benchmark authorization and a frozen runner):
1. Pin the October 2026 dataset snapshot, task definitions and manifest; reconcile the earlier GitHub overview mismatch.
2. Use paper/source-grouped splits to prevent leakage between triplets derived from the same study. Keep paired Task 2/3 variants within one partition.
3. Compare identical observable inputs across: majority/label-prior baseline; transparent keyword/rule baseline; regularized linear text baseline; pooled ERM; context-conditioned model; and abstention/calibration control.
4. Report macro-F1, balanced accuracy, per-label recall, sign-reversal accuracy, misleading-sign robustness, abstention coverage/risk and calibration. Cluster uncertainty intervals by source paper, not row.
5. Falsifiers: context-conditioned method fails to improve sign-reversal macro-F1 over pooled ERM; improvement vanishes under source-paper-disjoint split; calibration/abstention is worse than the simple control; or any input contains gold labels, source sign, or Task 3 original_sign.
6. Never select on the final held-out partition. This benchmark cannot alone validate counterfactual or closed-loop planning.

This protocol is proposed only. No split, model, inference or metric was executed in this run.

## Literature-to-hypothesis registry update

- Dedup key: arXiv:2510.07231.
- Mechanism: explicit conditioning on institutional/environmental context; test resistance to source-sign anchoring.
- Negative/contrasting evidence: the 2026 project page's reported sign-reversal and nonsignificance failures caution against treating high fixed-context accuracy as robust causal understanding.
- Related but distinct prior entry: Kori & Russo, arXiv:2608.13456 (2026), abstract inspected in prior cycle; broad causal-world-model/identifiability framing, not a benchmark replication. Keep separate; do not infer the two papers validate the same mechanism.
- No code/model weights were acquired and no model license is claimed.

## Resource and governance record

- Runtime tests: 0; model inference: 0; training: 0; data files acquired: 0.
- CPU threads and peak RSS: not measured because no local runner was used.
- Spend: USD 0.
- No production changes, live actions, deployment, merge, AGFII changes or restricted-data access.
- Independent reviewer/adjudicator, ethics, FinNLI and 500/20 gates unchanged.

## Next action

Recover the immutable ARC-0046 incremental artifact and exact frozen contract plus split/seed and baseline convergence logs. If still absent after one targeted recovery attempt in the next cycle, do not repeat the search: use this admissibility record to prepare a source-paper-disjoint, non-training EconCausal evaluation contract only after operator approval and a permitted CPU runner become available. Keep CAUSEE/PSED and all reviewer/ethics requirements separate; EconCausal does not discharge them.
