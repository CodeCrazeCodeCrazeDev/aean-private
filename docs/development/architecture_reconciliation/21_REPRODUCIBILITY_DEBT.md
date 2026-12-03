# Reproducibility debt register [REPO 2026-12-04]

R1. train_pairs uses torch.randperm WITHOUT seed control
    (ops/unified_core.py:160) — identical training invocations produce
    different models across runs. All continual-learning outcomes are
    draws from a stochastic training process, not deterministic results.
R2. distributional_imagination=True samples imagination during search;
    torch RNG is never seed-controlled in harness collection or eval —
    paired eval seeds control environments but not trajectory noise.
R3. Consequence: single-run survival differences (n=9) confound
    environment difficulty, sampling noise, and training stochasticity.
    REPLAY/HEADS collapse measurements are single draws. Destruction
    magnitudes require replication distributions, not point results.
R4. HEADS_v2 and REPLAY produced identical survival sequences across
    cycles — consistent with behaviorally near-identical models (both
    train transition-only on the same window) evaluated on fixed
    per-cycle environment seeds; NOT independent confirmations.
R5. Mitigation protocol for future experiments: torch.manual_seed at
    process start with logged seeds; training-seed as a declared
    experimental factor; eval variance estimated by repeated measurement
    of the FROZEN arm before any cross-arm comparison is interpreted.
