# Proposal scan v1

Contract: `proposal-scan-v1`. Status: implemented; pure function
composing `package-search-v1` with the quote-proposal seam.

## Why

`scan_for_proposals` (`ops/marketplace_bridge.py`) scans the cartesian
product of listed packages × known customers — it proposes to every
customer regardless of fit. `requirement_scan` replaces "every
customer" with "one customer's stated requirements run through the
same hard gates and scoring as package search": proposals become
evidence-backed instead of exhaustive.

```text
customer requirements ──► package_search.search (gates + score)
                              │
                    minus live issued/accepted quotes
                              │
                    marketplace_proposal cards  (advisory)
                              │
              operator / tick_marketplace files approvals
```

## Output

- `cards` — scan_for_proposals-shaped proposal cards plus `score`,
  `score_components` and the `requirements_query` that produced them,
  in search order.
- `excluded` — the full gate-rejection reasons from search.
- `counts` — listed/evaluated/eligible/proposed/skipped-live.
- `advisory_only`, `files_nothing`, `authorizes` — all structural.

## Opt-in adoption

`tick_requirement_scan(appr, venture_id, requirements, ...)` is the
requirement-driven counterpart of `tick_marketplace`: same approval-
filing path (`propose_quote`), same safety properties (approval
requests only), but the cards come from `requirement_scan` instead of
the cartesian scan. It lives in `ops/proposal_scan.py` — the bridge
file is untouched; the operator opts in by calling it with a
customer's requirements. Nothing else changes by default.

## Honesty rules

1. `requirements.customer` is mandatory — a proposal without a
   recipient is noise.
2. Packages already holding a live (`issued`/`accepted`) quote for
   the customer are suppressed — the scanner never re-proposes an
   open offer.
3. Filing stays with `propose_quote` + the approvals queue; this
   module only produces the candidate list.
4. Search's hard gates carry over unchanged — a package that fails
   budget/permissions/staleness here could never have proceeded to a
   quote anyway; surfacing it as a proposal would be noise.
