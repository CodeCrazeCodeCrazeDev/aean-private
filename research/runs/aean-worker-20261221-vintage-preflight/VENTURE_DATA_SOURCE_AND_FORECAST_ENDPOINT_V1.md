# Venture data source and frozen operational forecast endpoint — 2026-12-21

**Decision status:** `PILOT_ENDPOINT_FROZEN_FOR_MEASUREMENT`  
**Training status:** `NOT_AUTHORIZED`  
**Architecture qualification:** `NO_QUALIFIED_ARCHITECTURE`

## 1. Selected real venture

The initial measurement pilot uses the operator-connected Whop account **Veltrivo**.

- Whop account: `biz_lI72AXfdPuib01`
- Account created: `2026-12-08T09:17:45.782Z`
- Business type reported by Whop: `education`
- Industry classification reported by Whop: `single_family_rental_investing`
- Store route: `veltrivo-2868`
- Storefront: `https://veltrivo-1.whop.site`
- Product: **Cleveland Real Estate Market Reports**
- Product ID: `prod_M4xzBQar5ctyi`
- Product record created: `2026-12-08T09:42:56.279Z`
- Product member count: 0
- Product default variant: null
- Payment records returned: 0
- Whop account volume and last-30-day volume: USD 0

The product description states that paid purchases are not yet open. The description mentions a $29.99 one-time package, but the product API record has no default variant and no payment records. The advertised amount is therefore not treated as an executed sale or realized revenue.

**Scope caveat:** This is a real, early-stage digital real-estate research service, not a verified B2B SaaS business. The existing business-state contract describes a narrow B2B software/service venture. That contract's scope must be reconciled before its 17 fields are applied to this venture. Do not silently relabel the venture as SaaS or treat the existing 17 fields as approved forecasting inputs.

## 2. Source and permissions

Source: operator-connected Whop owner metrics, read-only.

Metric catalogue semantics:
- `traffic_events`: tracked events across account traffic, including Whop Pixel events and Whop.com store views, excluding crawlers.
- `event_type=page_view`: counts pixel page views and Whop.com store views.
- `page`: filters by exact hostname plus normalized path.
- `interval=day`: daily bucket.
- Default time zone is UTC.

The selected page is the exact storefront root `whop.com/veltrivo-2868`.

Only aggregate counts are used in this pilot. No customer names, emails, payment instruments, or other personal records are included in this research contract.

Permission boundary: access was obtained through the operator's connected owner account. Retention and research reuse remain subject to Whop's applicable API/platform terms and any relevant privacy obligations; this record is not a legal determination.

## 3. Frozen forecast endpoint

**Target ID:** `veltrivo_storefront_home_page_views_daily_v1`

**Target variable:** daily count of tracked page-view events on `whop.com/veltrivo-2868`.

Exact source query:
- `account_id=biz_lI72AXfdPuib01`
- `mode=owner`
- `metric=traffic_events`
- `event_type=page_view`
- `page=whop.com/veltrivo-2868`
- `interval=day`
- `time_zone=UTC`
- date range supplied explicitly on each extraction

Measurement:
- Type: non-negative integer count.
- Bucket: one UTC calendar day, `[00:00:00, 24:00:00)`.
- Forecast issue time: 06:00 UTC each day.
- Forecast target: the next UTC calendar-day bucket, beginning 18 hours after issue time.
- Horizon label: next-day daily bucket forecast.
- Forecast output: predictive distribution over non-negative integer counts. The model family is deliberately not selected by this endpoint contract.

**This endpoint is frozen for the single-venture measurement pilot only.** It is a storefront-demand proxy, not revenue, profit, customer acquisition, property-market performance, or a general economic state variable. It cannot qualify a general economic world model.

## 4. Retrieved aggregate observations

Whop owner metrics were queried for `2026-12-08T00:00:00Z` through `2026-12-22T00:00:00Z`.

| UTC bucket date | Page-view count | Unique people (secondary metric) |
|---|---:|---:|
| 2026-12-08 | 4 | 1 |
| 2026-12-09 | 2 | 1 |
| 2026-12-10 | 4 | 4 |

The exact-page `traffic_events` query returned three points: 4, 2, and 4. The exact-page `traffic_people` query returned 1, 1, and 4. All three unique-people observations were attributed to `whop.com` and direct source. The three page-view counts are the frozen target observations; unique people is retained only as a potential future secondary feature pending separate schema review.

The broader account traffic query returned more events because it included non-page-view event types and other paths. Those aggregate values must not be substituted for the exact-page target.

## 5. Data-quality and vintage constraints

1. Only three daily target observations were returned for a fourteen-day query window.
2. No points were returned for later days in that window. The metric catalogue does not establish whether omitted daily buckets mean zero, no observation, or an unavailable/incomplete bucket. **Missing buckets remain unknown; do not zero-fill.**
3. Historical API results are not point-in-time vintages. A current query cannot establish what the value was known to be at a historical forecast origin.
4. Starting with the next capture, preserve each raw response as an append-only snapshot with `extracted_at`, query parameters, response hash, source account/page, and bucket timestamp. If the provider revises historical values, retain both vintages and their `known_at` timestamps.
5. Before backtesting, test whether Whop reports closed UTC-day buckets consistently and measure reporting delay/revisions. Historical observations without contemporaneous snapshots are feasibility evidence only; they are not valid as-of backtest examples.
6. The current venture has no payment records and reports zero sales volume. Revenue forecasting is not currently an admissible target.

## 6. Forecast origin and label construction

For an issue at day (D), 06:00 UTC:
- Freeze the source snapshot and its `extracted_at` timestamp.
- Use only observations returned and captured by that issue time.
- Label the target from the complete next UTC bucket (D+1), 00:00–24:00 UTC.
- Do not revise a previously issued forecast's input snapshot after the fact.
- Do not assign zero to an absent bucket unless a provider-specific completeness test establishes that zero is explicitly represented and the bucket is complete.
- Record source corrections as new vintages, never destructive updates.

## 7. What this decision does not authorize

This endpoint decision does not authorize:
- neural training or model selection;
- use of customer-level personal data;
- revenue/profit claims;
- action optimization, causal inference, or autonomous business actions;
- changing the frozen candidate acceptance criteria;
- claiming cross-venture generalisation from one venture.

The frozen experiment registry still requires entity-disjoint train/validation/test partitions and protected held-out ventures. A single-venture pilot cannot meet that requirement. The current registry has zero verified eligible ventures and zero eligible decisions. A multi-venture cohort, data permissions, ethics review, and independent evaluation remain prerequisites to architecture qualification.

## 8. Gate verdict

- Real venture source: **obtained** (operator-connected Whop owner account).
- Exact measurement page and target: **frozen for pilot**.
- Historical target coverage: **3 returned daily points only**.
- Missing-bucket semantics: **unresolved**.
- Point-in-time vintages: **not available historically; prospective capture required**.
- Existing B2B software/service contract compatibility: **unresolved**.
- Revenue endpoint: **not admissible** (no payment records; zero reported volume).
- Final forecasting tensor: **not designed** pending source-vintage, completeness, and contract-scope validation.
- Neural training: **not authorized**.
