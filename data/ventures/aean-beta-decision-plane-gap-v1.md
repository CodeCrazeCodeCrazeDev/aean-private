# aean-beta — decision-plane gap analysis v1

Status: agent analysis for operator review. Not a proposal, not an
approval, not a new experiment, not authorization for any code change.
Produced per the adversarial review's Q1.5: diff the machine-generated
reports against what a founder actually needs, and treat the gap list
as candidate spec input for the decision plane — to be used only after
the validation sprint produces real rows.

Machine side regenerated 2026-11-27: `venture_decision_report.py`
re-rendered byte-identical to the committed artifact (chain VERIFIED,
15 records); `weekly_report.py` emitted this week's new artifact
`aean-beta-weekly-2026-W47.md` `[MEASURED]`.

## What the machine reports get right

- hash chain VERIFIED; basis labels preserved per row
  (`reported_by_source` vs `inferred` vs `draft` are visibly distinct)
- preregistered predictions surfaced with cost caps, stop rules and
  would-change-decision thresholds on all four cards
- honest denominators: every metric shows 0/0 "underpowered", and the
  predicted-vs-realized section correctly shows nothing closed
- operator sign-off checklist on the decision report

## The diff — what a founder cannot learn from machine output

| # | Machine says | Founder needs | Gap |
|---|---|---|---|
| G1 | "Recommended next action: no approved-open proposals; draft the next experiment or close the venture" | "Your next action is yours: ~20 min — add warm contacts, approve E-1, send" | The decision plane does not surface operator-blocking items as the primary recommendation. `contacts: 0` appears only as a footer count in the weekly report; the critical path is invisible at decision-report level. |
| G2 | founder-tick emits four equal `[review_experiment]` cards | E-1 (`7fa02021953d7d40`) is THE approval object; E-2..E-4 are conditional downstream metrics, not peers | No proposal-grouping / parent-child representation. The tick presents deliberately-deferred fragments as equals awaiting review. |
| G3 | metric registry tracks `reply_rate`, `problem_confirm_rate`, `pilot_optin_rate`, `signup_rate` | the interview table: replied? / interview? / pain repeated? / workaround? / cost? / would-pay? / amount / verbatim | The richest real-world data has no defined path into the ledger. The pack says "fill rows as events happen" in the markdown table; nothing converts rows into evidence records with provenance. |
| G4 | per-proposal stop rules exist | sprint-level rule: 20 contacts OR 14 days → continue/stop/pivot screen | No pack/sprint object carrying a deadline. The weekly report cannot say "decision due in N days"; only per-metric stop rules exist. |
| G5 | decision report cites ledger evidence ids | the report should point at the operating procedure when one exists | Machine output never references `aean-beta-validation-pack.md`. An operator reading only generated reports would not find the runbook. |

## Venture-stage audit (input to the one-venture decision) [REPO]

Ledger event census, 2026-11-27:

| venture | events | result-bearing? | what the stage label rests on |
|---|---|---|---|
| `aean-beta` | 15 (1 venture / 10 evidence / 4 proposals) | none | nothing yet — sprint not started: 0 contacts, 0 sends, all proposals `draft` |
| `reply-time` | 8 (1v / 3e / 3p / 3 review / 3 artifact / 1 result) | 1 result | `responsiveness_mention_rate` 0.55 — counted Shopify app reviews (n=20, preregistered coding rule). Real observed data about review text, NOT customer conversations |
| `review-gap` | 20 (1v / 7e / 4p / 4r / 2 result / 6 artifact / 1 outcomes) | 2 results + 1 outcomes | unanswered-negative-review rates on Houzz/wordpress samples (expanded 0.667; earlier n=4 honestly labeled underpowered convenience sample). Public-listing observation, not customers |
| `no-show-followup` | 4 (1v / 3e) | none | stub — no proposals, no results |

Reading: `reply-time` and `review-gap` DID run real measurement
experiments — against public review/listing data, legitimately
`observed`/`reported_by_source`. Their `outcome_measured` stage is
defensible *for market-observation experiments*. What neither has is
the rung `self_development` names: `paid_validation` — a real
counterparty and a recorded payment. `aean-beta` is the
operator-designated sprint vehicle (DECISIONS 2026-11-27); the other
three are on hold for the two-week window regardless of stage label.

## What this is NOT

- not a request to build G1–G4 now — the sprint comes first; the gap
  list becomes decision-plane spec input only after real rows exist
- not a claim the generated reports are wrong — they are accurate
  renderings of ledger state; the gaps are absent context, not errors
- not a deletion or freeze proposal — `docs/disk-inventory.md`
  disposition rules are unchanged
