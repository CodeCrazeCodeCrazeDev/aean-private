# AI-EOS — reference (condensed from operator's architecture doc)

Long-horizon frame AEAN builds toward. Status labels: `[BUILT]` in
repo, `[PARTIAL]`, `[NS]` namespaced for later (no inputs on this
machine), `[BOUNDARY]` deliberately out of scope.

## Thesis

One system runs the venture's economic lifecycle — sense demand →
form it → capture revenue → compound what worked. Three engines under
one core. **Not autonomous**: every layer ends in governance sign-off;
this is an operator-supervised system (AEAN's L0–L3 ladder is the
enforcement, 7.4).

## Engines

- **ADE (demand)**: signal sensing (≥2 sources before advancing) →
  narrative → distribution → funnel → conversion tests → retention →
  learning. `[BOUNDARY]` Narrative/persuasion layer is draft-only
  forever — a human reviews, never autonomous belief-shaping.
- **ARE (revenue)**: offer/pricing (hard floor/ceiling bounds) →
  product experiments → funnel → sales → success → optimization →
  learning. `[NS]` sales/negotiation agents need channels that don't
  exist here.
- **AVIE (visual)**: performance-tagged creatives → psychology brief →
  generation → variant grid → feedback. `[NS]` no image model locally.

## Shared layers → AEAN mapping

| AI-EOS | AEAN | Status |
|---|---|---|
| 7.3 Capital allocation | VoI chooser + `score_episode` | `[BUILT]` |
| 7.4 Governance | `permissions` L0–L3 + `grant`/`require` | `[BUILT]` |
| 7.5 Revenue Memory Graph | reports+artifacts; `winning_patterns` | `[BUILT]` |
| 7.6 Payments | `cash_ledger` (records; Stripe adapter is operator's) | `[PARTIAL]` |
| 7.9 Cost attribution | `record_cost` + `budget_cap` + tool receipts | `[BUILT]` |
| 7.10 Identity resolution | `contacts` table (consent_source) | `[PARTIAL]` |
| 7.12 HITL queue | `escalations` (auto_approve/same_day/immediate_stop) | `[BUILT]` |

## Contract objects → venture.py tables

`opportunities` (probability + ≥2 supporting_signals → corroborated) ·
`offers` (falsifiable + predicted metric) · `experiments`
(preregistered, baseline, stop rule) · `outcomes` (observed +
delta-vs-baseline) · `winning_patterns` (min sample_size floor —
thin "patterns" are noise, not knowledge).

## Adopted rules from the doc

1. **Attribution threading**: `opportunity_id` on reports/experiments
   — signal→claim→outcome must survive the chain (`[BUILT]` on
   `reports.opportunity_id`).
2. **Anti-noise gate**: opportunity advances only at probability ≥
   threshold AND ≥2 independent signals.
3. **Significance floor**: a pattern enters memory only past
   min_samples — same discipline as the bakeoff's seeded pairing.
4. **One escalation queue**: every denial/rejection drains into one
   severity-tiered queue (`Venture.drain_escalations`).

## Deliberately deferred `[NS]`

Ad platforms, payment processors, social feeds, image/voice models,
multi-account distribution — zero reachable inputs on this machine.
Stubs would be fake capability. Build order per §10 of source doc:
payments→one opportunity→one offer→one channel→manual-assisted sales.
AEAN's Gate 1 = its Day-Zero.
