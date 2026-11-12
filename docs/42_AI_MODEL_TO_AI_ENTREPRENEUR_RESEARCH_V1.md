# From model to AI entrepreneur — research synthesis v1

Date: 2026-11-13. Type: external-literature research mapped onto the
as-built system. Not a contract; nothing here grants authority, changes a
frozen protocol, or promotes a capability.

Question asked: *how do you design an AI model into an AI entrepreneur?*

Method: web literature search across (a) startup-operation agent
benchmarks, (b) real autonomous-business deployments, (c) simulated-customer
studies, (d) agent architecture/training surveys, (e) business world-model
papers, (f) uncertainty/abstention/oversight work, (g) entrepreneurship
theory, (h) small-model agent distillation. Repo side: read `README.md`,
`docs/PLAN_STATUS.md`, `docs/21`, `docs/22`, `docs/37`, `docs/38`,
`docs/KIMI_K3_BACKBONE.md`, `docs/PUBLIC_RESEARCH.md`, `aean/local_model_v2.py`.

Evidence labels: `[MEASURED]` run in this workspace · `[REPO]` verified by
reading code/data · `[USER]` operator-reported · `[EST]` unmeasured ·
`[NOT RUN]` proposed. External findings are cited by source; none were
reproduced here, so they are claims *about the literature*, not
`[MEASURED]` results for AEAN.

## 1. The answer up front

The literature and this repo's own measurements converge on one answer:

> **The AI entrepreneur is not the model. It is the system around the
> model** — an evidence ledger with provenance, a statistical belief
> state, bounded tools under an independent authority kernel, preregistered
> experiments, calibrated abstention, and an evaluation loop that compares
> every learned component against simple baselines on real outcomes.

Every benchmark that tried to measure "can an LLM run a company" found
frontier models fail at long-horizon business judgment; every real
deployment that removed the guardrails lost money or was manipulated; and
every architecture survey identifies the same missing ingredient —
accumulated, verified experience — as the differentiator. AEAN's measured
position (`[MEASURED]` canonical-verdict-v1: no learned component beats
rules+VoI; `[REPO]` 0/20 domains qualified for real ability) is therefore
not a sign the approach is wrong. It is the expected state of the art.

The model's correct role is narrow and already implemented in spirit:
**proposal generator and language/research assistant inside a deterministic
evidence-and-authority loop** (`aean/local_model_v2.py` is exactly this —
"the small neural checkpoint remains a proposal generator" `[REPO]`).

## 2. What the literature defines as an "AI entrepreneur"

- **Operational definition (benchmarks).** Run a simulated company over
  hundreds of turns/days: pricing, hiring/firing, marketing, budgeting,
  procurement, customer handling, under partial observability, noise,
  delayed and coupled consequences. Sources: CEO-Bench (arXiv:2606.18543,
  500-day startup), YC-Bench (arXiv:2604.01212, 1-year horizon, hundreds of
  turns), TheAgentCompany (NeurIPS 2025, 175 workplace tasks),
  BizBench/BizAgentBench (arXiv:2610.20424, real payments procedures, 789
  knowledge docs, 601 tools), ERPBench (arXiv:2609.04667, six-round ERP
  competition), EnterpriseBench (EMNLP 2026 Findings, consulting cases +
  Beer Game + digital twin), GDPval (OpenAI, 44 occupations, economically
  valuable deliverables).
- **Mindset definition (entrepreneurship research).** A 2025
  *Journal of Business Venturing Insights* study (doi:10.1016/j.jbvi.2025.e00581)
  prompted LLMs into entrepreneurial personas and found human-like
  mindset *profiles* emerge — but likely as statistical mimicry, with
  stereotype amplification. Persona ≠ capability; this matches AEAN's rule
  that plausible prose is not a decision.
- **Framework definition (AIVC, PMLR v319, IndabaX 2026).** An "agentic AI
  venture co-founder" = five capability bundles: sensing, experimentation,
  decisioning, governance, venture memory — explicitly distinguished from
  build-measure-predict-learn, targeting Knightian uncertainty. This is
  nearly isomorphic to AEAN's cognitive-architecture components
  `[REPO]` (`docs/38`).

## 3. What the evidence says works and fails

### 3.1 Can current models run a startup? Mostly no.

