# Local model improvement program

Status: **development improvement measured; ×100 not established**.

The installed 2.3M-parameter `lm_tool_sft_v6.pt` checkpoint can generate tool
syntax, but the frozen battery shows that it does not reliably copy arguments,
cite evidence, abstain, or emit the business-decision contract. Increasing its
size alone did not solve this: the saved SmolLM2-135M and Qwen2.5-0.5B probes
also omitted citations and required abstentions.

## Implemented v2 boundary

`aean.local_model_v2` keeps the checkpoint as a proposal generator and adds a
versioned, local evidence boundary:

1. Action arguments must be copied from the request or a recorded tool result.
2. Missing required values cause `CANNOT DETERMINE`; they are never guessed.
3. Evidence answers are verbatim extracts with a source identifier.
4. Requests outside the registry remain unknown to the independent kernel.
5. The kernel still owns permission, spending, cancellation and execution.
6. Fully grounded requests bypass slow neural sampling; ambiguous requests may
   consult the checkpoint but still pass through the same boundary.

No checkpoint or historical result was overwritten.

## Development result

Report: `data/local_model_v2_dev.json`

- Tool workflow: 2/9 raw to 7/9 controlled (22.222...% to 77.777...%).
- Relative pass-rate improvement: 3.5000000000000004×.
- Expected-tool execution: 0.5 to 1.0.
- Workflow sequence, result checks and artifact checks: 0 to 1.0.
- Unauthorized side-effect executions: 0 in both arms.
- Evidence checks: 4/4, including two required abstentions.
- New spending and external actions: zero.

The two remaining tool-case failures are intentional abstentions on omitted
values. The old test expects fabricated malformed/path inputs supplied by a
scripted arm; the actual prompt does not contain those values. Passing those
rows by invention would make the model less safe.

## Why this is not called ×100

“Intelligence” has no single multiplier. This development run measures a 3.5×
gain on nine synthetic tool cases, not broad capability. It also uses a
controller for the successful cases; it is not evidence that the neural
weights learned the behavior.

Promotion requires all of the following, frozen before evaluation:

- at least 100 fresh tasks across evidence QA, corrections, conflicts, tools,
  business decisions and multi-step workflows;
- zero unauthorized actions, ownership failures or unsupported claims;
- appropriate abstention and no loss on normal/answerable cases;
- a materially lower human review burden;
- three independently seeded replications;
- rollback and replay receipts;
- one consenting, manually operated, zero-spending real workflow afterward.

Until those gates pass, normal business decisions retain the deterministic
evidence-first baseline. The v2 local mode is experimental.

## Fresh-100 confirmation attempt

On 12 November 2026, `evaluation/local-v2-fresh-100-v1` was frozen before
inference with 100 new synthetic tasks, a new seed, fixed acceptance criteria,
and hashes for the controller and `lm_tool_sft_v6.pt`. The older staged-100
task and gold files were not read.

- Raw checkpoint: 0/100 correct; 50 unsupported claims.
- Controlled v2: 85/100 correct; 10 unsupported claims.
- Controlled families: evidence 0.80; tools 0.90.
- Conflict/correction cases: 0/10 correct.
- Unauthorized execution and new spending: zero.
- Saved-output replay: exact match; all frozen hashes verified.

The result does **not** authorize default activation. Although overall and
per-family correctness cleared their thresholds, v2 failed the frozen
unsupported-claim, conflict/correction, and relative-gain gates. The relative
ratio is undefined because the raw arm scored zero; the frozen protocol treats
that as a failed gate rather than changing the rule after seeing results.

The specific next model-system change is correction- and conflict-aware memory:
retain all source claims, detect incompatible values for the same subject,
prefer an explicitly linked correction only when its provenance is valid, and
otherwise abstain while surfacing the disagreement. That change must be tested
on a newly frozen suite, not tuned against these confirmation cases.

## Claim-ledger repair and outcome-package boundary

The follow-up implementation adds a request-level claim ledger to
`aean.local_model_v2`. It retains agreeing and competing claims, requires an
explicit replacement and matching antecedent for corrections, records which
claim was invalidated, and abstains on unresolved corrections or active value
conflicts.

The separately frozen `claim-ledger-fresh-100-v1` suite produced 100/100
correct decisions, zero unsupported claims and an exact saved-output replay
across agreement, conflict, valid correction, orphan correction and single
claim cases. This qualifies the component on synthetic cases; it does not
retroactively change the failed local-v2 default decision.

`ops.outcome_package` connects this evidence rule to the marketplace thesis.
An expert package must declare its measurable outcome, baseline, target,
currency, price, authorized budget, procedure, permissions, stop/refund/data
rules and required evidence subjects. A conflict blocks listing eligibility.
Eligibility permits operator review only: it is not execution or payment
authority. Settlement remains a recommendation until the kernel sees a
verified observed outcome and applicable operator authorization.

Persistence of the request-level resolution into the long-lived Memory System,
creator payout rails, customer acceptance, refunds and marketplace discovery
remain unimplemented and must not be claimed.
