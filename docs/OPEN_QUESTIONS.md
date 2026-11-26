# Open questions / unresolved decisions

Newest first. Each entry: question, why it blocks, default if unanswered.

1. ~~**Private backup repo URL?**~~ **RESOLVED 2026-11-12** — `origin` =
   github.com/CodeCrazeCodeCrazeDev/aean-private; pushes via cached GCM
   credential work non-interactively.
2. **Investor audience profile** — undecided `[USER]`. Data room stays
   generic (measured capability + limits + gates), labeled accordingly.
3. ~~**Dedicated mailbox provider/address**~~ **RESOLVED 2026-11-26** —
   `.env` has non-empty `AEAN_SMTP_*`, `AEAN_IMAP_*` and `AEAN_FROM`
   `[REPO]` (values never inspected); WP-B3 dry-run path is done.
   Deliverability remains `[NOT RUN]` until the first approved real
   send/poll.
4. **Venture display name / landing subdomain** — still open; default
   `aean-beta.netlify.app` or operator-chosen on the Netlify site once
   `NETLIFY_SITE_ID` is supplied (`docs/OPERATOR_INBOX.md`).
5. ~~**Baseline test suite delta**~~ **RESOLVED** — WP-0.6 measured
   **933 passed / 0 failed** `[MEASURED]`; later baseline deltas
   (`test_metrics_tick` date rollover, `test_staged_restart` timeout)
   were fixed and focused-verified. A fresh full-suite rerun after the
   latest hardening commits is `[NOT RUN]`.
