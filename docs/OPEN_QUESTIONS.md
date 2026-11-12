# Open questions / unresolved decisions

Newest first. Each entry: question, why it blocks, default if unanswered.

1. ~~**Private backup repo URL?**~~ **RESOLVED 2026-11-12** — `origin` =
   github.com/CodeCrazeCodeCrazeDev/aean-private; pushes via cached GCM
   credential work non-interactively.
2. **Investor audience profile** — undecided `[USER]`. Data room stays
   generic (measured capability + limits + gates), labeled accordingly.
3. **Dedicated mailbox provider/address** — needed before WP-B3 goes
   live. Default: drop-directory ingestion keeps working regardless.
4. **Venture display name / landing subdomain** — default
   `aean-beta.netlify.app` or operator-chosen on the Netlify site.
5. **Baseline test suite delta** — if the WP-0.6 run differs from the
   documented 862 pass, which failures are pre-existing vs caused by
   Phase-0 files? Record, don't fix in place.
