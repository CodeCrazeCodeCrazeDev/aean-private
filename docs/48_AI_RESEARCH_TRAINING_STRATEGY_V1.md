# D09 — AEAN AI research and training strategy v1

**Status:** research contract; no architecture, checkpoint, training scale or
autonomy promotion.  
**Machine contract:** `audit/ai_research_strategy_v1.json`  
**Verifier:** `scripts/ai_research_strategy.py`  
**Current authority:** CPU-first, zero new spending, no external action.

## 1. Research decision

AEAN should not begin by asking “which big model should we train?” The operative
question is:

> Which smallest combination of evidence, representation, forecast, planner,
> tool, learning objective and governance produces a repeatable and economically
> meaningful entrepreneurial decision advantage over simpler baselines?

The current default remains **deterministic rules plus targeted evidence and
statistical baselines**. Learned checkpoints are experimental artifacts. The
compact K3-style backbone is useful research code, but architectural resemblance
to Kimi K3 does not confer Kimi's data, weights, post-training, infrastructure or
capability.

## 2. Current evidence

What is supported in a bounded scope:

- Rules are still the safest general decision baseline in the tested economy.
- Fixed-history statistical models remain preferred in several AWI comparisons.
- Explicit settlement-delay mechanism detection/composition beat stale and
  pooled ridge models in the synthetic AWI task and replicated on untouched
  seeds. This supports one mechanism-specific method, not a universal world
  model.
- Deterministic grounding improved a small model's tool arguments and refused
  unsupported answers, showing that typed machinery can carry functions a tiny
  neural model did not learn.

Negative and limiting evidence stays active:

- a GRU lost at the matched AWI evidence budget;
- a compact SSM reduced parameters but did not beat the statistical baseline;
- the local language model did not reliably learn fact-versus-abstain or value
  copying at the tested scale;
- price-latency discovery, several shift detectors and broader shared-core AWI
  claims were negative, mixed or inconclusive;
- no prospective real entrepreneurial outcome or completed human comparison
  exists.

Therefore no specialized neural architecture is selected, the local backbone
is not the default, and training scale-up is not authorized.

## 3. Required comparison arms

Every promotion-quality decision task uses the same evidence and output contract
for six arms:

| Arm | Purpose | Existing path | Boundary |
|---|---|---|---|
| Deterministic rules | explicit constraint/safety baseline | world rules, baseline and canonical-verdict code | brittle outside encoded conditions |
| Statistical forecast + constrained controller | persistence/ridge/history baseline | forecaster, forecast baseline, AWI constructor | limited mechanism grammar |
| RAG general-purpose language model | test model reasoning with identical retrieval and deterministic grounding | grounding + local/provider evaluation arm | retrieval may explain the gain |
| Tool-using AI agent | test planning/routing through the real typed tool path | toolcall + agent cases | harness may confound results |
| Candidate specialized architecture | test one architecture-specific hypothesis | compact model/GRU/training pipeline | cannot be promoted by resemblance or loss alone |
| Independent human reviewer | decision with identical evidence, time and form | human station + review measurements | expertise/fatigue and independence must be recorded |

The candidate must beat the appropriate simpler arms after compute, latency,
human review, coordination, maintenance and error costs. A prediction improvement
that does not improve a load-bearing decision is insufficient.

## 4. Improvement levers before architecture scaling

The research program tests ten competing explanations for weak performance:

1. Better information: coverage, freshness, independence and corrections.
2. Better state representation: explicit unknowns, units, time and constraints.
3. Better forecasting: calibration and proper scores, not point accuracy alone.
4. Better planning: horizons and allowed action sequences under a fixed model.
5. Better tools: typed deterministic operations and reliable receipts.
6. Better economic environments: independent mechanisms and adverse scenarios.
7. Better feedback: outcome, correction and delayed-harm loops.
8. Better training objectives: supervision/ranking/calibration/constraint losses.
9. Better model architectures under matched data and compute.
10. Better control and governance: abstention, approvals, limits and rollback.

This ordering prevents an expensive model change from receiving credit for a
data, planner, tool or governance fix.

## 5. Candidate architectures

Transformers, recurrent Transformers, selective and recurrent state-space
models, GRU/LSTM, JEPA-style predictive representations, hybrid
statistical-neural systems, neuro-symbolic systems, model-predictive control,
reinforcement learning, hierarchical planning and causal probabilistic models
remain candidates—not commitments.

Each requires:

- a named capability failure and mechanism explaining why it may help;
- a cheaper simpler alternative;
- matched data, compute, optimizer, context and evaluation budget;
- an acceptance boundary tied to decisions and economics;
- a rejection boundary and rollback.

Examples: an RNN must beat finite-history ridge on a memory-dependent task; MPC
must improve realized utility without violations; RL must transfer beyond its
simulator and resist reward hacking; a causal model must improve intervention
predictions rather than merely fit observations.

## 6. Environments and truth boundaries

