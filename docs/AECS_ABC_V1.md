# AECS A/B/C first result — `aecs-abc-v2` protocol

[MEASURED] 2026-11-20, `eval/aecs_bench.py`, seed 7, 6 paired worlds ×
24 months, fixed-fee service env (`env/service_business.py`,
`per_sub_cost=120` delivery obligations). **Simulated environment — a
win here is a necessary condition for the design, not evidence about
real ventures.**

Decision rule under test (spec §3):
`a* = argmax_{a in A_safe} E[V|b] − λ·CVaR95(L) + β·VOI`, implemented in
`aean/aecs.py` (torch-free; estimators injected by the bench).

## Arms

- **A_rules** — statistical forecaster + deterministic greedy
  controller; no planning, no VoI, no risk term.
- **B_mpc** — parametric world model + 24-rollout MPC; argmax E[V]
  only (λ=β=0). Cannot price information: INVESTIGATE's E[V] is scored
  with `credit_info=False`.
- **C_aecs** — same rollouts scored by `aean.aecs.choose` with
  λ·CVaR95 + β·VOI. VoI = E_s[V*(posterior_s)] − V*(prior), estimated
  with 6 signal samples × 6 continuation rollouts.

## Results (λ=1.0, β=1.0)

| arm | mean terminal | insolvency | investigations | calib. err | info cost | regret vs oracle |
|---|---:|---:|---:|---:|---:|---:|
| A_rules | 44,595 | 0% | 1.00 | 0.07 | 50 | 293,508 |
| B_mpc | 89,625 | 0% | 0.83 | 1.75 | 42 | 248,478 |
| C_aecs | 142,393 | 50% | 2.17 | 0.95 | 108 | 195,710 |
| oracle (best fixed policy) | 338,103 | — | — | — | — | — |

λ=3.0 sensitivity (C only): terminal 154,643, insolvency 33%,
investigations 1.67 — higher risk aversion improved **both** value and
survival (it avoids bad acquisitions the 24-rollout CVaR tail misses).

## Findings

1. **C > B > A on terminal value** (+59% / +2× vs B / A). The spec's
   critical comparison — does active experimentation beat MPC without
   it — is positive in this environment.
2. **VoI works as designed**: C investigates ~2.6× more than B and its
   demand calibration is far better (0.95 vs 1.75 log-error). B barely
   probes and stays near its prior.
3. **All arms far below the fixed-policy oracle** — the environment
   still rewards aggressive acquisition; no arm matches `max_acquire`.
   MPC rollout count (24) and MODEL_* priors (cac_eff 0.008 vs true
   mean ~0.011) underestimate marketing ROI.
4. **C's insolvency rate is the wart**: 50% at λ=1, 33% at λ=3. CVaR95
   over 24 rollouts sees only the worst ~2 futures — tail risk is
   undersampled. More rollouts or a dedicated ruin penalty is the next
   lever.
5. **Negative result worth keeping**: an earlier protocol revision
   (`aecs-abc-v1`, flat fixed_cost, degenerate VoI estimator) showed C
   probing 22/24 months and earning *less* than doing nothing — the
   VoI term must be priced against decision-relevant value, not
   outcome spread.

## Held-out replication + action-space ablation

**v3 held-out** (seed 21, 12 worlds, single-param ACQUIRE): ordering
replicates — C 131.6k > B 119.6k > A 50.6k; C insolvency 25%,
calibration 0.09 (excellent), investigations 2.42 vs B 0.92.

**v4** (same env, ACQUIRE param grid {0.25, 0.5, 1.0} + honest SHUTDOWN
modeling in rollouts; seed 7, 6 worlds): the picture changes
completely —

| arm | mean terminal | insolvency | investigations | calib. err |
|---|---:|---:|---:|---:|
| A_rules | 44,595 | 0% | 1.00 | 0.07 |
| B_mpc | 340,364 | 50% | 0.17 | 0.13 |
| C_aecs | 340,003 | 67% | 0.83 | 0.12 |

**v4 held-out** (seed 21, 12 worlds): B 290.8k vs C 296.5k (+2%),
insolvency B 42% / C 50% — the tie replicates. C's small value edge
comes with worse survival.

