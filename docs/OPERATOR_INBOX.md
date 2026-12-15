# Operator inbox — things only you can do

Newest first. Reply in chat or edit this file; the agent picks up
answers at the start of each session. Time estimates in brackets.
Order follows `docs/MEGAPLAN_V2.md` §9. `python scripts/program_status.py`
(or cockpit `/program`) shows live status of each item.

**RESOLVED — DELIVERED-SEND / STOP-RULE SEMANTICS DISPOSITION (2026-12-15 UTC)** `[MEASURED]+[REPO]`:

You delegated the remaining protocol decision (“you decide”). The adopted disposition is recorded in **ADR-013** and `data/gate1_reply_rate_semantics_disposition_v1.json` (sha256 recorded in the research swarm registry). For proposal `7fa02021953d7d40`, “delivered” means **SMTP/kernel-accepted and not known hard-bounced at the measurement cutoff** — a presumed-reachable proxy, not provider-confirmed delivery. Hard bounces are excluded from a delivered-send denominator and reported separately as deliverability/list-quality signal.

The immutable close `132fa327828553a3` remains append-only history: **0/25 accepted sends, Wilson [0.000,0.133]**. The preregistered delivered-send interpretation is **0/20 presumed-reachable sends, Wilson [0.000,0.161]**. It is decision-valid as a low-resolution negative signal, but it is **not** provider-confirmed delivery, not statistically powered, and not mature 14-day ascertainment for the second-wave sends. Registry `min_n=10`/`stop_after=2026-12-15` is not a faithful encoding of “20 delivered sends or 14 days after last send.” The venture JSONL was not rewritten or appended under the current schema; learning-readiness now freezes closed rows at result `known_at` and discloses unreachable/reachable denominator context for future readers.

**CONDITIONAL METRIC DENOMINATOR WARNING — passive waiting does not create new evidence (2026-12-14)** `[MEASURED]+[REPO]`:

`problem_confirm_rate` and `pilot_optin_rate` remain approved and unclosed at
n=0. Their denominator is exactly `reply_class=human`, the same evidence class
used as the numerator of the now-closed `reply_rate` metric. Current feeding
evidence for that denominator is **0**; `reply_rate` closed at realized value
0.0. This does **not** prove future replies cannot arrive, does not close or
rewrite the conditional metrics, and does not authorize outreach. It means the
operator decision should be explicit: wait for late replies within the
preregistered stop rule, separately approve a new upstream evidence-collection
experiment, or deliberately disposition these conditional metrics. Passive
waiting does not create new evidence, but late replies can still arrive and
be recorded.

**METRIC PRECISION WARNING — registered minimum counts are not statistical power (2026-12-14)** `[MEASURED]+[REPO]`:

The read-only audit `data/venture_metric_power_audit.json` shows all three
rate-based registered `aean-beta` metrics fail a coarse planning-precision screen.
Lifecycle matters: `reply_rate` is already closed at realized value 0.0, while
`problem_confirm_rate` and `pilot_optin_rate` remain approved and unclosed. At
their preregistered predictions and registered `min_n`, planning Wilson widths
exceed the separation between support/weaken thresholds (`reply_rate` width 0.453
vs span 0.250; `problem_confirm_rate` 0.652 vs 0.350; `pilot_optin_rate` 0.560 vs
0.150). The stricter nearest-threshold half-width planning floors are much larger
(n=60, 89 and 196 respectively). `signup_rate` is not assessable as a rate because
it has no denominator. Do not reinterpret or retroactively change the live
preregistrations. Treat closed or future results as preregistered but low-resolution
observations unless you independently decide the uncertainty is acceptable. Future
experiment designs should derive and record endpoint-specific precision/power
assumptions before collection scale-up.

**NEURAL EXTERNAL EVIDENCE RECONCILIATION — transmissions verified; do not resend (2026-12-13 UTC)** `[USER]+[REPO]`:

You independently verified transmission status through the operator-connected Gmail
account. Repository evidence now records **10 outgoing messages / 9 unique intended
communications**: CAUSEE twice, PSED once, Kenya+Togo once as a combined request,
and six reviewer invitations once each. The agent did not send or resend anything.
The current operator actions are narrower than the superseded pretransmission
instructions below:

1. **Do not resend** any dataset clarification or reviewer invitation. In
   particular, do not send another CAUSEE duplicate.
2. **Preserve/supply evidence** by placing complete Gmail sent copies and complete
   replies in the approved private evidence location when you choose to supply
   them. At reconciliation time, locally archived sent copies **0** and locally
   archived replies **0**; the private reconciliation record is
   `data/private/external_evidence_reconciliation_2026-12-13.json` (gitignored).