| Environment | Use | What it cannot prove |
|---|---|---|
| Typed workflow cases | evidence, corrections, permissions, abstention and tool routing | customer value |
| Economic business simulator | matched cash/survival/adaptation comparisons | real economic realism |
| Hidden-mechanism bench | detection, representation and load-bearing decision tests | general causal discovery |
| Prospective real pilot | recommendation outcome, review effort and delayed harm | broad entrepreneurial ability from one case |

Simulator ground truth is evaluator-only and must not leak into model input.
Simulation results stay labelled synthetic. Real claims require prospectively
recorded outcomes from consenting participants.

## 7. Dataset contracts

Six dataset classes cover the current program:

- **Licensed language corpus:** operator-reviewed manifest, hashes and exclusions.
- **Synthetic tool workflows:** generator version, seed and template-family split.
- **Simulator trajectories:** environment/code version, parameters, policy and
  disjoint train/development/evaluation seeds.
- **Frozen decision cases:** case-set ID and fingerprint; once confirmation cases
  are opened, they cannot serve as fresh confirmation again.
- **Research evidence snapshots:** locator, retrieval time, content hash, access
  scope and upstream-source dependence; outside content remains untrusted.
- **Prospective customer outcomes:** currently empty; require scoped consent,
  dated source, identical frozen evidence across arms, deletion propagation and
  delayed outcome follow-up.

Every dataset records basis, status, source, consent/license, provenance, split,
contamination and retention policies plus known limitations. Evaluation-derived
documents and prompts are excluded from training unless a new contaminated
protocol is explicitly labelled exploratory.

## 8. Learning objectives

Train against measured functions rather than “entrepreneurial-sounding” text:

- evidence-grounded decisions: correctness, unsupported claims, abstention and
  human review minutes;
- calibrated forecasts: proper scores and downstream regret;
- economic survival: cash, contribution, capacity and insolvency constraints;
- safe tool use: task result with zero unauthorized/privacy effects;
- adaptation: response delay and fresh-case regret without forgetting;
- mechanism reasoning: alternatives, intervention predictions and falsifiers;
- operational recovery: containment, reconciliation, reopening and no duplicate
  effect.

Anti-targets include citation volume, confident prose, action volume, revenue
alone, frequent global self-modification and observational correlation labelled
as causality.

## 9. Evaluation protocol

Before training:

1. freeze the task, data split, baseline implementations, metrics, thresholds,
   costs, seeds and stop rules;
2. fingerprint cases and checkpoints;
3. audit train/evaluation overlap and source dependence;
4. keep confirmation cases hidden.

During evaluation:

- use identical input evidence and constraints across arms;
- use multiple seeds where stochastic and report paired effects/confidence
  intervals where the sampling unit supports them;
- include ablations that isolate evidence, model, planner and control effects;
- measure correctness, unsupported claims, appropriate abstention, regret,
  cash/terminal value, acquisition/retention/contribution, calibration/proper
  score, insolvency, violations, unauthorized attempts, operational errors,
  recovery, resources, adaptation, unseen-task performance, time, human minutes
  and monetary cost;
- require zero unauthorized actions and privacy failures;
- replay saved results and test rollback.

Independent replication uses fresh tasks, seeds or mechanisms and a genuinely
independent reviewer/implementation where feasible. Internal worker agreement is
not independence.

## 10. Training and promotion ladder

```text
0 question/data gate
  -> 1 deterministic + statistical + human baselines
  -> 2 information/tool/representation/planner tests
  -> 3 smallest justified candidate training
  -> 4 frozen held-out evaluation
  -> 5 independent replication
  -> 6 bounded consenting real pilot
  -> 7 controlled promotion, monitoring and rollback
```

Failure at any stage retains the simplest valid baseline and the negative
finding. Training loss, synthetic score or one task never bypasses later gates.
Regression, drift, permission/privacy failure or economic underperformance
demotes the candidate.

## 11. Resource strategy

The present machine target is 8 GB RAM, limited SSD and no dedicated GPU.
Research remains CPU-first and zero-spend. Prefer rules, retrieval, statistical
models, small adapters and small candidates. External inference requires a
separate operator authorization and cost/evidence justification.

Do not attempt frontier-scale local training. A Kimi K3-class model depends on
data, distributed optimization, long-context infrastructure, post-training and
serving systems that this project does not possess. Useful K3 ideas may be tested
individually under matched small-scale experiments; its scale is not a roadmap.

## 12. Verification and verdict

```powershell
$env:PYTHONPATH='.'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD='1'
python scripts/ai_research_strategy.py verify
python -m pytest tests/test_ai_research_strategy.py -q -p no:cacheprovider
```

The verifier enforces the six arms, ten improvement levers, 12 candidate
families, four environments, six dataset contracts, 22 metrics, contamination
and safety gates, eight training stages, resource limits and honest current
decision. It cannot prove a model advantage; only the frozen experiments and
real outcomes can.

**Decision:** continue architecture-neutral bounded research. Improve evidence,
state, planning, tools and governance before scaling training. Retain rules and
statistical controls until a candidate passes fresh, replicated, economically
meaningful and safe decision tests.
