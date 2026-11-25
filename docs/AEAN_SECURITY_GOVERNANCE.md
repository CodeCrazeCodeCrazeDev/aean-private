# AEAN Security & Governance Boundary

Status: **active canonical summary** (2026-11-25). Extends and points to
the existing security contract `docs/51_SECURITY_GOVERNANCE_COMPLIANCE_V1.md`
and owner rules `.devin/rules/ai-entrepreneur-direction.md` and
`.devin/rules/megaplan-guardrails.md` without duplicating their tables.

## 1. Five-Stage Separation (Enforced in Code)

Every AEAN-EFM decision path separates five distinct responsibilities:

1. **Model proposal** (`aean/efm_provider.py`): emits structured JSON and
   bounded tool proposals only; cannot execute tools or self-declare
   `observed`/`grounded`/`verified` claims.
2. **Mathematical evaluation** (`ops/efm_vertical_slice.py`
   `VerifiedEconomicTools`, `ops/economic_model.py`): exact `Decimal`
   calculations over stored observed state; model arithmetic is never
   trusted.
3. **Policy authorization** (`ops/efm_vertical_slice.py`
   `PolicyAuthorizationGate`, `ops/approvals.py`, `ops/authorization.py`,
   `ops/controls.py`): independent rule enforcement over budgets,
   liquidity reserves, capacity, participant harm, and missing facts.
4. **External execution**: structurally disabled in autonomous paths
   (`execution_authorized: False`, `payment_executed: False`,
   `requires_operator_approval: True`).
5. **Outcome verification & audit** (`EconomicWorldStore.state_transitions`,
   `ops/kernel.py` hash-chained event ledger): tamper-evident sha256 chain;
   `observed` facts cannot be silently overwritten by model predictions.

## 2. Non-Negotiable Security Controls `[REPO]`

- **Least privilege & read-only default:** external writes, messaging,
  deployments, contracts, and payments are disabled unless explicitly
  authorized per action by the human operator.
- **Credential isolation:** API keys are read from environment variables
  only (`AEAN_LLM_API_KEY`, `ESCALATION_API_KEY`) and never written to
  prompts, SQLite tables, audit JSONs, or logs.
- **PII boundary:** real personal data stays under gitignored
  `data/private/`; `ops/redact.py` scrubs prompts before logging.
- **Rate & budget limits:** `aean/efm_provider.py` enforces per-request
  token/tool/timeout caps (`BUDGET_PROFILES`); `ops/brain.py` enforces the
  monthly LLM spend cap (`DEFAULT_BUDGET_USD = 25.0`).
- **Controlled self-improvement:** candidate models/adapters cannot modify
  their own acceptance thresholds, evaluation casesets, or governance
  policies (`ops/self_improve.py`, `eval/track.py`).
- **Fail-closed default:** where a control cannot be enforced reliably
  (e.g., missing weights, missing observed constraints, malformed model
  output), the system refuses or abstains rather than proceeding.
