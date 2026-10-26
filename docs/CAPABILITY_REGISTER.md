# AEAN capability register (as of commit 6e7e2f3)

Statuses: UNIMPLEMENTED / IMPLEMENTED-UNTESTED / SIMULATOR-QUALIFIED /
REAL-WORLD-PILOT-QUALIFIED / QUALIFIED-FOR-OPERATING-SCOPE.
Every claim links to code + evidence. UNKNOWN where evidence is absent.

## Discovery & opportunity
| Ability | Status | Evidence |
|---|---|---|
| Record dated, provenance-typed evidence | QUALIFIED-FOR-SCOPE | `aean/memory.py` VentureWorkspace; hash chain tested |
| Problem recognition (pain gate) | QUALIFIED-FOR-SCOPE | `ops/entrepreneur.py` pain_gate; blank/negative rejected (tests) |
| Customer discovery | IMPLEMENTED-UNTESTED on real people | `scripts/customer_interview.py` — personas only, 0 real customers |
| Competitor/market research | QUALIFIED-FOR-SCOPE | `ops/web_research` — dated snapshots, draft claims, tests |
| Opportunity scoring w/ confidence separation | QUALIFIED-FOR-SCOPE | `entrepreneur.score_opportunity`, effective=score×confidence |
| Segmentation / competitor map | PARTIAL | saturation_discount in `revenue.py`; no real map built |

## Offering & business design
| Solution/pivot/kill mechanics | QUALIFIED-FOR-SCOPE | `entrepreneur.kill/pivot/propose_solution`, tests |
| Value-prop design | UNIMPLEMENTED real | interfaces only |
| Pricing | UNIMPLEMENTED real | unit_econ gate exists; no pricing workflow |
| Product spec→deploy | UNIMPLEMENTED | draft artifacts only; `external_actions=0` |

## Evidence & learning
| Assumption prioritization | QUALIFIED-FOR-SCOPE | `choose_experiment` by cheapest falsification |
| Experiment design (frozen baseline/stop) | QUALIFIED-FOR-SCOPE | VentureWorkspace draft_experiment (required fields) |
| Demand validation | UNTESTED | 1 weak result n=20 (0.55 pred = 0.55 realized) |
| Forecasting w/ uncertainty | SIMULATOR-QUALIFIED | persistence > neural on 18/19 fields [MEASURED] |
| Causal reasoning | SIMULATOR-QUALIFIED | causal.py do() vs P(); declared-edge ≠ proof |
| Learning from outcomes | QUALIFIED-FOR-SCOPE | prediction_errors in report(); corrections append-only |

## Commercial execution
| All (marketing/sales/negotiation/distribution/retention) | UNIMPLEMENTED | interfaces only; zero real channel |

## Economics & resources
| Unit economics hard gate | QUALIFIED-FOR-SCOPE | `unit_economics` + stress; base+stress both required |
| Cash/budget caps | QUALIFIED-FOR-SCOPE | `controls.spend` ($ caps, denied→recorded), kernel NULL/0 caps |
| Capital allocation | SIMULATOR-QUALIFIED | `allocate()` ranks EV/conf/optionality; per-venture rows |
| Financing | UNIMPLEMENTED | — |

## Delivery & organization
| Task/delegate w/ receipts | QUALIFIED-FOR-SCOPE | kernel tasks+receipts, dep ownership enforced |
| Supplier/hiring/leadership | UNIMPLEMENTED | — |

## Strategy & adaptation
| Decisions under uncertainty | SIMULATOR-QUALIFIED | sandbox_decide cert gates; puct/rules bakeoff |
| Kill/pivot/closure | QUALIFIED-FOR-SCOPE | entrepreneur.kill/pivot; stop rules in proposals |
| Defer/abstain | QUALIFIED-FOR-SCOPE | puct_defer (observable citizen fields); commit=False path |

## Protection & limits
| Consent before contact | QUALIFIED-FOR-SCOPE | contact_consent gate + revenue.lead (tests) |
| Injection defense | QUALIFIED-FOR-SCOPE | scan_untrusted on every answer; review queue |
| Auto-pause / kill-switch | QUALIFIED-FOR-SCOPE | controls.monitor; paused venture refuses interviews |
| Legal entity / signatory | IMPLEMENTED-UNTESTED | controls.set_entity + commit review queue |
| Secrets/credential handling | PARTIAL | no secrets in artifacts (rule); no vault |

## Cross-cutting provenance rules
simulated ≠ observed; zero WTP is data not missing; losses stored equal weight;
VERIFIED = supported only (all provenance classes).
