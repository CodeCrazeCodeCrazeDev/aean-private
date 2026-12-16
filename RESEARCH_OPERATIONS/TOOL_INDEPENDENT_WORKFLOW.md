# AEAN Tool-Independent Research Workflow

Status: BOOTSTRAP SPECIFICATION — not an active background runner.
Created: 2026-12-16
Base checkpoint: 7777d80a638eb7f96baa5e883c679a8287d18dac
Source branch: devin/nad-competitive-20261215
Execution budget: USD 0; CPU-only and bounded local execution.
Training authorization: SUSPENDED. No gradient updates, fine-tuning, optimizer steps, synthetic-to-real transfer, or model-weight modification.

## 1. Mission and parallel research lanes

The program has two equal-priority lanes. They share evidence governance but have separate contracts and artifacts.

- **Lane A — Neural backbone discovery:** compare compact recurrent, state-space, attention/transformer and structured/hybrid candidates only against predeclared, identifiable tasks and strong low-cost controls. Candidate A (structured probabilistic economic world model) and Candidate B (compact recurrent latent-state world model) remain untrained hypotheses; do not silently promote them.
- **Lane B — Economic world-model discovery:** define typed economic state, observation/provenance semantics, transition and uncertainty contracts, causal-identifiability conditions, and decision-relevant evaluation. Keep forecasting, causal inference and policy value as distinct claims.

Neither lane may manufacture a benchmark merely to generate activity. The current frontier states that prior synthetic endpoints are closed/archived and that no new unblocked empirical lane is justified absent licensed longitudinal evidence, substantive reviewer/dataset evidence, authorized real outcome evidence, or a newly predeclared identifiable nonlinear/multistep bottleneck.

## 2. Execution model

This workflow is tool-independent: it does not require Devin. It is a durable task/evidence protocol that can be executed by a local CPU runner, a permitted external coding agent, or a ChatGPT-assisted session.

Important limitation: repository documents and task records do not execute themselves. No persistent worker, hourly scheduler, or background process is claimed by this commit. Each run must publish a signed-off run record with command, environment, timestamps, resource use, exit code, artifact hashes and limitations.

Workers are logical scopes, not a claim of concurrent independent agents:
1. Architecture researcher — literature and candidate contracts.
2. Economic world-model researcher — state/transition/causal contracts.
3. Reproduction engineer — dependency recovery and CPU-safe inference/tests.
4. Independent evaluator — baselines, leakage, identifiability, statistical gates.
5. Research director — task selection, conflicts, release decisions.

Where no genuinely independent worker exists, the independent evaluator role must be marked NOT INDEPENDENT; a separate human/reviewer is still required where the existing gate requires one.

## 3. Evidence and repository rules

- Never rewrite, delete, squash away, or silently supersede prior results, checkpoints, failed hypotheses or handoffs.
- New work goes on a new branch from the exact recorded checkpoint; do not merge into master or the Devin branch without review.
- Every experiment has a frozen contract before execution: question, estimand, endpoint, data lineage/license, split, baselines, seeds, resource cap, acceptance/rejection criteria and stop conditions.
- Preserve negative, null, inconclusive and failed results. Hash raw inputs, configs, code revision and outputs.
- Label claims: VERIFIED_REPO, EXECUTED_LOCAL, REPRODUCED_INDEPENDENTLY, REPORTED_UNREPRODUCED, BLOCKED, NOT_RUN.
- Never treat synthetic data as observed economic facts or simulated success as causal/real-world decision evidence.
- No new real-participant data collection, external contact, outreach, broker/customer action, or credential use without existing approvals.
- The repository currently reports PUBLIC visibility. Treat all contents as potentially public; do not commit secrets, personal data, restricted datasets, credentials, or private reviewer correspondence. A separate owner-approved security remediation is required.

## 4. Training and compute policy

Training is suspended. Permitted work is limited to source inspection, dependency recovery, paper review, contract/specification work, static checks, deterministic tests, and inference-only smoke tests using already-authorized public or synthetic fixtures. Do not download large weights or datasets, use paid services, or run unbounded jobs. Do not modify model weights. Any proposed training requires a separate authorization record and all existing legal, ethics, reviewer, identifiability and data-adequacy gates.

## 5. Standard task lifecycle

1. Select one bounded task with a falsifiable deliverable.
2. Record a task contract and exact parent commit.
3. Check licenses, data permissions, privacy, ethics and authorization before touching data.
4. Implement the smallest change in an isolated branch/worktree.
5. Run the narrowest relevant tests first; record failures rather than hiding them.
6. Run independent reproduction where feasible; otherwise mark it unavailable.
7. Append a machine-readable result and immutable artifact hashes.
8. Independent evaluator reviews leakage, baselines, selection bias, uncertainty and claim scope.
9. Research director assigns PASS, FAIL, INCONCLUSIVE or BLOCKED. No self-promotion by the implementer.
10. Preserve all evidence and create a handoff naming the next action and blocker.

## 6. Qualification gates (unchanged)

The existing architecture promotion contract remains authoritative. In particular, do not weaken the existing paired-survival improvement threshold (>= +0.15), Holm-adjusted significance (< 0.05), no statistically significant degradation in any evaluation table, calibration/uncertainty requirements, zero safety violations and fresh confirmation seeds. Apply only where the registered contract says they apply; do not retrofit them to unrelated endpoints.

All applicable existing gates remain mandatory: lawful source/license, privacy/consent/ethics, independent methodology/security review, frozen predeclared contract, identifiability and leakage analysis, entity-disjoint chronological splits, matched simple baselines, multiple seeds, calibrated uncertainty/tail risk, negative-result registration, independent replication and operator approval.

## 7. Stop and recovery rules

- If a dependency, dataset, archive or reviewer is unavailable, record the exact error and switch only to a pre-authorized non-dependent task.
- Do not replace missing evidence with synthetic proxies or infer missing source contents.
- If a candidate fails, retain the failure and update the candidate registry; do not silently retune on the test set.
- If an endpoint is non-identifiable, saturated, simulator-sensitive or dominated by simple controls, close that endpoint and require a new predeclared justification before reopening.
- If the local machine exceeds its resource cap, stop safely and preserve the partial run.
- If a task needs paid compute, credentials, or unauthorized training, mark BLOCKED.

## 8. First-cycle priorities

A. Recover and inventory the exact K3/EFM dependency tree and adapter state at the checkpoint; do not guess paths or implement against missing code.
B. Establish a minimal CPU-only, inference-only smoke test using authorized fixtures and record memory/runtime; no weight updates.
C. Build the two architecture research contracts (backbone and economic world model) from current papers and existing evidence, with explicit falsifiers and baselines.
D. Keep empirical architecture qualification blocked until a lawful, identifiable and adequately reviewed evidence source or a new valid bottleneck is established.

## 9. Current status

Program qualification: NO_QUALIFIED_ARCHITECTURE.
Activation: BLOCKED_EXTERNAL_EVIDENCE_AND_AUTHORIZATION.
Training: SUSPENDED.
Eligible real decisions: 0/500.
Eligible ventures: 0/20.
Execution status: WORKFLOW_SPECIFIED; NO CONTINUOUS RUNNER VERIFIED.