3. **Treat ICPSR ticket `USERS-34416` / Gmail message `1a26e30af10c048d` as an
   acknowledgment only** — not licensing approval, neural-training permission or
   institutional sponsorship.
4. **Await substantive evidence** before any activation claim: written dataset
   permission/licensing determinations, reviewer acceptances, independence and
   conflict-of-interest disclosures, and written independent reviews are all still
   absent. Neural training remains inactive and all authorization gates remain pending.

**NEURAL ACTIVATION CRITICAL PATH — original pretransmission package — superseded by the 2026-12-13 reconciliation above (2026-12-12 UTC)** `[REPO]`:

At the original pretransmission preparation time, the agent had prepared exact
external clarification communications, identified independent-reviewer candidates
without contacting them, implemented the synthetic-only prospective security
boundary, and hardened activation/export authorization: mandatory approvals are
explicit, authenticated and strictly Boolean; activation is bound to the exact
workspace/storage/retention state; and active export authorization is bound to
that activation chain and control plane. The frozen count remains **0 verified
decisions / 0 ventures**. The agent still has performed no training, recruitment,
personal-data collection, external communication, account creation, terms
acceptance, payment or restricted download. Operator transmissions were separately
verified on 2026-12-13 and are reconciled above. The scientific activation state
remains **`BLOCKED_EXTERNAL_EVIDENCE_AND_AUTHORIZATION`** until the external gates
below are resolved.
Remaining operator actions:

1. **Dataset licensing/access** — the original prepared messages remain in
   `data/private/external_clarification_communications_2026-12-12.json`, but they
   are now a reference record, not a resend instruction. Use the public package
   `NEURAL_ARCHITECTURE_RESEARCH/OPERATOR_EVIDENCE_ACCESS_ACTION_PACKAGE.json` and
   dependency register `NEURAL_ARCHITECTURE_RESEARCH/EXTERNAL_EVIDENCE_DEPENDENCY_REGISTER.json`
   to track substantive replies. For Kenya, keep the World Bank versus separate
   AEA/ICPSR CC-BY replication-path distinction open until written clarification.
   Preserve complete sent copies and written answers; do not send duplicates.
2. **Independent reviewer recruitment** — candidate records remain in
   `data/private/independent_review_recruitment_2026-12-12.json`. Invitations are
   operator-Gmail-verified as transmitted; do not resend them. Await written
   acceptances plus independence/conflict disclosures. No reviewer acceptance,
   disclosure or written independent review exists yet.
3. **Evidence-separated research amendment** — arrange independent review of
   `AMD-2026-12-11-evidence-separated-nondecision-research` using
   `NEURAL_ARCHITECTURE_RESEARCH/AMD_2026_12_11_INDEPENDENT_REVIEW_PACKAGE.json`,
   then approve or reject it explicitly. It remains inactive.
4. **Prospective evidence activation** — arrange independent security, ethics
   and methodology review using
   `NEURAL_ARCHITECTURE_RESEARCH/PROSPECTIVE_SECURITY_STATISTICAL_REVIEW.json`.
   Then approve or reject the protocol, consent path, reviewer authority,
   KMS/key-rotation design, RBAC/ACL deployment, retention/deletion propagation,
   scanner validation and incident-response plan. Real collection remains inactive.
5. **Existing operator-controlled ledgers** — decide whether the three active
   operator-controlled venture ledgers should be matured under the prospective
   protocol. Local scan: 12 legacy decision rows, 4 with outcomes, only 2
   forward-window; still zero verified eligible rows pending review and scale.
6. **Compute/session provider** — only if genuine parallel execution or larger
   replication is desired, name an authorized provider and budget. The agent will
   not purchase compute or consume unauthorized credits.

**NEURAL EVIDENCE ACCESS — exact blockers (2026-12-11)** `[MEASURED/REPO]`:

The evidence audit is complete enough to name the critical path precisely. No
historical source currently counts: verified eligible decisions **0**, ventures
**0** toward the frozen 500/20 neural re-entry gate.

1. **CAUSEE license/legal review** — the public CSV was acquired read-only
   (sha256 `0bd6a0c2…528446`) and schema-audited, but public readability is not
   established permission for neural training, redistribution or commercial
   downstream use. Need operator/qualified legal determination.
2. **Decision-time semantics** — CAUSEE supplies dated startup activities and
   later self-reported outcomes, not documented decision timestamps,
   alternatives or decision context. Decide whether the frozen specification can
   ever accept such activity rows; under the current conservative reading, it
   cannot.
