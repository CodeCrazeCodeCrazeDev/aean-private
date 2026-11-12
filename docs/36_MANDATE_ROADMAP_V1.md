# D12 — reconciled evidence-gated roadmap v1

Date: 2026-11-12. Contract: `mandate-roadmap-v1`.

The mandate's Phase 0–8 program is now reconciled with the repository's actual
implementation. **No mandate phase is qualified.** Some later-phase components
exist, but implementing a catalog, order state machine or evaluation harness
out of sequence does not satisfy the evidence gates of the earlier phases.

Current ceilings remain:

- commercial activity: research pilot;
- customer-facing autonomy: Level 1 decision advisor;
- current authorized new cash spending: USD 0;
- external actions: not authorized by this roadmap;
- scaling: not authorized.

## Dependency path

```text
Phase 0 evidence
   -> Phase 1 real entrepreneurial experiment
      -> Phase 2 bounded marketplace MVP
         -> Phase 3 commercial validation
            -> Phase 4 procurement/integration
               -> Phase 5 authorized multi-vendor commerce
                  -> Phase 6 entrepreneurial-AI qualification
                     -> Phase 7 agent/API economy
                        -> Phase 8 international network
```

Dependencies in `audit/mandate_roadmap_v1.json` are authoritative. Progression
is not inevitable. A phase can stop, redesign or terminate the program.

## Current status and planning cost bands

Cost bands are unvalidated order-of-magnitude planning assumptions, exclude
founder labor unless stated, and do not authorize spending. Vendor quotes,
staffing plans and qualified reviews must replace them before phase entry.

| Phase | Status | Unvalidated incremental cash range (USD) | Immediate missing exit evidence |
|---:|---|---:|---|
| 0 Feasibility | evidence incomplete | 0–500 | consenting-customer problem evidence and material economic inputs |
| 1 Entrepreneurial core | components present; not qualified | 0–1,000 | one real auditable experiment and matched human comparison |
| 2 Marketplace MVP | components present; not qualified | 500–5,000 | qualified earlier phases and bounded customer use |
| 3 Commercial validation | blocked | 1,000–10,000 | paid readiness and observed willingness to pay, costs and delayed outcomes |
| 4 Procurement/integration | not started | 2,000–25,000 | commercial validation and secure connector authority |
| 5 Multi-vendor marketplace | not started | 10,000–150,000 | agreements, provider approval, classification, reconciliation and reserves |
| 6 AI qualification | not started | 5,000–100,000 | real outcome corpus and independent baseline/transfer evidence |
| 7 Agent/API economy | not started | 25,000–500,000 | qualified commerce, AI and execution isolation |
| 8 Universal network | not started | 250,000–5,000,000 | second-jurisdiction and enterprise evidence |

## Reconciliation with existing work

### Phase 0

Public-source market and compliance maps, a risk review and the preliminary
economic model exist. Phase 0 still fails because no consenting customer has
validated the selected pain, willingness to pay, acquisition path or delivery
economics.

### Phase 1

The evidence registry, deterministic decision gates, simulations, audit chain
and approval kernel exist and have synthetic test receipts. The phase requires
one real end-to-end entrepreneurial experiment with actual outcomes, delayed
effects and matched human review. That evidence is absent.

### Phase 2

Catalog, search, comparison, requirements intake and operator screens exist in
bounded form. They cannot qualify an MVP before Phases 0 and 1 pass, and the
workflow has not produced a consenting-customer recommendation outcome.

### Phases 3–8

Internal order, dispute, refund and settlement records are preparation only.
They do not prove payment-provider authority, distribution rights, legal or tax
classification, provider-statement reconciliation, market demand, transferable
entrepreneurial intelligence or international readiness.

## Next gate

The smallest next external step remains one consenting owner or buyer with a
real software-selection problem. Use the existing zero-spending pilot protocol:

1. freeze the same evidence packet for AEAN and the human reviewer;
2. record acquisition, research, review and delivery minutes;
3. keep purchasing, messaging and onboarding manual and separately authorized;
4. record the accepted decision, corrections and delayed outcome;
5. compare correctness, unsupported claims, abstention, elapsed time and human
   review effort;
6. replace the corresponding economic assumptions without extrapolating from
   one case.

Until consent exists, the useful internal work is limited to recruiting
materials, dry-run verification, professional-review preparation and fixing
open critical/high findings. It is not permission to manufacture customer
evidence or proceed to paid commerce.

## Enforcement

The roadmap verifier requires exactly Phases 0–8, earlier-phase dependencies,
non-empty deliverables/resources/milestones/entry/exit/stop rules, existing
evidence paths and zero currently authorized cash in every phase. It also
requires the commercial-validation and multi-vendor commerce gates explicitly.

```powershell
$env:PYTHONPATH='.'
python -m scripts.mandate_roadmap verify
```

The machine-readable roadmap is `audit/mandate_roadmap_v1.json`. It is a program
gate, not a project schedule or financial authorization.