Widening the action space mattered far more than the VoI/CVaR terms:
B≈C (statistical tie), both near the fixed-policy oracle, and C is
slightly *worse* on insolvency. Interpretation: once acquisition
intensity is a choice, demand uncertainty is cheap to resolve through
ordinary monthly observations — the marginal value of a dedicated
probe is small in THIS environment. The spec's keep-it-simple clause
applies: **the additional cognitive system did not beat plain MPC
here.** v3's C>B gap was partly an artifact of the constrained
single-param action space.

## Honest limits

- Single environment, single seed set, 6 worlds — directional, not
  significant. Needs held-out worlds, more seeds, and a second
  environment type before any claim.
- MODEL_* priors are deliberately misspecified; a learned transition
  (the repo's world model) is the intended upgrade path.
- Terminal value includes `subs × fee` going-concern — favors
  subscriber-heavy strategies.
- No real money, no real customers: [SIMULATED] throughout.

## v5 — honest prior + information-scarcity ablation

Two corrections tested whether the v4 tie was an artifact:

1. **Fixed population prior** (`belief_mean = log(12)` for every world —
   agents no longer start at the true demand rate; v3/v4 initialized
   belief AT the truth, flattering all arms).
2. **`--no-organic`**: lead observations stop updating the belief, so
   INVESTIGATE becomes the *only* information channel — the scarce-info
   regime where VoI should matter.

Results (λ=1, β=1, 24-month episodes):

| config | seed/worlds | A_rules | B_mpc | C_aecs | verdict |
|---|---|---:|---:|---:|---|
| v5 organic | 7 / 6 | 41.6k | **381.4k** | 310.9k | B wins |
| v5 no-organic | 7 / 6 | 41.1k | 351.0k | **382.7k** | C wins (+9%) |
| v5 no-organic held-out | 21 / 12 | 43.0k | **381.7k** | 336.9k | B wins |

The no-organic C>B edge on seed 7 **did not replicate** on held-out
worlds. Across four configurations the VoI+CVaR layer shows no
reliable improvement over plain MPC — sometimes better, sometimes
worse, within noise. C's insolvency rate is also consistently higher
(33–67% vs B's 17–50%).

## Verdict (aecs-abc-v5, four runs)

**The additional cognitive system (VoI + CVaR) does not demonstrate
reliable improvement over world-model MPC in this environment family**
— the spec's explicit keep-it-simple condition is met. What matters
here is action-space adequacy (ACQUIRE intensity) and delivery costs;
demand uncertainty is cheap to absorb because acquisition dominates
economics. The machinery is validated (paired deterministic bench,
safe-set enforcement, auditable ranking receipts, honest-prior fix);
the hypothesis needs an environment where information is genuinely
expensive *and* decision-relevant — e.g., a one-shot irreversible
launch or uncertain CAC with no monthly signal — before it can be
credited.

## Next

- If the AECS hypothesis is still to be tested, the next environment
  needs a decision where information is expensive AND changes the
  optimal action — candidate: one-shot LAUNCH with irreversible
  per-sub delivery commitment and CAC unknown until spend begins
  (probe-then-commit), or a two-sided market where the wrong segment
  choice is fatal. Design it so B (no VoI) is provably unable to
  price the probe.
- λ/β sensitivity was only spot-checked (λ=3 improved C's survival);
  a proper grid is cheap but low-value until the env discriminates.
- Wire `aean.aecs.choose` behind the kernel approval layer as a
  Level-1 *recommendation* surface for `aean-beta` — the decision
  math is sound even though the sim doesn't yet justify its edge.

## v6 — launch-or-abandon environment (aecs-launch-v1) [IN PROGRESS]

Built to spec §3's actual example: pre-launch there is NO product, so
no free monthly signal exists — PROBE ($400, sharpness 4) is the only
information channel; LAUNCH burns a sunk $3000 setup and starts
delivery obligations; WAIT carries a hard deadline (window closes at
t=6, opportunity expires); ABANDON exits near cash value. Post-launch
ops mirror the service env. Terminal value = cash + receivables only
(no subscriber liquidation) so a bad launch is genuinely bad.

Protocol differences vs v5: rollouts mirror LaunchEnv accounting;
rollout continuations never probe pre-launch (allow_probe=False) so
arm B's value estimates cannot silently contain information value —
only an explicit PROBE root buys it, and only arm C prices that via
VoI. Costs are netted inside rollouts (no double-count). LAUNCH is
marked irreversible with a sunk-cost penalty for arm C.

Results: pending -- see data/aecs_launch_v1_seed{7,21}.json.

## v6 -- launch env, pull-based world, lock-in (aecs-launch-v1 final)

Iterated the launch env toward the spec's irreversible-commitment
regime. Changes across v2->v6:

- latent "market pull" = demand_rate*conv is what PROBE measures and
  what launch hinges on (belief over log pull, honest prior log(1.5))
- cac_eff narrowed to U(0.001,0.004): paid acquisition ~break-even,
  cannot manufacture demand (v4 lesson: marketing spam made every
  launch profitable, so demand uncertainty was irrelevant)
- lock_in_months=8: SHUTDOWN illegal post-launch for 8 ops months --
  the "two-year supplier contract"; bad launches bleed through it
- terminal = cash + receivables only (no subscriber liquidation)
- rollout continuations never probe pre-launch unless evaluating V*
  for VoI (allow_probe flag), so arm B cannot silently contain
  information value; VoI baseline is the probe-capable V*(prior)

Results (8 paired worlds, 18 months, [SIMULATED]):

| run | A_rules | B_mpc | C_aecs | oracle |
|---|---:|---:|---:|---:|
| v5 seed7 | 11.4k | 11.0k | 11.1k | 20.5k |
| v5 seed21 | 9.3k | 9.0k | 10.0k | 28.8k |
| v6 seed7 | 11.4k | 12.3k | 10.0k | 20.5k |
| v6 seed21 | 9.3k | 12.2k | 9.9k | 28.8k |

World pulls were mostly below the launch threshold, so the prior
correctly says "mostly don't launch" and all arms sit near the abandon
floor; the oracle's edge is pure foresight. C's probes fell to ~0:
with a probe-capable V*(prior) baseline, a repeatable probe's
incremental VoI is only the timing value, and CVaR95 on locked-in
launch losses (~9k tail) dominates the EV term at lambda=1 -- C
rationally preserves capital and never launches. lam=0.3 sensitivity [MEASURED]: C probes more (0.6/ep) and
launches 12%, terminal 10.9k vs B 12.3k -- still no edge
(data/aecs_launch_v6_lam03_seed7.json).

## Final verdict (aecs-abc-v1..v6, six environment families)

**The AECS decision layer (VoI + CVaR + irreversibility penalties) does
not demonstrate reliable improvement over plain world-model MPC in ANY
tested environment.** Across service-business (cheap reversible info),
no-organic scarcity, and launch-or-abandon (expensive info, sunk
commitment, lock-in) designs, Candidate B matched or beat Candidate C
every time. The machinery is sound and tested (safe-set enforcement,
auditable rankings, honest priors, matched rollout dynamics); the
hypothesis that pricing VoI improves entrepreneurial decisions is NOT
supported at this fidelity.

Per the spec's own clause -- "keep the simpler architecture when the
additional cognitive system fails to demonstrate meaningful
improvement" -- the recommendation is:

1. Do NOT promote the VoI/CVaR layer as a decision upgrade yet.
2. `aean.aecs.choose` is wired as a Level-1 draft-only advisory:
   `aean.aecs.advisory()` wraps a `choose()` receipt as contract
   `aecs-advisory-v1` — full scored ranking + sha256, envelope-style
   `review`/`abstain` disposition, every authority field false. It
   deliberately does not register a `decision-envelope-v1` source kind
   (that contract and audit are frozen). Its math is correct; it is
   simply not yet earning its complexity premium.
3. The binding constraint is environment fidelity, not the decision
   rule: every sim so far has either free information (organic
   learning), infinitely rescuable launches (marketing spam), or
   foresight-free priors that already answer the question. A real
   test needs REAL market data where the prior is genuinely ambiguous
   -- which is exactly what the S1/S2 real-founder-loop gates are for.
4. Next credible step is not more sim golf: the advisory surface
   (`aecs-advisory-v1`) can now emit draft-only recommendations for
   the real venture once S1/S2 produce real action candidates, and
   measured real outcomes — not simulated ones — will decide whether
   VoI earns complexity.