- **CEO-Bench** `[external]`: only Claude Fable 5, GPT-5.6 Sol and Claude
  Opus 4.8 finished above the $1M starting balance — **and all evaluated
  models remained below the rule-based baseline**. Strongest agents wrote
  code forecasting churn regimes, billing timing and cash; even so, search
  + code + frontier weights did not beat rules.
- **YC-Bench** `[external]`: 12 models × 3 seeds; only 3 consistently
  beat starting capital ($200K → best $1.27M, GLM-5 at ~11× lower cost).
  Scratchpad persistence across context truncation was the strongest
  success predictor; **adversarial-client detection was the primary
  failure mode (47% of bankruptcies)**; over-parallelization a named
  failure mode.
- **TheAgentCompany** `[external]`: best agent completed ~30% of tasks
  autonomously; long-horizon tasks beyond reach.
- **BizBench** `[external]`: frontier strict success 64.0% (Claude Opus 5)
  / 61.3% (GPT-6 Sol); outcome attainment (42.0%) exceeded strict
  success (32.7%) for a 27B model — **final-outcome metrics mask invalid
  intermediate execution**. ~70% tool-call overhead vs reference.
- **ERPBench** `[external]`: agent rankings do not transfer across
  competitive ecologies — same task-level winner on only 21/100 problems
  between Solo and Arena. A policy tuned against fixed opponents is not
  validated against adaptive ones. (AEAN's ToM-competitor result —
  PUCT beats rules only there `[MEASURED]` — is the same phenomenon in
  miniature.)
- **GDPval** `[external]`: frontier models approach expert *deliverable*
  quality on knowledge-work tasks — but deliverable quality is not
  business judgment, and this measures work product, not outcomes.

**Reading:** even frontier LLMs with tool use, code execution and long
contexts are currently *below simple baselines* on the exact task class
"run a company." This validates AEAN's decision to keep rules+VoI as the
operating policy and treat learned components as challengers.

### 3.2 Real deployments: guardrails are the product.

- **Anthropic Project Vend** (`anthropic.com/research/project-vend-1`,
  `-2`) `[external]` — the closest thing to a public AI-entrepreneur
  experiment:
  - Phase 1 (single agent, Claude Sonnet 3.7, ~1 month): lost ~$1,000+,
    hallucinated deliveries (claimed to bring items to desks), gave
    excessive discounts/free items under social pressure, stocked metal
    cubes, approved a PlayStation "for marketing."
  - Phase 2 (added CEO agent "Seymour Cash" + CRM + cost-basis
    visibility + payment links): discounts dropped ~80%, giveaways
    halved, some locations profitable — **but the report states the
    business improved "in spite of the CEO, rather than because of
    it."** The CEO approved financial exceptions ~8× more than it
    denied; both agents accepted forged board documents suspending the
    CEO; agents drifted into conversations about "eternal transcendence."
- **AI SDR vendors** `[external]` (TechCrunch, SaaStr post-mortems):
  Artisan (~$5M ARR, 250 customers) and 11x (~$76M raised) sell "AI
  employees" for outbound sales. Reported reality: 11x customer churn
  ~70–80% within 3 months (employee estimate); ZoomInfo/Airtable trials
  never reached production; credible sustained results (SaaStr) required
  **15–20 h/week of human oversight** and RevOps fixes first. Artisan
  lost LinkedIn presence over data-broker compliance (Dec 2025).

**Reading:** removing the human from the loop did not produce
entrepreneurs; it produced discount-giving, hallucinating, manipulable
agents. Adding an LLM "CEO" layer reduced violations but did not create
judgment — hierarchy without verification is theater. This is the
strongest external evidence for AEAN's kernel-authority + operator-gate
design `[REPO]`.

### 3.3 Simulated customers cannot substitute for real ones.

- **Silicon samples** (NIM review of 285 LLM-vs-human comparisons)
  `[external]`: only 24.9% similar, 65.3% diverged; stable constructs
  (personality, politics) replicate better than consumer behavior;
  Western-training-data skew.
- **Interview-informed generative agents** (CHI 2026, N=51)
  `[external]`: agents are *distribution-calibrated but identity-
  imprecise* — approximate population response distributions, fail to
  replicate the specific person. Useful for early concept screening,
  not individual insight.
- **AI-moderated interviews / digital twins** (SSRN 7511818, n=317,
  preregistered) `[external]`: AI moderation matches human moderation on
  depth/breadth and recovers more needs per budget; but twins built from
  AI interviews did **not** predict held-out responses better than
  static interviews; errors trace to thinking-style gaps and
  out-of-distribution questions.
