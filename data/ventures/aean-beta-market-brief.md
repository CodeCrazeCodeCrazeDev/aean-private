# aean-beta market brief — v1 (2026-11-11)

Method: `scripts/research_web.py` bounded public retrieval
(contracts 1–3, runs 1–3 in `data/public-research.db`; every cited
snapshot is SHA-256-pinned, retrieved 2026-11-11). Claims below are
verbatim quotes; the full text lives in the snapshot store, not here.
Honesty note: search snippets and repo names are *leads*, not
evidence — they are marked as such.

## What sources support `reported_by_source`

- **Lack of customer interest is the leading reported failure cause.**
  "In a sample of 101 unsuccessful startups … the lack of consumer
  interest in the product or service (42% of failures), funding or
  cash problems (29%), personnel or staffing problems (23%),
  competition from rival companies (19%) and problems with pricing
  (18%)." — Wikipedia *Startup company* (web_sources:24)
- **Validation is prescribed, not optional.** "The founder of a
  startup will conduct market validation through problem interviews,
  solution interviews, and the building of a minimum viable product."
  — Wikipedia *Startup company* (web_sources:24)
- **Customer development's core rule.** "…there are no facts inside
  your building so get outside to test them." — Wikipedia *Customer
  development* (web_sources:5)
- **Early traction is manual.** "The most common unscalable thing
  founders have to do at the start is to recruit users manually."
  — P. Graham, *Do things that don't scale* (web_sources:25)
- **Early-user feedback is the highest-quality signal.** "The
  feedback you get from engaging directly with your earliest users
  will be the best you ever get." — ibid. (web_sources:25)

## What is still hypothesis `inferred` — to be tested, not claimed

- That *solo online founders specifically* feel the validation/ops
  burden acutely enough to try a tool (operator-hypothesis-1). This
  is exactly what experiments E-1–E-3 measure.
- That an evidence-ledger + approval-gate product framing is
  legible and attractive to them (E-3, E-4).

## Competitor/tool scan — negative result

GitHub/HF provider search surfaced many repos named like
`ai-cofounder`, `startup-validator`, `yc-startup-validator-mcp`
(run 2, `no_evidence` — every readme fetch failed, so nothing about
what they *do* is evidenced). **Lead, not evidence:** the idea space
is visibly crowded; differentiation claims need actual product
research later (bounded `--url` fetch of specific sites, operator-
approved). For now the brief claims no "no one does this" advantage —
only that approval-gated evidence-ledger positioning is what we
*test*, not what we've proven is unique.

## Implications for copy and outreach

- Landing copy may cite the 42% failure-cause stat (with source)
  and the "get out of the building" framing — both verbatim-backed.
- Outreach should ask about the *validation/ops burden* (the testable
  hypothesis), not pitch the product.
- No traction, testimonials or "AI" superlatives in any copy.

## Next evidence to collect

1. Warm-outreach replies (E-1/E-2/E-3 metrics) — real `observed` data.
2. 1–2 approved fetches of specific competitor sites `--url` to
   convert the tool-scan lead into evidence.
3. Waitlist submissions (consent-flagged) once the page is live.
