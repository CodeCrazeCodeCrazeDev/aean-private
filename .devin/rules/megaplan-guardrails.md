---
description: "Megaplan execution guardrails — beta build phase"
trigger: always_on
---

# Megaplan guardrails (Megaplan v2 → mandate Phases 0–8)

Working this repo under `docs/MEGAPLAN_V2.md` (sequencing; supersedes
`docs/MEGAPLAN.md` for stage order — MEGAPLAN's Gate B criteria and
cut lines remain the S1 spec). These rules are
non-negotiable for any agent touching the tree; the owner brief
`.devin/rules/ai-entrepreneur-direction.md` still governs.

- **WP order**: first unfinished work package whose deps are done.
  S3–S8 open only on entry evidence + explicit operator decision.
  After each WP: run its tests, commit, push to private `origin`,
  update `docs/PLAN_STATUS.md`.
- **Commands**: `python -m pytest tests`; `PYTHONPATH=.` for scripts;
  `OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1`;
  `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 -p pytest_timeout` for isolation;
  full suite `--timeout 900`.
- **External actions**: the agent NEVER sends/deploys/publishes. It
  prepares approval items only; the operator approves; the executor
  calls live adapters. `live`-marked tests are operator-run only.
  Pushing to the operator's private git remote is allowed.
- **Frozen**: canonical-verdict constants, `eval/agent_eval.py` cases,
  `data/canonical_verdict.json`, `evaluation/*/frozen/`, existing
  `data/ventures/*.jsonl` history (append-only), any CASESET/PROTOCOL
  constants once declared.
- **PII**: only under `data/private/` (gitignored). Committed files
  (incl. `data/ventures/*.jsonl|*.md`) carry aliases + sha256, never
  emails/names/phones.
- **Evidence labels** `[MEASURED] [REPO] [USER] [EST] [NOT RUN]` on
  every reported number; simulated/demo fixtures never mix with real
  venture records.
- **No deletions** except files the agent just created; everything
  else waits on the operator's disposition list
  (`docs/disk-inventory.md`). **No new dependencies** beyond the
  observed env (`requirements.lock.txt`).
- **Stop and ask** on: auth failures, baseline failures in frozen
  suites, requests to widen external-action scope, legal/privacy
  judgment calls, budget overrun ($50/mo cap, LLM ≤$25).
