# Package search v1

Contract: `package-search-v1`. Status: implemented for synthetic
qualification; no real catalog traffic or customer benefit claimed.

## Scope

`ops/package_search.py` is the missing Stage-3 service named in
`docs/21_UNIVERSAL_AEAN_DESIGN.md` §5.1/§11: outcome-, context- and
constraint-aware search over the Outcome Package catalog. It answers
"which listed packages could serve this customer's stated need?"

It deliberately does not quote, purchase, provision, install, contact
a vendor or move money. Its output is an advisory ranking for operator
review; any commercial step still goes through quotes → approvals →
work orders.

```text
customer query (terms / metric / budget / grants / exclusions)
        |
        v
hard gates: listed + highest version, fresh evidence,
            permissions (when grants stated), budget+currency,
            explicit exclusions
        |
        +----------------+----------------+
        |                                 |
        v                                 v
 ranked candidates               excluded + reasons
 (score components shown)        (never silently dropped)
```

## Query schema

| key | type | effect |
|---|---|---|
| `terms` | list[str] | context match against title/outcome/metric/procedure/etc. |
| `metric` | str | exact normalized metric match component |
| `max_price` + `currency` | number + ISO-4217 | hard budget gate; `max_price` requires `currency` (a budget without a currency cannot gate) |
| `granted_permissions` | list[str] | hard gate: package `required_permissions` must be a subset; absent → `permission_status: "unverified"` |
| `exclude_package_ids` / `exclude_expert_ids` | list[str] | hard exclusions |

Unknown keys and malformed values raise `ValueError` — a bad query
never silently matches.

## Gates (all must pass before scoring)

1. Only `listed` packages are evaluated; per `package_id` the highest
   listed version is considered (same default as `purchasable()`).
2. Evidence freshness via `PackageRegistry.staleness()`: bound stale
   dependencies exclude the package with `stale_evidence` and the
   invalidated claim ids. An unbound claim store yields
   `evidence_freshness: "unverified_no_claim_store"` — never assumed
   fresh.
3. `granted_permissions` present → missing required permissions
   exclude with the exact missing set. Absent → annotated
   `"unverified"`, not excluded (work-order stage re-checks via kernel
   permissions regardless).
4. `max_price`+`currency` → `currency_mismatch`, `over_budget`, or
   `price_unavailable` exclude. Price units are the catalog's own
   `price` units — the contract does not invent minor-unit semantics.
5. Explicit package/expert exclusions always win.

## Scoring

Per `docs/21` §5.1, ranking MUST NOT use payment or popularity as a
proxy for truth. Score is a weighted mean over *applicable*
components only (weights renormalize when a component is absent):

```text
0.50 × context_match               (fraction of query terms found)
0.30 × metric_match                (normalized metric equality, 0/1)
0.20 × verified_outcome_evidence   (0 until n_verified_observed >= 3,
                                     then min(1, n/3))
```

`outcome_counts` is optional and must be complete when supplied —
absent data reports `"unmeasured"`, which is not zero outcomes. When
counts are supplied, candidates also report `verified_outcome_volume`:
`none`, `low_volume` (< 3 verified outcomes), `sufficient` (>= 3) or
`unmeasured`. Fewer than three verified outcomes cannot raise the
outcome component, so a single receipt cannot be misread as trend.
Exact top-score ties set `top_tie: true` on every tied candidate;
ordering is otherwise deterministic (`-score, package_id, version`).

## Operator surface

`scripts/package_search.py --catalog packages.json --claims claims.json
--query query.json [--outcomes manual_outcomes.json]
[--reputation <marketplace-dir>] [--format json|markdown]`. The
`--reputation` flag attaches `package-reputation-v1` receipt counters
(complaints/disputes) beside each candidate — counters, never a score.

## Non-goals

- No learned ranking, no embeddings, no popularity/payment signals.
- No quote/work-order/purchase side effects; read-only over the
  registries it is handed.
- No multi-version surfacing: one best listed version per package.
