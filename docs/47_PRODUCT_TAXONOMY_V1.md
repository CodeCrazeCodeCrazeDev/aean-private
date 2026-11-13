# Product taxonomy v1 — type/category contract layer (MKT-05)

`product-taxonomy-v1` implements the MKT-05 `next_change` from
`audit/marketplace_architecture_v1.json`: *"Product taxonomy,
capability ontology and type-specific validation are only partial →
start with three initial categories and evidence-driven schema
revisions."*

## What it is

`ops/product_taxonomy.py` reads the taxonomy contract **from the
frozen audit artifact** (`audit/marketplace_architecture_v1.json`)
at call time — `supported_product_categories` (14),
`initial_launch_categories` (`saas`, `ai_applications`,
`business_productivity_software`), `product_type_contracts`
(`saas`, `api`, `downloadable_application`, `ai_agent` with
`required_fields`, `fulfillment_boundary`, `security_review`,
`current_status`), and `commerce_invariants`. Nothing is duplicated;
if the audit sections are absent the loader fails closed.

`validate_declaration(declared)` checks one product declaration
(`product_type`, `category`, `fields` mapping) and returns a verdict:
- `valid` only when type+category are known AND every
  `required_fields` entry carries a non-empty value. Empty
  strings/None/empty collections do not satisfy.
- Unknown type or category → `type_known/category_known:false`,
  `verdict:"invalid"` — never coerced.
- No `product_type` → `verdict:"invalid"` (schema-completeness
  cannot be claimed without a type contract).

`taxonomy_report(declarations)` aggregates verdicts: counts by
type/category, a missing-field histogram (which required fields are
most-often absent — the evidence signal for schema revision), and
valid/invalid totals.

## Honest limits

- Advisory only: `mutates:false`, `authorizes:false`,
  `listing_grants_nothing:true`. A `valid` verdict is
  schema-completeness evidence — it grants no resale rights,
  fulfillment, credentials, or payment authority (the audit's
  `commerce_invariants` are preserved verbatim).
- Packages carry no category field today; this is the contract
  surface a future package schema must declare against.
- Schema revision is deliberately NOT implemented: new
  categories/types require a new audit artifact (operator-gated),
  matching "evidence-driven schema revisions" — the
  `missing_field_histogram` is the input to that decision, not the
  mechanism.

## Tests

`tests/test_product_taxonomy.py` — 5 tests: contract load from the
real audit artifact, valid saas declaration, missing/unknown fail-
closed, empty-value rejection, report aggregation. **5 passed**
`[MEASURED]`.
