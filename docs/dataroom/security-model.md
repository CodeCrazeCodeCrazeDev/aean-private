# security model

All claims below are `[REPO]` — verified in code and tests, not aspirations.

- **No external action without a discrete approval.** Every send/deploy/grant is a `pending_items` row whose payload hash is re-verified at execute; the cockpit POST only decides — execution is `scripts/approval_exec.py`.
- **Orphan audit:** `Approvals.orphan_receipts()` returns any provider receipt not joined to an executed approval; release check fails on non-empty.
- **PII separation:** contacts live in gitignored `data/private/contacts.sqlite`; ledgers and prompts see aliases (`contact-NNN`) + sha256. Inbound bodies are stored privately; the ledger carries ≤280-char excerpts.
- **Remote LLM is opt-in:** `ops/brain.py` refuses unless AEAN_REMOTE_LLM=1 + priced model + monthly budget headroom; prompts are redacted (contact-alias + pattern layers) before anything leaves.
- **Injection posture:** every inbound text passes `ops/controls.py` scan before it can become evidence; quarantined text never reaches a model.
- **Console auth:** single-operator PBKDF2 passphrase (200k rounds), signed session cookie + CSRF token on every form, localhost bind.
- **Determinism:** the landing build and deploy zip are byte-stable — the approved hash IS what ships.