3. **PSED access** — ICPSR 38154 requires authorized account/institutional
   access and terms review. The agent did not accept terms or bypass access.
4. **World Bank access** — Kenya GET Ahead and Togo require authorized
   registration/login plus research-only license interpretation before microdata
   acquisition/use.
5. **Independent/privacy/schema review** — even a licensed source still needs
   privacy, leakage, overlap/deduplication and independent qualification review
   before any row counts.
6. **Prospective fallback approvals** — protocol/interface are prepared, but no
   recruitment, personal-data collection or intervention may begin before
   operator/ethics/reviewer approvals.

Operator input needed: legal/access decisions or supplied authorized files. No
payment, agreement acceptance, recruitment or external contact is authorized by
the agent.


**RESOLVED 2026-12-09** `[MEASURED]`: mailbox measured twice (0
replies, 2 sends in transient retry); all 6 outstanding sends
executed (receipts 21–26 → contact-020..025) — contacted is now
**20/20** and the stop screen fired; all 4 metric proposals approved
— `reply_rate` **closed** (result `132fa327828553a3`): **0/25,
Wilson [0, 0.133], registered minimum met — corrected 2026-12-15:
not statistically powered; see ADR-013 for the delivered-send
denominator interpretation**. Other 3 metrics maturing to Dec-22/31.
Remaining watch item: the 2 transient-retry sends resolve ≤46h; if
either becomes a permanent bounce it lands as evidence on the next
poll. ~~Original entry:~~
1. Approve queued item **#34 (`mail_poll`)** (the first request,
   #33, expired unapproved — grant requests carry a 7-day TTL) and
   ensure `AEAN_IMAP_*` is set in `.env` — then `python scripts/sync_inbound.py
   --venture aean-beta --db data/kernel-beta.sqlite` polls daily.
2. Grant-free: drop reply `.eml` files into
   `data/private/inbox/aean-beta/` and re-run the same command —
   dropping the files IS the authorization.
Without one of these, the Dec-12 horizon read can only report an
unmeasured window, not a reply count.

Related `[REPO]`: pending items **#29–32** (the 4 approved replacement
sends from 2026-11-28) are still `status='approved'`, never moved to
`executed` — `approval_exec` was never run for them. `contacted_aliases` is frozen
at 14/20; running the executor before Dec-12 raises the contacted
denominator the screen reads against, though replies can no longer
realistically arrive and be coded inside the window.

Dry-run read now `[MEASURED]`: `venture_metric_close --metric
reply_rate --dry-run` → **0/19, Wilson [0, 0.168], due under the
registered minimum-count rule — corrected 2026-12-15: not statistically
powered** (n=19 ≥ min_n=10) — but k counts *ingested* replies, so the numerator
is only as measured as the mailbox above.

Third blocker, same read `[MEASURED]`: **all 4 sprint metric
proposals are unreviewed** (`blocked_unreviewed_proposal`), including
reply_rate — at Dec-12 the report shows blocked rows, not values.
Approve or reject each via `venture_cycle.py review`, e.g.:

```
PYTHONPATH=. python scripts/venture_cycle.py review --venture aean-beta \
    --proposal 7fa02021953d7d40 --reviewer peterson --approve
```

proposals: `7fa02021953d7d40` reply_rate · `5c4543800bee009b`
problem_confirm_rate · `f9380ae70a02a198` pilot_optin_rate ·
`3f07b6fe47d405d5` signup_rate (reviewing is your call — the
preregistered specs are what the sprint measured against).

**Mailbox measured 2026-12-09** `[MEASURED]` — grant issued,
`sync_inbound` polled IMAP: **0 contact replies** (only a Google
system mail, correctly quarantined). Two sends sit in Gmail
transient-retry limbo (`hello@crammify.com`,
`press@goalsapp.store` — "retrying up to 46h"), resolving before the
horizon. Caveat: `days_since_inbound_evidence` only advances on
evidence *rows*, so an empty poll doesn't refresh the coverage
marker — the sprint still shows 11d until a reply/bounce lands.
Queued **#35** for the next daily poll (approve it; grants are 1h
TTL'd, items expire in 7 days).

**Inbox coverage measured (2026-11-28)** `[MEASURED]`: the
reply-silence is real signal, not an ingestion artifact. Inbound
polling ran all day and the last proven mailbox inspection is today
(`days_since_inbound_evidence: 0`) — any reply in the polled mailbox
would have been ingested and hash-chained. Remaining honest caveats:
non-bouncing `press@` sends may land in never-read mailboxes
(effective reach lower than measured), and coverage proves the
polled mailbox only. `program_status` now carries the coverage line;
if it ever shows a positive day count, treat silence after that date
as unmeasured until polling resumes.