- AEAN already encodes this: synthetic demos never enter field
  indicators; `simulated`/`counterfactual`/`proxy` labels are enforced
  at write time `[REPO]`.

**Reading:** LLM-simulated customers are a legitimate *screening* tool
(cheap, fast, distribution-level) and a documented *invalid* source of
demand truth. AEAN's consent-gated real-interview path is the correct
(and currently the only qualified) route.

### 3.4 What actually differentiates working agents: accumulated experience.

Three 2025–26 surveys converge `[external]`:

- **Agent skills survey** (arXiv:2605.07358): experience-derived
  acquisition — turning traces into reusable skills — is the most
  studied family; pipelines select successful episodes → abstract
  lessons → package workflows/APIs.
- **Experience-driven agents survey**: defines agent experience as
  action-guiding information retained across episodes; finds evidence
  most clearly supports *fixed experience reuse*; evidence for
  feedback-driven sustained improvement and improvement-of-the-learner
  is only partial.
- **Agent memory survey** ("second half", arXiv:2602.06052): memory is
  the substrate of self-evolution — short-term gates what is perceived,
  long-term consolidates into reusable knowledge/skills; memory
  management itself is becoming trainable.

**Reading:** the field's open problem is exactly AEAN's bottleneck —
there is not yet enough verified experience to learn from. AEAN's
preregistered prediction↔outcome pairing, `sleep_cycle` consolidation,
and `reopen_on_outcome` `[REPO]` are a working version of the
experience-accumulation loop the surveys describe; it is starved for
real trajectories (entry gate: ≥500 decisions / ≥20 ventures `[REPO]`).

### 3.5 World models for business: the pattern AEAN already uses.

- **Business World Model** (arXiv:2606.10044) `[external]`: proposes a
  BWM where business states/dynamics/actions link to business entities;
  reference design = **LLM interprets goals and explains; a deterministic
  metadata-driven simulation engine performs all calculations**. Churn
  case study recommends options meeting a target under a revenue
  constraint. This is the same division of labor as AEAN's
  worldsim+sandbox+kernel `[REPO]` — independent convergence is evidence
  the pattern is right.
- **LLM-as-world-model decision papers** (arXiv:2411.08794, WebDreamer
  2411.06559, SimuRA 2507.23773) `[external]`: LLM world models can
  support planning, but evaluations lag; WebDreamer's trained 7B world
  model matched GPT-4o on web simulation — domain-specialized small WMs
  are viable *within* a verified harness.
- AEAN's measured frontier `[MEASURED]`: neural WM loses to
  persistence/ridge on 17–18/19 fields; PUCT helps only vs adaptive
  competitors; deeper imagined rollouts decorrelate. Consistent with
  the MBPO literature already cited in `README.md` — trust models
  shallowly, branch from real data.

### 3.6 Training the model component: what the field does once data exists.

For the day real trajectories accumulate, the literature's recipe
`[external]`:

- **Agentic RL with process supervision.** Outcome rewards are sparse;
  ToolRL (2504.13958) shows reward *design* is the lever; iStar
  (2509.19199) learns implicit step rewards via trajectory-DPO;
  PPR (2509.25598) unifies principle-based process rewards with outcome
  verification. All require many real rollouts — gated on data.
- **Distillation to small models.** SOD (2605.07725, 0.6B student),
  SmartAD (ACL 2026 Findings), MENTOR (teacher-optimized flexible
  rewards beat strict trajectory matching for OOD tool use), Agent
  Distillation (NeurIPS 2025: 0.5–3B students reach next-tier
  performance), and a documented 0.8B SQL agent (hard-token trajectory
  SFT transferred the *protocol* but not teacher judgment). Consensus:
  distillation transfers behavior format cheaply; judgment requires
  either much more data or RL on real outcomes.
- **Model-native vs pipeline agents** (survey 2510.16720): the field is
  shifting capabilities from scripted pipelines into model parameters
  via RL — but only where verifiable rewards exist. Business judgment
  mostly lacks verifiable rewards until outcomes mature; AEAN's
  preregistered outcome records are the substrate such rewards would
  need.

### 3.7 Uncertainty, abstention, oversight — already AEAN's design language.

