# AEAN checkpoint recovery report — 2026-12-16

Status: PARTIAL REPOSITORY RECOVERY; no local execution or independent reproduction.
Research base: `devin/nad-competitive-20261215` at `847562c927f82dcc7d6105e3490226602a2a6bdb`.
Governance-side checkpoint: `7777d80a638eb7f96baa5e883c679a8287d18dac`; Git compare reports the two commits diverged (2 commits each side from merge base `bb55b2cc1397350f0a28ddc5e0e25edf11f699fe)).
Replacement branch: `research/tool-independent-nad-head-20261216`.

## 1. Authoritative checkpoint and screen result

The NAD branch head commit is `847562c...`. Its frozen protocol `NEURAL_ARCHITECTURE_RESEARCH/NAD_MULTISEED_SCREEN_V1.md` specifies four synthetic tasks, seeds 11/22/33, chronological 60/20/20 splits with embargo, train-only normalization, three simple controls, five arms and two successive-halving rungs.

The committed result `NEURAL_ARCHITECTURE_RESEARCH/nad_multiseed_screen.json` reports:
- 192 result rows and 60 persisted checkpoints with per-file SHA-256 recorded.
- Only `flat_mlp` achieved validation advancement, on `lagged_interaction`.
- `adaptive_recurrent`, `diagonal_ssm`, `compact_transformer` and `structured_residual` did not advance on a designed validation cell.
- The flat MLP is explicitly an information-matched control, not a novel architecture.
- The contract says advancement is validation-only; no confirmation, real-evidence credit, production authority or architecture qualification.
- The result keeps `NO_QUALIFIED_ARCHITECTURE`.

This does not justify simply training larger versions. The current window-static task design and strong `ridge_flat` control constrain what can be inferred.

## 2. K3 / backbone inventory

- `docs/KIMI_K3_BACKBONE.md` describes a compact K3-style local implementation using KDA/Gated MLA/latent MoE. It explicitly is not Moonshot's pretrained Kimi K3 weights and does not establish weight or capability parity.
- `scripts/backbone_info.py --preset tiny --smoke` is documented as a random-initialized synthetic CPU forward pass with zero training steps. This is the safest candidate smoke path, but it has NOT been executed in this replacement environment.
- `tests/test_k3_parity.py` exercises mechanics using random weights. It cannot establish learned capability.
- `docs/K3_CAPABILITY_GAPS.md` records prior historical measurements, including local model-generation failures and a separate MoonViT feature probe. Treat these as historical repository reports, not freshly reproduced results.
- The current source tree includes 60 NAD screening checkpoint files under `NEURAL_ARCHITECTURE_RESEARCH/nad_checkpoints/`, plus older ranker checkpoints. Their presence is repository-verified; they were not downloaded, loaded or evaluated here.
- `aean/adapter.py` exposes trainable low-rank adapters and a promotion-only merge path. Do not call attach/optimizer/save/merge in this cycle.

## 3. EFM provider and economic world-model inventory

- `aean/efm_provider.py` defines a model-independent `ModelProvider` interface, deterministic fake provider, OpenAI-compatible provider and a `LocalQwenProvider` retired fail-closed stub.
- `docs/AEAN_EFM_ARCHITECTURE.md` describes Qwen3.5-2B as the original foundation-backbone design, but the current provider code says the local Qwen route is retired. There is therefore no verified local pretrained Qwen inference route in this checkpoint.
- `aean/weights.py::ExternalK3Provider` requires an operator-configured `AEAN_K3_ENDPOINT`; using it sends prompts off-box and requires separate operator approval. It is not available by default and must not be invoked.
- `ops/efm_vertical_slice.py` implements SQLite economic state, exact-Decimal economic tools, provenance types and hash-chained state transitions. Its module documentation says external execution is structurally disabled.
- `tests/test_efm_provider.py` and `tests/test_efm_vertical_slice.py` cover interface/provenance/governance mechanics. They were not run in this replacement environment.
- `eval/k3_infra.py` contains local recipe/evaluation scaffolding, not K3-scale hardware or pretrained capability.

## 4. Dependency and runtime findings

- `pyproject.toml` declares Python >=3.10 and `torch>=2.2`; optional groups include console, `transformers>=5.12`, and dev/test dependencies.
- `requirements.lock.txt` identifies itself as a pip-freeze snapshot from 2026-11-11, Python 3.11.15, a co-tenanted Hermes-agent environment. It includes editable Git dependencies and a large mixed environment; it is not a minimal, portable AEAN lockfile. Do not install it wholesale.
- No dependency resolution, clean virtual-environment install, import check, pytest run, CPU benchmark or inference smoke test has been performed in this session.
- A GitHub tree inspection found `.github/workflows/governance-ci.yml`; no continuous research runner has been verified. Repository workflow definitions do not prove a job is currently running.

## 5. External evidence and authority

The latest neural research artifacts preserve the blocked external-evidence state. The dependency register records no substantive dataset licensing permission, no reviewer acceptance/review, and unresolved privacy/ethics/identifiability requirements. Training remains suspended. Eligible real decisions remain 0/500 and eligible ventures 0/20 in the latest recorded gate.

## 6. Security / confidentiality

GitHub reports repository visibility `public`. Assume all committed content is public. This report did not perform a secrets scan and makes no claim that a credential has been exposed. Owner-directed remediation should include private-visibility restoration if desired, full-history secret scanning and rotation of any credentials found. Do not add private evidence packages to this public repository.

## 7. Next executable actions

1. Obtain a local checkout of this exact branch/base and inspect its working tree before running anything.
2. Create a fresh isolated Python 3.11 environment; derive a minimal CPU-only dependency set from imports and the existing project manifest rather than installing the historical pip-freeze snapshot.
3. Run static/import checks and focused tests for provider, EFM vertical slice and tiny K3-style backbone. Confirm tests do not invoke optimizer steps or mutate checkpoints.
4. Run only the documented tiny synthetic CPU forward smoke with one Torch thread, no-grad/eval mode; capture wall time, peak RSS, Python/Torch versions and output hash. No pretrained model download, external endpoint or training.
5. Separately prepare frozen, reviewable research contracts for the two requested tracks. Do not reopen closed synthetic endpoints or claim a new architecture until a genuinely identifiable task and evidence source exist.

Current disposition: WP-A PARTIALLY COMPLETE (repository-level inventory); WP-B NOT RUN; WP-C SPECIFICATION REQUIRED; overall `NO_QUALIFIED_ARCHITECTURE`, activation `BLOCKED_EXTERNAL_EVIDENCE_AND_AUTHORIZATION`.
