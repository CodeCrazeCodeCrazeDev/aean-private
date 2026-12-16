# Hybrid worker handoff — WP-A2 / WP-B preflight

Date: 2026-12-16
Status: READY TO DISPATCH; no worker dispatched and no execution claimed.
Repository: https://github.com/CodeCrazeCodeCrazeDev/aean-private
Branch: `research/tool-independent-nad-head-20261216`
Current expected branch head before this handoff: e6751c685ec6a214744d21610113219208b2b31c
Research source checkpoint: `847562c927f82dcc7d6105e3490226602a2a6bdb`
Budget ceiling: USD 0 total. Do not use paid services or paid compute.
Training: FORBIDDEN.

## Mission

Perform a bounded, read-only local environment and test-safety audit. The objective is to establish whether the existing tiny K3-style synthetic CPU forward smoke and focused EFM/NAD tests can run safely without training. This task is not architecture training or qualification.

## Allowed
- Clone/fetch the repository and checkout this exact branch.
- Inspect Python version, OS, CPU, RAM, disk, current virtual environments and Git working tree.
- Read pyproject.toml, the historical requirements lock, tests and the documented tiny smoke entry point.
- Static/import checks and deterministic tests only after confirming they do not call optimizer steps, adapter training/merge, checkpoint writes, remote endpoints or unauthorized data.
- One documented tiny synthetic forward pass only if the code path is demonstrably inference-only and uses random/synthetic initialization.
- Propose a minimal CPU-only dependency set; do not install until size/resource impact is known and user approval is obtained.

## Forbidden
- Any training, gradient update, optimizer creation/step, fine-tuning, adapter attach/train/merge, checkpoint overwrite, model-weight download, large dataset download, remote endpoint invocation, API use, credential access, real participant/economic data access, broker/customer/production action, paid tool or service.
- Running the historical requirements.lock.txt wholesale.
- Modifying or deleting prior evidence, checkpoints or handoffs.
- Treating the worker's own output as independent qualification.

## Starting commands (PowerShell)
```powershell
git clone https://github.com/CodeCrazeCodeCrazeDev/aean-private.git
cd aean-private
git fetch origin research/tool-independent-nad-head-20261216
git checkout --detach origin/research/tool-independent-nad-head-20261216
git rev-parse HEAD
git status --short
python --version
python -c "import platform; print(platform.platform()); print(platform.machine()); print(platform.processor())"
```
Do not run a pip install before reporting current Python version, available RAM/disk, and the exact minimal dependency plan. No Docker required.

## Work items
1. Verify the checked-out SHA equals the branch head recorded in the task handoff. Record it.
2. Inspect the tiny synthetic smoke entry point and test imports. Trace whether any optimizer, backward, adapter update, checkpoint save or external endpoint can be reached.
3. Inspect `tests/test_nad_micro_competition.py` around line 98 and determine the correct rung-specific epoch expectation from implementation and contract. Do not patch until this is unambiguous.
4. Inspect `tests/test_efm_provider.py`, `tests/test_efm_vertical_slice.py`, and `tests/test_k3_parity.py` for prohibited side effects. Record which tests are safe and which must be skipped.
5. Report a minimal dependency set and estimated disk/RAM cost. Do not install it yet.
6. If and only if the tiny smoke is proven safe and all required packages are already present, execute it once in eval/no-grad mode, CPU only, with bounded thread count. Otherwise mark BLOCKED.
7. Do not change source files in this work package.

## Required report schema
- status: PASS / FAIL / INCONCLUSIVE / BLOCKED
- worker identity and whether independent
- timestamp UTC
- OS, Python, CPU, RAM, free disk
- repository SHA and clean/dirty state
- exact commands, stdout/stderr, exit codes
- tests inspected and side-effect assessment
- tiny smoke result or precise blocker
- wall time, peak RSS and thread count if executed
- dependencies proposed but not installed
- SHA-256 of logs and output artifacts
- deviations, limitations and next recommended bounded task

## Acceptance
A successful WP-A2 report must establish exact safe test targets and the correct epoch-curve invariant. WP-B remains NOT_RUN until the research director reviews the report. No architecture is promoted and no training authorization is implied.