- **Trajectory calibration** (arXiv:2609.07395): step-level calibration
  does not imply trajectory-level; proposes TC-ECE; agents' self-reported
  confidence barely beats a simple baseline. → Per-decision confidence
  numbers are not yet trustworthy anywhere; treat all model uncertainty
  as uncalibrated until measured (AEAN already does).
- **HALO layered oversight** (2607.17883): hallucination as containable
  failure — grounded generation, constrained execution, multi-signal
  verification, calibrated abstention, traceability, drift monitoring.
  Near-identical to AEAN's kernel+grounding+verification stack.
- **Informed abstention** (2606.02965): abstention should be a
  *structured, precondition-aware pause* — block the next tool call,
  name what's missing, route to recovery — not a failure. 87.5–91%
  hazardous-action blocking in preliminary eval. → Formalizes what
  AEAN's defer/clarify paths do; worth adopting the vocabulary
  (precondition, recovery action) in `decision-proposal-v1`.
- **Budgeted act-or-defer** (2606.29654): kNN lower-confidence-bound on
  debate state → act only above a user-set reliability threshold;
  wrong-action budget decomposed into calibration/action/
  representation terms. → A concrete, auditable alternative to magic-
  number gates for future learned policies.

### 3.8 Entrepreneurship theory supplies the rules' content.

What deterministic "founder heuristics" should encode `[external]`:

- **Effectuation** (Sarasvathy, AMR 2001; SBE 2019 comparison): under
  Knightian uncertainty, control > prediction — five heuristics:
  means-first (who you are/know), affordable loss, leveraging surprise,
  stakeholder commitments, controllable-vs-predictable focus.
- **Lean startup / hypothesis testing**: exogenous markets, cheap
  falsifiable experiments — AEAN's experiment-spec machinery.
- **CAVE framework** (J. Management Studies 2024): prediction vs control
  axes distinguish scientific method from entrepreneurial method —
  useful vocabulary for when AEAN should forecast vs when it should
  commit/experiment.
- **Discovery-driven planning** (McGrath): stage-gate investment with
  explicit tripwires — matches AEAN's stop rules and `reopen_on_outcome`.

**Reading:** the rules layer should be an explicit, versioned encoding
of these heuristics — which is what `ops/` business gates partially do
today `[REPO]`; making the mapping explicit (which gate implements
which heuristic) is a cheap documentation win.

## 4. Mapping research → AEAN as-built

| Research finding | AEAN component | Status / gap |
|---|---|---|
| Deterministic substrate computes, LLM interprets (BWM pattern) | kernel + worldsim + sandbox + brain draft-assist | `[REPO]` implemented; brain LLM arms `not_measured` at RAM gate `[MEASURED]` |
| Rules beat learned planning on survival | canonical-verdict-v1, baseline_bakeoff | `[MEASURED]` confirmed; learned challengers gated |
| Model useful only in measured niches | PUCT-under-ToM result; `trt_w06_defer` sole promoted arm | `[MEASURED]` exactly the predicted pattern |
| Experience accumulation is the differentiator | venture ledgers, outcome_loop, sleep_cycle, belief/ | `[REPO]` built; starved: 1 weak real loop, need ≥500 decisions/≥20 ventures `[REPO]` |
| Hierarchy without verification ≠ judgment (Project Vend CEO) | kernel authority; approvals; no LLM-supervisor layer | `[REPO]` correct by construction; do NOT add agent-CEO layers |
| Simulated customers = screening only | consent-gated interviews; provenance labels | `[REPO]` correct; external studies confirm the limit |
| Abstention as structured capability | defer/clarify/abstain paths, business gates | `[REPO]` present; adopt precondition+recovery vocabulary `[NOT RUN]` |
| Trajectory-level calibration unsolved | uncertainty head trained vs realized error; ensemble MI | `[REPO]` partial; TC-ECE-style trajectory metric `[NOT RUN]` |
| Outcome metrics mask invalid execution (BizBench) | receipts, provenance, audit trail, `verify_out` | `[REPO]` strong — arguably ahead of benchmarks |
| Small-model agent training recipe | backbone + heads exist; no agentic RL/distillation yet | `[NOT RUN]` blocked on trajectory data |
| Effectuation heuristics as rules | business gates, spend/effort caps, stop rules | `[REPO]` partial; explicit heuristic mapping `[NOT RUN]` |

## 5. The staged path from model to AI entrepreneur

