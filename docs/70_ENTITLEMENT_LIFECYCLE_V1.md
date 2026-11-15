# D07 — Local entitlement lifecycle v1

**Status:** implemented and tested local prototype; not a live subscription,
license, billing or provisioning service.

**Protocol:** `entitlement-lifecycle-v1`

**Implementation:** `ops/entitlements.py`

**Operator interface:** `scripts/entitlement.py`

**Authority:** zero new spending and no external provider action.

## Scope and claim boundary

This increment adds a Brain-independent state machine to the Kernel database.
It can record an entitlement, license terms, a manual subscription period,
scoped authorizations and provider-receipt evidence. It can determine whether
access is effective from the current local evidence.

It does **not** call a software vendor, create a customer account, grant a
provider-side license, store a credential, charge or refund money, reconcile a
provider statement, or prove that a customer received access. A receipt marked
`verified_provider_receipt` is an operator-recorded evidence classification;
it is not inferred truth and does not establish independent verification.

## Authoritative records

The Kernel SQLite database owns five tables:

- `marketplace_entitlements` — order-, customer-, venture- and product-bound
  lifecycle state;
- `marketplace_licenses` — versioned terms and non-secret license reference;
- `marketplace_subscriptions` — manual period and renewal state;
- `marketplace_provisioning_receipts` — immutable provider evidence records;
- `marketplace_entitlement_events` — replayable lifecycle history.

The AEAN Brain cannot write authority into these records. The service binds an
entitlement to an existing outcome order and validates a current, payload-
scoped `AuthorizationLedger` decision before protected transitions.

## Lifecycle and gates

```text
pending_authorization -> authorized -> provisioning -> active
                                                  |       |
                                                  |       +-> renewal_due
                                                  |       +-> suspension_pending -> suspended
                                                  |       +-> revocation_pending -> revoked
                                                  +-> failed

Any applicable nonterminal state may expire or cancel only through a declared
transition. Terminal revoked, expired and cancelled records do not reactivate.
```

Effective access is recomputed rather than copied from a model answer. It
requires all of the following:

1. matching venture and customer ownership;
2. an active, consented outcome order;
3. a current scoped authorization for the stored action and payload;
4. an active entitlement and license;
5. a current manual subscription period when the product is recurring;
6. an unexpired entitlement and license;
7. a verified provider-receipt record.

Missing or stale evidence produces denial, not an assumed grant. Automatic
renewal is prohibited. Renewal requires new period terms, a deterministic
period hash and a separate authorization scoped to that hash.

## Security and failure handling

- Every mutation is venture scoped and idempotent.
- Cross-venture reads and writes are denied.
- Reuse of an idempotency key with a different request is rejected.
- Provider receipt payloads reject keys suggesting passwords, tokens, private
  keys, API keys, credentials or raw license keys.
- Suspension and revocation use pending states so a local request is not
  confused with a completed provider-side effect.
- Replay validates the Kernel event chain and reconstructs the lifecycle.
- Order cancellation, expired consent or expired authorization removes
  effective access even if an earlier record said `active`.

## Verification

The focused suite covers creation, idempotency, scoped authorization, provider
receipt activation, cross-venture isolation, secret rejection, prohibited
automatic renewal, suspension, reactivation, revocation, period-hash renewal,
expiry and order cancellation.

```powershell
$env:PYTHONPATH='.'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD='1'
python -m pytest tests/test_entitlements.py -q -p no:cacheprovider
python -m scripts.entitlement --help
```

## Remaining evidence before live use

AR-008 remains open. Live use requires, at minimum:

- executed commercial and resale/provisioning rights;
- managed customer identity and production tenant isolation;
- a named provider adapter with external idempotency and cancellation;
- provider-side entitlement and revocation tests;
- managed secrets outside cognitive and application records;
- billing, double-entry accounting and statement reconciliation where paid;
- incident, delayed-failure, restore and rollback qualification;
- independent security review and a consenting real-customer pilot.

Until those requirements pass, `subscription_entitlement_qualified` remains
false and recurring or entitlement-bearing products cannot be sold through
AEAN.
