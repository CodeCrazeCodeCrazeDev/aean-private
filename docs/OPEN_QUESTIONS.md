# Open questions / unresolved decisions

Newest first. Each entry: question, why it blocks, default if unanswered.

1. **Private backup repo URL?** (2026-11-11) — WP-0.3 is blocked until a
   repo exists. `gh` is not installed; Git Credential Manager already
   holds a github.com credential, so once an empty private repo is
   created the agent can `git push` non-interactively.
   Default: keep committing locally; retry push each session.
2. **Investor audience profile** — undecided `[USER]`. Data room stays
   generic (measured capability + limits + gates), labeled accordingly.
3. **Dedicated mailbox provider/address** — needed before WP-B3 goes
   live. Default: drop-directory ingestion keeps working regardless.
4. **Venture display name / landing subdomain** — default
   `aean-beta.netlify.app` or operator-chosen on the Netlify site.
5. **Baseline test suite delta** — if the WP-0.6 run differs from the
   documented 862 pass, which failures are pre-existing vs caused by
   Phase-0 files? Record, don't fix in place.