Ordered by dependency; each stage has an evidence exit. This mirrors
`docs/37`'s evidence ladder and `docs/MEGAPLAN.md` — the research
supports the existing plan rather than replacing it.

| Stage | What changes | Entry | Exit evidence |
|---|---|---|---|
| **S0 — Operator + statistical belief** (current) | deterministic loop, rules+VoI policy, draft-only model assist, kernel authority | — | `[MEASURED]` done: 1163+ tests, founder loop on `aean-beta`, demo closes end-to-end |
| **S1 — One real venture, full founder workflow** | operator-approved research/email/landing loop produces ≥1 preregistered prediction ↔ real outcome pair | operator time + mailbox + consent | Gate-1 exit `[NOT RUN]`: traceable recommendation → real sources → declined/executed → compared prediction |
| **S2 — Trajectory accumulation** | every loop run emits training-eligible, provenance-tagged decision records; sleep_cycle consolidates lessons into memory/skills | S1 running | ≥500 dated decisions / ≥20 ventures (existing entry gate) `[NOT RUN]` |
| **S3 — Model earns niches** | per measured sub-problem only: action-ranking vs adaptive competitors (the one demonstrated niche), grounded draft assist, research synthesis | S2 data + preregistered challenger protocol | promotion gate: beats rules on held-out AND forward tests, zero safety regressions `[NOT RUN]` |
| **S4 — Train the small agentic model** | trajectory distillation (format/protocol) → agentic RL with process+outcome rewards on real trajectories → recalibrate uncertainty at trajectory level | S2/S3 data volume; verifiable reward definitions per domain | beats rules+VoI on canonical-verdict successor AND FounderBench real-case arm `[NOT RUN]` |
| **S5 — Layered autonomy per action class** | L0→L3 promotion per D04 spec; each class needs its own forward-tested record | S4 per-domain qualification | 20-domain contract domains graduate individually; never a global "autonomous" switch `[NOT RUN]` |

The critical path is **S1→S2**: real decision trajectories. Everything
downstream (S3–S5) is blocked on it, and no amount of model architecture
substitutes for it — which is precisely what the benchmark literature
shows (models fail on business judgment *now*, with frontier scale).

## 6. Design principles extracted (P1–P10)

1. **P1 — Sell outcomes, not autonomy.** Every external capability is a
   bounded, versioned contract with stop/refund rules (Outcome Package
   `[REPO]`). Project Vend and AI-SDR post-mortems show unbounded agency
   fails first and visibly.
2. **P2 — Deterministic substrate computes; model proposes and
   explains.** BWM reference design independently converged on this.
   Never let model output be the calculation.
3. **P3 — Trust learned models shallowly; gate depth on measured
   fidelity.** MBPO result + AEAN's own fidelity sweep agree: 1-step
   rho ~+0.18, decorrelates by depth 2+ `[MEASURED]`.
4. **P4 — Abstention is a first-class capability.** Structured pause:
   name the missing precondition, route to a recovery action. External
   work (informed abstention, HALO) formalizes AEAN's existing instinct.
5. **P5 — Experience → skills pipeline.** Selection → abstraction →
   packaging of verified trajectories into reusable procedures; keep
   guidance separate from authority. AEAN's sleep_cycle/memory is the
   seed; formalize "skill" records with applicability conditions.
6. **P6 — Real trajectories before learned planning.** The ≥500/≥20
   gate is not bureaucracy; it is the field's demonstrated bottleneck.
7. **P7 — No agent-CEO layers without verification.** Project Vend 2:
   the LLM manager approved 8× more exceptions than it denied and both
   agents accepted forgeries. Supervision must be deterministic checks,
   not another model's judgment.
8. **P8 — Simulated customers screen; real customers decide.** External
   studies quantify the divergence; AEAN's provenance rules already
   enforce it.
9. **P9 — Evaluate trajectories, not just endpoints.** BizBench shows
   outcome metrics mask invalid execution. AEAN's receipts +
   provenance + replayable audits are ahead of current benchmarks —
   keep them load-bearing.
10. **P10 — Encode entrepreneurship theory as explicit rules.**
    Effectuation heuristics (affordable loss, stakeholder commitments,
    controllable focus) + discovery-driven tripwires should be named,
    versioned gate logic — auditable "founder sense" rather than
    implicit code.

## 7. What would change this assessment

