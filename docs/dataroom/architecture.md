# architecture

AEAN beta is an **evidence-first operator console**, not an autonomous agent.

```
evidence -> ledger (hash-chained JSONL, field-level basis)
       -> proposals (preregistered prediction + stop rule)
       -> operator review (cockpit / ledger review event)
       -> pending_items (payload-hash-bound approvals)
       -> approval_exec -> provider (SMTP dry-run default /
          Netlify zip-hash-bound deploy / IMAP read-only)
       -> receipts + ledger evidence -> metrics -> results
       -> founder_tick cards (rules+VoI; recommendations
          only, never actions)
```

Key modules ` [REPO]`:

| layer | module |
|---|---|
| ledger | `aean/memory.py` (VentureWorkspace) |
| kernel/permissions/receipts | `ops/kernel.py` |
| approvals | `ops/approvals.py` |
| contacts/consent | `ops/contacts.py` |
| send/inbound/landing/waitlist | `ops/providers/`, `ops/inbound.py`, `ops/landing.py`, `ops/waitlist.py` |
| metrics/tick | `ops/metrics.py`, `ops/founder_tick.py` |
| brain assist | `ops/brain.py` + `ops/redact.py` + `ops/verify_out.py` |
| console | `cockpit/` (FastAPI, localhost, PBKDF2) |

The learned-model verdict that shaped this architecture (`canonical-verdict-v1`): learned rankers did not beat rules+VoI enough to promote — so the operating policy is rules+VoI and any model runs as gated draft assist. [REPO] `docs/` canonical verdict artifacts.
