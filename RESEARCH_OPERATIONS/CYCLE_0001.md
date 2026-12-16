# AEAN Hybrid Research Cycle 0001
Status: repository recovery and bounded research planning; no local tests executed.
Parent: 847562c927f82dcc7d6105e3490226602a2a6bdb
Branch: research/tool-independent-nad-head-20261216
Execution: ChatGPT coordination + optional user-authorized local/external workers.
Budget: $0. Training: prohibited.

## Verified repository findings
1. The NAD multi-seed screen commit reports 60 persisted hash-verified checkpoints. Only the flat MLP control advanced on the lagged_interaction validation cell; no attention/recurrent/SSM/structured-residual mechanism beat baselines on designed validation cells. Screening only; no confirmation or qualification.
2. Candidate A (structured probabilistic world model) and Candidate B (compact recurrent latent world model) remain untrained hypotheses. External license/reviewer/ethics gates remain unresolved.
3. `docs/KIMI_K3_BACKBONE.md` describes a compact local K3-style approximation, not Moonshot pretrained Kimi K3 weights or parity.
4. `aean/efm_provider.py` defines a model-independent provider; its LocalQwenProvider is a retired fail-closed stub. OpenAICompatibleProvider requires a compatible endpoint. The Qwen3.5-2B EFM route is not an automatically available local inference path.
5. `aean/adapter.py` contains trainable low-rank adapters and an explicit merge operation. It must not be invoked in this training-suspended cycle.
6. `eval/k3_infra.py` is recipe/evaluation scaffolding; comments explicitly distinguish it from K3-scale hardware/software capability.
7. `docs/CHECKPOINT_INVENTORY.md` is dated to an older checkpoint and reports no learned checkpoint beating rules on its canonical withheld protocol. Treat its claims as historical, not as a fresh rerun.
8. `pyproject.toml` declares Python >=3.10 and torch>=2.2; optional groups include transformers>=5.12 and pytest>=9.1. Dependency resolution and Python compatibility have not been tested in the replacement environment.
9. `requirements.lock.txt` is a historical pip-freeze snapshot from a mixed environment; do not install wholesale as a portable AEAN lockfile.
10. Repository visibility is PUBLIC. No secrets scan was performed in this cycle.
11. Static audit found a vacuous assertion at `tests/test_nad_micro_competition.py:98`: `assert len(row["train_nll_curve"]) == expected_epochs or True`. Recorded in STATIC_AUDIT_FINDINGS_0001.md; not yet patched or executed.

## Work packages
- WP-A1: inspect dependency manifests, K3/EFM entry points, model configuration and checkpoint availability; create exact dependency matrix.
- WP-A2: inspect tests for provider/backbone/EFM and identify a bounded inference-only test that does not invoke training.
- WP-B: execute only after local checkout and resource preflight; record environment, RSS, wall time, exit code and hashes. If local checkout or weights are unavailable, mark BLOCKED.
- WP-C1: freeze neural-backbone comparison contract; no candidate training.
- WP-C2: freeze economic-world-model contract, explicitly separating observation, forecast, causal and decision claims.
- WP-D: maintain external evidence/authorization gate.
- WP-E: hand off WP-A2 and static assertion repair to a local worker only if the user can run a $0 local task; handoff does not authorize training or architecture promotion.

## Hybrid handoff protocol
Every external/local worker must receive: exact branch and parent SHA; one bounded work package; permitted paths; forbidden operations; exact commands; expected output schema; resource ceiling; and instruction to preserve all old artifacts. Worker must return diff, stdout/stderr, exit codes, environment details, resource measurements, hashes and known limitations. A worker report is REPORTED_UNREPRODUCED until independently checked. No external service or compute may be used if it costs money.

## Restrictions and falsifiers
No training, optimizer creation/step, adapter mutation, checkpoint merge, real data access without permission, new participant contact, paid service, or production action. Stop if no identifiable endpoint exists or simple controls explain the residual. A model is not promoted on paper plausibility, synthetic-only success, or a single run.

## Execution record
WP-A: PARTIALLY_INSPECTED_REPOSITORY; complete dependency resolution not yet done.
WP-B: NOT_RUN.
WP-C: NOT_RUN.
WP-D: BLOCKED_EXTERNAL_EVIDENCE_AND_AUTHORIZATION.
WP-E: HANDOFF_PROTOCOL_DEFINED; no external worker dispatched.
No neural architecture qualified.