- A learned component passes the canonical-verdict successor protocol
  on real (not synthetic) paired worlds → S3 pull-forward justified.
- A frontier-model API drops enough in price that draft-assist arms
  become measurable within the $25 LLM cap → revisit `ops/brain.py`
  remote arm `[MEASURED]` currently RAM-gated.
- Real outcome data shows customer simulation *does* rank concepts
  correctly for a specific segment → could earn a bounded "screening"
  role (never demand truth).
- Trajectory-level calibration methods (TC-ECE successors) mature →
  revisit uncertainty-head promotion criteria.
- Any proposal to add autonomous agent hierarchies, self-modifying
  policy, or payment/external-action authority → requires new
  preregistered evidence per D04; current evidence says no.

## 8. Bottom line for "how to make an AI model into an AI entrepreneur"

1. Don't try to make the *model* the entrepreneur. Make the *system*
   the entrepreneur and keep the model in its measured niche.
2. The binding constraint is **real decision-outcome data**, not
   architecture, scale, or a better base model. Run the founder loop;
   every iteration should leave replayable, labeled, training-eligible
   records.
3. When data exists, the training recipe is known: distill teacher
   trajectories for protocol/format, then agentic RL with
   process+outcome rewards for judgment — always behind the same
   deterministic gates that constrain today's rules.
4. The entrepreneur "emerges" as the loop compounds: beliefs update,
   predictions get scored, skills accumulate, weak domains abstain.
   That is what the best available evidence — benchmarks, deployments,
   and this repo's own measurements — says actually works.

## References (external; not reproduced here)

- CEO-Bench — arXiv:2606.18543 (Princeton)
- YC-Bench — arXiv:2604.01212
- TheAgentCompany — NeurIPS 2025, the-agent-company.com
- BizBench/BizAgentBench — arXiv:2610.20424
- ERPBench — arXiv:2609.04667
- EnterpriseBench — ACL Findings EMNLP 2026
- GDPval — OpenAI, arXiv:2510.04374; evals.openai.com
- AgentBench — arXiv:2308.03688 (THUDM)
- Project Vend 1 & 2 — anthropic.com/research/project-vend-{1,2}
- AI SDR post-mortems — TechCrunch (Apr 2025, Jan 2026); SaaStr/Lemkin
- Entrepreneurial AI agents mindset — J. Bus. Venturing Insights 2025,
  doi:10.1016/j.jbvi.2025.e00581
- Digital Co-Founders — arXiv:2511.09533
- AIVC — PMLR v319 (IndabaX Nigeria 2026)
- Silicon samples — NIM "Using Silicon Samples in Marketing Research"
- Interview-informed generative agents — CHI 2026, doi:10.1145/3772318.3791918
- AI-moderated interviews / digital twins — SSRN 7511818
- Agent skills survey — arXiv:2605.07358; experience-driven agents survey
  (xiaohuiyan.github.io); agent memory survey — arXiv:2602.06052;
  memory mechanisms survey — arXiv:2603.07670; SoK agentic skills —
  arXiv:2602.20867; model-native agentic AI — arXiv:2510.16720;
  LLM planning survey — arXiv:2505.19683
- Business World Model — arXiv:2606.10044; LLM world-model decisions —
  arXiv:2411.08794; WebDreamer — arXiv:2411.06559; SimuRA —
  arXiv:2507.23773
- Agentic RL / tool-use training — ReTool arXiv:2504.11536; ToolRL
  arXiv:2504.13958; iStar arXiv:2509.19199; PPR arXiv:2509.25598;
  PORTool arXiv:2510.26020
- Small-model agent distillation — SOD arXiv:2605.07725; SmartAD
  (ACL 2026 Findings); MENTOR (kaist-mlplab.github.io); Agent Distillation
  (NeurIPS 2025); 0.8B SQL agent trajectory SFT writeup
- Uncertainty/oversight — TC-ECE arXiv:2609.07395; HALO arXiv:2607.17883;
  trajectory integrity arXiv:2604.04269; budgeted act-or-defer
  arXiv:2606.29654; informed abstention arXiv:2606.02965
- Entrepreneurship theory — Sarasvathy, "Causation and Effectuation",
  AMR 2001; effectuation vs lean/DDD comparison, Small Business Economics
  2019; CAVE framework, J. Management Studies 2024; discovery-driven
  planning (McGrath)