**THE LOOP IS LIVE — update 2026-11-28**: you approved and the
executor sent the first real outreach email to `contact-001` (Jesse
Meria, `public_invite` basis), then drove a batch of six more sends
(`contact-002..007`, kernel items #6–11 — all operator-approved).
Sprint measurement live (2026-11-28 evening): `contacted 14/20,
collecting_evidence` — 20 send receipts minus **5 hard bounces**
(contact-005, contact-014/015/017/018), all auto-suppressed correctly.

**Stop-rule arithmetic** `[MEASURED]` (2026-11-29): the experiment
ends at **20 contacted or 2026-12-12** (14 days from the first send),
whichever comes first. Contacted is now 14. The remaining book can
add at most 6 more attempts (contact-020/021 unsent + the 4 approved
replacements) — so 20 contacted is reachable ONLY if all 6 deliver
with zero further bounces; the likelier outcome is 17–19 contacted
and the **calendar horizon binds**. If you want the contacted-count
screen to bind instead, the book needs new rows before ~Dec 5
(import is idempotent — drop rows in `data/private/contacts.csv`
and re-run the import command from the pack; note the 6 rows
currently in that CSV are the original source rows, already in the
book — the warm-contacts item below is still entirely open). One
interpretation caveat for the Dec-12 read: the pack's screens were
written for **warm** contacts ("fewer than 5 of 20 warm contacts
agree to talk"); the live book is 100% `public_invite`, a colder
channel — how to read the thresholds against it is your call, but
it should be a conscious one, not a default. One measurement-fidelity
disclosure `[REPO]`: E-1's preregistered stop rule says "14 days
after **last** send" but `validation_sprint` measures the horizon
from the **first** send — the conservative reading (horizon arrives
earlier, never later). With sends clustered in the first days the
difference is ~1–2 days; I did not change it mid-flight because
altering measurement during a running experiment is worse than the
small gap, but the Dec-12 date is the first-send reading.

**Replacement batch executable NOW** (2026-11-29 morning): the UTC
cap reset overnight (0/20 used) — your 4 approved replacement sends
(items #29–32, batch `public-invite-20261128-replacements`) will go
out whenever you run the executor:

```
PYTHONPATH=. python scripts/approval_exec.py --db data/kernel-beta.sqlite --all-approved --venture aean-beta
```

Two operational notes `[REPO]`: (a) send spacing is 60 s — the run
executes one send and skips the rest with `send_spacing`; re-run the
same command once a minute and each run picks up the next approved
item (4 sends ≈ 4 short runs over ~4 minutes; nothing is lost — skipped
items stay `approved`). (b) Consider approving poll item **#33**
first (`/approvals`) so reply detection is live when the batch
lands — the mailbox has been unpolled since ~20:00 UTC yesterday,
an ~11-hour unmeasured window and growing.

Replacement targets checked `[MEASURED]`: contact-022/023/024 are
personal-pattern (`support.elyra@`, `nick@`, `david@`) — already
adjusted away from the bouncing pattern; only contact-025 is another
`press@` address, the one elevated-risk send in the batch.

**Measured bounce pattern** `[MEASURED]`: 4 of 5 bounces are
`press@<domain>` mailboxes that **do not exist** (DSN 5.1.1/5.1.3 —
list-quality failure, NOT reputation blocking). 10 of your 25
contacts are `press@` addresses — the press-page sourcing method is
yielding invalid mailboxes at a very high rate, and every bounce
still costs sender reputation with Google. Options when you next
add contacts: (a) prefer the patterns that have not bounced —
personal-name (`satyam@`-style — though that one bounced too),
`hello@`, `hey@`, founder direct addresses; (b) treat press-page
emails as unverified until the first send, accepting bounces as the
verification cost; (c) verify addresses before importing (any
method you trust). Zero replies in 20 sends so far — reply_rate is
tracking -0.20 against the 0.20 prediction, which is exactly the
falsification signal the experiment exists to produce. One
interpretation caveat for the close: some non-bouncing `press@`
sends may land in unmonitored mailboxes (accept-but-never-read),
so the effective reached-humans denominator may be lower than the
measured one.
Evidence is hash-chained in the venture ledger (42 rows
verified intact). The reply-poll grants you approved
(`mail_poll`/`forms_pull` items #4/#5) ran in 1-hour windows —
inbound polling classified correctly all day. **A fresh `mail_poll`
approval is queued as item #33** — approve it in the cockpit whenever
you want the next polling window.

**How polling actually works** `[REPO]` — important: approving the
item only issues the grant; nothing polls automatically. After
approving, run one poll per window yourself:
```
PYTHONPATH=. python scripts/sync_inbound.py --venture aean-beta
```
(The agent also runs polls whenever a session is live and a grant
window is open. Grants are 1-hour; each approval is one window.
Re-queue yourself anytime with `PYTHONPATH=. python
scripts/queue_approval.py --venture aean-beta --kind mail_poll`.)

**BOUNCE HANDLED — one contact address was dead** (informational;
optional ~2 min): the batch send to **`satyam@getfoilapp.com`**
(= `contact-005`) hard-bounced at 13:43 UTC — "account does not
exist" (permanent). **Already resolved 2026-11-28**: the stored
bounce `.eml` was re-dropped through the new auto-suppression path —
the address is suppressed (future batches protected), honest
`reply_class=bounce` evidence is hash-chained in the ledger
(`fa32cc2`), and the sprint measurement now reads correctly:
**`contacted 6/20` (7 send receipts, 1 hard bounce disclosed)**.
Optional: if you have a corrected address for this person, add it as
a NEW row in `data/private/contacts.csv` — don't edit the suppressed
one; the ledger evidence refers to contact-005. The other four
bounces in the mailbox were traced to the Nov 25–26
`owner@example.com` placeholder test sends, not real outreach.

**New measurement feed (optional, ~10 seconds per work session)**:
the economics inputs for acquisition/delivery minutes now have a
recording path — after a work session, run
`PYTHONPATH=. python scripts/record_operator_time.py --venture aean-beta --activity acquisition --minutes N`
(activities: acquisition/delivery/review/support/rework/operations).
Self-reported, append-only, labelled `reported_by_source`. Until the
first rows exist, per-customer minute economics stay unmeasurable.

**A second path to the first learning event** (added 2026-11-28,
~1-2h spread over days): the aean-beta close is gated on replies or
the stop date — but review-gap's `google_maps_unanswered_negative_rate`
(pred 0.75, reviewed) needs only DESKTOP coding: the preregistered
stop rule is "code up to 3 most recent <=2-star reviews from each of
the 20 most-reviewed plumbing/HVAC businesses in your metro; stop at
20 businesses or n>=40 coded reviews". No customer contact, no
emails, no approvals. `data/ventures/review-gap-maps-coding.json` is
the coding sheet (currently just the example row). Workflow: (1) add
one row per business — name, profile URL, negatives coded, unanswered
count; (2) bridge it into the ledger with
`PYTHONPATH=. python scripts/import_maps_coding.py --observed-at <date> --known-at <date> --dry-run`
then without `--dry-run` (idempotent, aliased — business names stay
in your sheet, only sha keys enter the ledger); (3) when the stop
rule is met, record the result through the venture_cycle `result`
command for proposal `google_maps_unanswered_negative_rate` — the
bridge never closes anything. Since the
prediction predates the coding, a close here is genuinely forward-
window by the mechanical rule — with the standing caveat that some
reviewed state may predate the prediction (disclosed, not hidden).
Either close — this or reply_rate — becomes the machine's first
forward-valid decision-outcome pair.

**If you have 20 minutes today, do exactly this and nothing else:**
(1) add 10–20 more warm/public-invite contacts to
`data/private/contacts.csv` and tell me it's done (~10 min) — Jesse
is 1 of the 20-contact horizon; the sprint measurement needs the
rest, (2) when you want continued reply-polling after a grant window
lapses, re-approve the re-queued `mail_poll` item in the cockpit
(~1 min each time — or drop a `.eml` into `data/private/inbox/
aean-beta/`, which needs no grant), (3) skim
`data/ventures/aean-beta-validation-pack.md` (~5 min) so the
interview script is familiar if Jesse replies.
Everything below expands on those steps.

## Now — S1 go-live inputs (~60 min total, unblocks the real loop)

- [ ] **Use the simplified validation pack** (~5 min orientation):
  `data/ventures/aean-beta-validation-pack.md` — one outreach email,
  one interview script, one $29 pilot offer, one stop/pivot rule, and
  the blank customer-evidence table. It uses E-1 as the single formal
  outreach approval object; E-2..E-4 remain unapproved downstream drafts
  and are not required for the first validation motion.
- [x] **Dedicated mailbox** — `.env` verified populated 2026-11-26
  `[REPO]`: all `AEAN_SMTP_*`, `AEAN_FROM`, `AEAN_IMAP_*` vars
  non-empty (values never inspected). Deliverability itself is
  `[NOT RUN]` — first real `mail_poll`/`email_send` is the test.
- [x] **Netlify** — `NETLIFY_SITE_ID` written to `.env`
  2026-11-26 `[REPO]` via read-only Netlify API lookup (account has
  a single site, `adi-os-development`). Enable Netlify Forms
  detection after first deploy `[NOT RUN]`.
- [ ] **Warm contact list** (~15 min): `data/private/contacts.csv`
  already has the header row — add lines
  `email,name,basis,note,proof_ref` where `basis` is `warm` (you
  assert the relationship), `inbound_optin`, or `public_invite`
  (+ proof URL). Then I run
  `python scripts/import_contacts.py --csv data/private/contacts.csv
  --venture aean-beta --assert-warm`. Target 10–20 people.
- [ ] **Cockpit approvals** (~30 min): `python
  scripts/serve_cockpit.py` → 127.0.0.1:8765 → `/approvals` decides;
  `scripts/approval_exec.py` executes. Review: positioning
  statement, E-1 only for the first outreach motion, and each exact email
  batch. E-2..E-4 and landing work are optional later measurements, not
  prerequisites for direct customer conversations. **Update
  2026-11-28: `mail_poll`/`forms_pull` re-queued as items #4/#5, you
  approved them, grants executed — polling is live.** Grants are
  1-hour windows by design; when one lapses and you want more
  polling, tell me (or re-queue yourself with `PYTHONPATH=. python
  scripts/queue_approval.py --venture aean-beta --kind mail_poll`)
  and approve in the cockpit. Zero-approval fallback: drag any
  `.eml` into `data/private/inbox/aean-beta/` and it ingests on the
  next poll with no grant at all.
- [ ] **E-1 ledger review decision** (~2 min — NOW CRITICAL PATH,
  updated 2026-11-28): the earlier note said nothing was blocked until
  the 14-day close. That is stale: **reply_rate has reached statistical
  power (n=15/10)** and the metric close is due NOW — the missing
  `review` event for proposal E-1 (`7fa02021953d7d40`) is the ONLY
  remaining gate on the machine's first preregistered
  decision-outcome pair (and its first-ever forward-window calibration
  data point — all 3 existing pairs are same-day verifications).
  Prediction is tracking -0.20 below the 0.20 forecast (0 human
  replies in 20 send receipts / 14 reachable), so the close will
  likely be a falsification — which is the learning the experiment
  was designed to produce. To review:
  read the brief with
  `PYTHONPATH=. python scripts/venture_cycle.py --dir data/ventures brief --venture aean-beta --proposal 7fa02021953d7d40`
  then record your verdict with
  `PYTHONPATH=. python scripts/venture_cycle.py --dir data/ventures review --venture aean-beta --proposal 7fa02021953d7d40 --reviewer operator --approve --budget 0`
  (or `--reject`). Closing is then one more command —
  `PYTHONPATH=. python scripts/venture_metric_close.py --venture aean-beta --metric reply_rate --observed-at <date> --known-at <date>`
  (dry-run first with `--dry-run`) — but read the protocol note below
  before deciding WHEN.

  **End-to-end rehearsal on the REAL ledger** `[MEASURED]` 2026-11-29:
  the exact sequence above was run against a scratch copy of the live
  42-row ledger. Close correctly REFUSES without the review (nothing
  written); review writes clean (`stale_premise: false` — the one
  ledger correction doesn't touch E-1's premises); close then succeeds
  and the calibration scan classifies the pair **forward_window**
  (412h separation, predicted 0.20 / realized 0.0 / signed error
  −0.20). Zero friction anywhere in the chain — the two commands
  are the whole job. Current n=19 (not 15 — text below predates the
  last batch).

  **Ordering hazard — read before the duplicate cleanup**: E-1's
  premise evidence cites `34c30ba47b0bebe5`, which is also one of
  the duplicate-correction candidates in the cosmetic task below.
  If you mark that duplicate BEFORE reviewing E-1, the review CLI
  will refuse with a staleness error (by design — corrected premises
  must be consciously re-read). Either review E-1 first, or pass the
  new `--acknowledge-stale` flag on the review command after
  re-reading the brief (shipped `fb3c824`; the flag was missing from
  the CLI though the API had it — verified in scratch). The duplicate
  correction itself doesn't change E-1's substance — same source,
  same claim text, counted once either way.

  **Protocol note** (measured 2026-11-28): the registry `due()` rule
  fires at its registered minimum count (n≥10 — not statistical power),
  but the proposal's literal preregistered
  stop rule is "stop after 20 delivered sends or 14 days after last
  send, whichever first" — delivered is 14/20 and sends are still
  landing (0d since last). Closing now is an early close: permissible
  as YOUR knowing deviation (the point reading was already below the 0.20 prediction,
  though corrected 2026-12-15: this was not decisive evidence against
  the 0.05 decision threshold — and late replies can still arrive), but the append-only result freezes the
  value at close time. Denominator sensitivity `[MEASURED]`:
  0.168 is the registered-receipts reading (n=19, k=0); on the
  reachable-only reading (n=14 — excluding the 5 bounced receipts
  that never reached a person) the Wilson upper is **0.215, NOT
  below the prediction** — corrected 2026-12-15: even the registered-receipts
  interval did not establish the 0.05 decision threshold, and the
  delivered-send proxy is the relevant interpretation. The 4 approved replacement sends
  (executable after 00:00 UTC) push both readings further down, so
  waiting for the stop rule hardens the evidence whichever
  denominator you weight. The conservative protocol-compliant path:
  review now (unblocks everything downstream either way), close when
  the stop rule triggers. The machine discloses both readings; the
  timing judgment is yours. The same applies to the sibling
  proposals (problem_confirm_rate `5c4543800bee009b`, pilot_optin_rate
  `f9380ae70a02a198`, signup_rate `3f07b6fe47d405d5`) — reviewing all
  four in one sitting unblocks the whole learning pipeline.
- [x] **Self-improvement pipeline init** — `self_improve` schema
  created on `kernel-beta.sqlite` 2026-11-26 `[REPO]` (additive,
  idempotent). Capability sensing still needs real runs afterward —
  this only switched the pipeline on.

## Gate A + pilot prep (parallel; ~2 h spread over weeks)

- [ ] **Gate-A intake** (~45 min): cockpit `/gate-a/intake` — 46
  operator facts, exported to `data/private/gate-a/intake.json`.
  I run check + assemble once you export, then
  `scripts/gate_a_review_packets.py assemble` to build the two private
  reviewer packets under `data/private/` (WP-S2.2 done; verify before
  sending).
- [ ] **Name two reviewers**: (a) one independent person not
  involved in building AEAN for the consent/privacy/test-receipt
  controls; (b) one qualified Kenyan data-protection professional
  for the data-role/ODPC control — that control accepts
  `professional_review` only, a friend cannot substitute. Any review
  fee is a separate one-off approval (~KES/$ TBD by them).
- [ ] **Signed review return** (~30 min when reviews arrive): put the
  signed review documents and reviewer/verifier identity under
  `data/private/gate-a/reviews/` (or tell me the path). I draft each
  control JSON strictly from those real artifacts — never placeholders.
  Dry-run `python -m scripts.commercial_readiness check --db
  <kernel-db> --venture <venture-id> --record <control.json>
  --idempotency-key <stable-control-key>`; only after `ready_to_record`
  run the same command as `record`, then `assess`/`review`.
- [ ] **Consenting owner**: one real business owner with a real
  software-selection problem willing to do a zero-cost advisory
  pilot + 14/30-day follow-up (`docs/27_SOFTWARE_SELECTION_PILOT.md`
  has the invitation text). Needed only after Gate-A snapshot is
  approved.

## Optional

- [ ] **PII guardrail question — `review-gap-send-kit.md`** (~2 min):
  the committed file carries real business names + phone numbers,
  which is what makes it usable — but it sits in `data/ventures/`
  where the megaplan rule says committed files carry aliases+sha256
  only. These are public business lines, not personal data, so this
  may be a rule-interpretation call rather than a leak. Options:
  (a) I move it under `data/private/` (kit still works, rule
  restored, `data/ventures/` keeps the alias/summary versions), or
  (b) you record a disposition that publicly-listed business contact
  details are acceptable in committed venture files and I update
  the rule text to say so. Your call — I didn't touch the file.
- [ ] **Ledger hygiene — 3 duplicate research-evidence events**
  (~3 min, cosmetic): the Nov-11 public-research ingest wrote three
  claims twice. Duplicates to mark: `34c30ba47b0bebe5` (dup of
  `862b70e56f3216c0`), `e9354bfb3193d4b6` (dup of
  `4440f189e686862f`), `51cdd79c7fafea64` (dup of
  `707c750b4589eee1`) — same source + same claim text, re-run
  appends. They feed no metric numerator — impact is readability
  only. If you want them marked:
  `PYTHONPATH=. python scripts/venture_cycle.py correct --venture
  aean-beta --evidence <dup-id> --reason "duplicate of <kept-id>
  (same source+claim, re-run append)"` per pair. I did not write the
  corrections — ledger mutations stay your call.
- [ ] **Colab eval cells** — CANCELLED: the whole `qwen_colab_*`
  runner family was removed with the Qwen program (operator
  decision 2026-11-26). The external-eval path is parked until
  AEAN model v1 exists (`docs/87_AEAN_MODEL_V1_SPEC.md`); the
  measured receipts stay frozen under `evaluation/` + `data/`.
- [ ] **AEAN model v1 decisions** (~20 min): the spec
  (`docs/87_AEAN_MODEL_V1_SPEC.md`) ends with three calls only
  you can make — protocol id/version pinning, supervised-vs-
  distilled first training source, and whether v1 binds to the
  retired `ops/brain.py` local slot or stays decision-path-only.
- [ ] **Remote LLM** (only if you want the remote assist path):
  `.env` `AEAN_REMOTE_LLM=1`, `AEAN_LLM_ENDPOINT`, `AEAN_LLM_KEY`,
  `AEAN_LLM_MODEL` (must be priced in `data/llm_prices.yaml`),
  `AEAN_LLM_BUDGET_USD` (default 25). Off = local/scripted only.

## Done

- [x] **Self-development agenda live** — `self-development-v1`
  composes venture viability (+stage history), decision corpus,
  improvement debt, capability coverage, marketplace queue and
  self-funding into a ranked p0/p1/p2 "what should the machine build
  next" list. Visible on `/program` (cockpit), `scripts/
  self_development.py --render`, founder_tick cards, weekly_report
  section, and every sleep_cycle run. Read-only; acting on items
  still needs your approvals. `agenda_trend` (`--trend`) will show
  whether recommendations persist once sleep reports accumulate.

- [x] **Private backup repo** — `origin` =
  github.com/CodeCrazeCodeCrazeDev/aean-private; master + tags
  pushed 2026-11-12. (WP-0.3)
- [x] **Megaplan v2 adopted + merged** — `devin/aean-genesis-rhi-skills`
  merged to master (`2a270f7`) 2026-11-19; sequencing now
  `docs/MEGAPLAN_V2.md`.
- [x] **Disk cleanup dispositions** — 2026-11-19: **delete nothing**
  (operator decision). Superseded in part on 2026-11-26: the Qwen
  program was retired and its ~4.3–4.5 GB local snapshot removed; free
  space was subsequently measured at 14 GB. The keep-all disposition
  otherwise stands.
- [x] **`nul` file** — kept per the same disposition.

## Corpus-review refresh (blocks the extended-LM-base experiment)

- [ ] **Re-review `evidence_sft_corpus.jsonl` (~5 min)**: `data/lm_docs.review.json` fails closed — sft-001 bytes changed post-review (`0e0c6913…` now vs `083873aa…` recorded). New helper does the bookkeeping: read the file, then run
  `PYTHONPATH=. python -B scripts/corpus_review_refresh.py --manifest data/lm_docs.review.json --attest "operator re-review 2026-11-28: <what you checked>"`
  It updates the stale sha, refreshes `reviewed_at`/`valid_until`, records your attest text as `review.source`, and re-validates through the real gate before finishing. Checked mode (no `--attest`) shows per-file MATCH/STALE without writing. This unblocks a stage0 steps-ladder run (300→1k/3k) that tests whether the measured copy ceiling is a base-training deficit vs a 2M-params deficit — the open question PLAN_STATUS's induction probe narrowed to "the circuit never formed."

**NEW 2026-12-10** `[MEASURED]`: houzz_negative_review_unanswered_rate hit its preregistered stop rule — 21 negatives coded (>=20), **15 unanswered = 0.714 vs pred 0.55** (signed err +0.164). Formal close is a `result` on proposal `3cf7d21d2e33bf74` (command in chat). **Two review items queued**:
1. Review draft proposal **`cf3bd3e2ddd3f758`** (`small_metro_unanswered_lift`, pred 0.70): the coded corpus stratified — small metros ~85% unanswered vs Dallas ~25%. Forward test is predeclared and agent-executable (>=10 negs/stratum or 8 metros); needs your review to count.
```
PYTHONPATH=. python scripts/venture_cycle.py --dir data/ventures review --venture review-gap --proposal cf3bd3e2ddd3f758 --reviewer peterson --approve
```
2. Optional: close houzz proposal `3cf7d21d2e33bf74` with result 0.714 (command in chat).
