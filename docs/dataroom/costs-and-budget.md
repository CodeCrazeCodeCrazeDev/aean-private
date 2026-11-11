# costs and budget

| item | cap | spent | artifact |
|---|---|---|---|
| outbound email | 20/day, 60 s spacing | $0 — SMTP is free-tier/dry-run [REPO] | `ops/providers/send_guard.py` |
| remote LLM | $25/mo (env AEAN_LLM_BUDGET_USD) | recorded per call in llm_calls [REPO] | kernel db |
| Netlify | $0 free tier | — | manual |

TODO [operator]: actual mailbox/provider costs once chosen.
