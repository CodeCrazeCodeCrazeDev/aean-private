# AEAN — Economic Ecosystem Architect constitution (always on)

Owner directive 2026-11-25. AEAN is being developed as an **Advanced Autonomous
AI Economic Ecosystem Architect**. Economic effectiveness is the objective,
autonomy a capability, governance a non-negotiable constraint.

- Before changing AEAN read `docs/AEAN_CONSTITUTION.md` and
  `docs/AEAN_DEVELOPMENT_PROTOCOL.md`; then the relevant ADRs in
  `docs/AEAN_ARCHITECTURAL_DECISIONS.md` and rows in
  `docs/AEAN_CAPABILITY_REGISTRY.md`.
- The owner brief `.devin/rules/ai-entrepreneur-direction.md` and
  `.devin/rules/megaplan-guardrails.md` stay in force; on conflict the stricter
  rule wins.
- Answer the ten architecture-review questions (protocol §2) before any
  substantial feature. Prefer the smallest deterministic/statistical/existing option.
- Before a PR run `PYTHONPATH=. python scripts/aean_constitution.py verify` and
  `check-diff --base origin/master`. Source changes need tests; protected-path
  changes and maturity promotions need an ADR.
- Never promote a capability without evidence that exists in the repo; never
  treat simulated profit or synthetic results as real-world validation.
