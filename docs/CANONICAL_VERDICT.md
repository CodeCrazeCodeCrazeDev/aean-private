# Canonical protocol rerun — final verdict (data/k3_canonical.log, 2026-11-03)

Frozen protocol: 4 seeds x 4 tables x horizon 20, K3-enabled backbone
(SiTU + quantile balancing + attention residuals all on).

| Policy | Survival | Return |
|---|---|---|
| rules | 0.38 +/- 0.16 | +0.12 |
| env_oracle | 0.94 | +8.11 |
| puct (K3 backbone) | **0.06** | -0.71 |
| voi_probe | 0.38 | +0.10 |
| puct_gru | **0.00** | -0.70 |

## Verdict (run's own words)

"NO learned policy beat the rules baseline on survival. At current
world-model fidelity, search inside the learned model adds no
measurable advantage — the bottleneck is model quality, not search
depth."

Circularity check: puct shifted advantage +0.44, -0.31, -0.31 — the
apparent ToM edge was partly the WM planning inside its own training
sim.

## Decision

- Rules + VoI remain the operating policy — standing, now confirmed
  on the fully-K3-enabled backbone.
- Learned checkpoints stay experiment artifacts (docs/CHECKPOINT_INVENTORY.md).
- The citizens wall is the identified weakness: every learned policy
  dies there (0.00-0.06 survival vs rules 0.38). A citizens fix is a
  measured next experiment, not an architecture assumption.
- env_oracle headroom +18.62 remains real and uncaptured.
