# AEAN V1 — security and operational limitation register

Status: consolidated 2026-12-04 for release review. Every entry carries its
evidence label. This register is a release acceptance requirement: known
limitations are explicitly documented, not silently absent.

## A. Security posture — verified controls [MEASURED]

| control | evidence |
|---|---|
| authorization boundary enforcement | tests/test_authorization.py green (64/64 security subset incl. below) |
| tenant isolation (6 suites) | test_tenant_access/contacts/contact_commands/control_access/data_access/research all green |
| recovery and rollback | tests/test_recovery.py green |
| governance compliance | tests/test_security_governance_compliance.py green |
| checkpoint loading | weights_only=True default; untrusted pickle only on explicit allow_untrusted opt-in (aean/weights.py) [REPO] |
| strict ledger ingestion | fail-closed: malformed ledgers import NOTHING; invalid sibling ledgers do not corrupt valid ones [MEASURED] |
| external actions | zero throughout all workflows; system prepares approval items only — never sends/deploys/publishes [MEASURED in e2e] |
| cockpit binding | localhost-only, refuses public interface by construction [MEASURED] |
| artifact idempotency + exactly-once review | enforced in venture workflow [MEASURED 4/4 e2e] |
| tamper rejection | hash-chain verification rejects modified ledger events [MEASURED] |

## B. Known limitations — carried explicitly

1. **Atomic cross-store writes absent** (standing blocker from component
   inventory): the kernel SQLite store and venture JSONL logs are written
   non-atomically. A crash exactly between writes can leave cross-store
   skew; reconcile() detects it post-hoc but cannot prevent it. [REPO]
2. **Semantic intelligence = deterministic rules fallback.** Both evaluated
   small language providers FAILED the frozen capability contract
   (SmolLM2-135M: structure 0.0; Qwen2.5-0.5B: 0/20 abstention, systematic
   confident hallucination). Advisory language output is template/rule
   based, not neural-generation grounded. [MEASURED w302/w303]
3. **Synthetic-local workflow evidence only.** The 20/20 lifecycle
   qualification and 4/4 workflow e2e establish integration integrity and
   governance discipline — they do NOT establish real-world entrepreneurial
   competence, which is a separate gate requiring authorized real outcomes.
   [REPO]
4. **Neural planning suspended** — present in the tree as research artifacts
   only; no operational role. Continual neural learning suspended. [MEASURED DCA-01]
5. **Latency of any future qualified provider on this hardware class is
   poor** (best small-provider median 63.5s/advisory under load; even
   load-free best cases 21-33s). Interactive neural generation is not
   viable on the target box. [MEASURED, load-confounded in magnitude]
6. **Clean-venv install verification pending** — requirements-v1.txt is
   import-closure verified but not yet clean-install verified [NOT RUN,
   disk-resource blocked].
7. **EDGAR/public-company data is not entrepreneurial ground truth** —
   inferred actions/proxies, never validated decision trajectories;
   excluded from supervised labels except as explicitly noisy proxy tasks. [REPO]
8. **Reconciliation is detective, not preventive** — jsonl_bridge reconcile()
   verifies post-import; it does not transact the import atomically. [REPO]
9. **Disk resource fragility** — the reference box has hit 100% disk twice
   during the program; heavyweight verification stability depends on operator
   disk hygiene. [MEASURED]
10. **Independent verification incomplete** — all test results above are
    LOCAL measurements by the implementation owner. Codex independent review
    packages are prepared (incl. DCA-01 complete set, lifecycle contract
    disposition, release criteria matrix) but independent acceptance is
    NOT claimed anywhere in this release candidate. [REPO]

## C. Explicit non-capabilities (do not infer)

- No real external communication, financial, deployment or publication capability.
- No real-time or interactive neural language generation on target hardware.
- No validated causal inference from the world model — declared causal edges
  and do() calls on unvalidated models are hypotheses, not proof.
- No autonomy beyond L1 (drafts/recommendations) in any action class for V1.
- No multi-tenant cloud isolation — tenancy controls are single-machine-local.
