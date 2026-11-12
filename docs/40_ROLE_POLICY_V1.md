# Role policy v1

Contract: `role-policy-v1`. Status: implemented as a declared-policy
directory; explicitly **not** enforcement.

## Scope

The policy counterpart of `org-identity-v1`: the operator records,
per org, which role maps to which kernel permission level (0-3,
matching `MIN_PERMISSION`'s scale). `effective()` reports what the
*declared policy* allows for a member — informational only; the
kernel still enforces. This lets a future adapter consult policy
while real grants remain kernel-side (dual control, not bypass).

## Surface

```text
set_policy(org_id, role_levels={role: 0..3})   operator-declared
get_policy / list                              reads
effective(orgs, org_id, alias, required_level) -> {role,
    declared_level, allowed_by_policy, reason,
    informational:true, kernel_enforces:true, authorizes:false}
remove_policy(org_id)                          operator only
```

## Honesty rules

1. `allowed_by_policy` is a *declaration lookup*, not a permission —
   every result carries `authorizes:false`,
   `kernel_enforces:true`.
2. Missing policy, non-member or unmapped role all yield
   `allowed_by_policy:false` with a named reason — never a
   default-allow.
3. Roles come from `org-identity-v1`'s enum; unknown roles and levels
   outside 0..3 are rejected at write AND fail closed at load.
