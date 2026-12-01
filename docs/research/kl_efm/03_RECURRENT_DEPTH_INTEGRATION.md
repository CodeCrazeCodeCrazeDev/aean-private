# Recurrent depth integration

**Proposed.** Start at Kimi tiny scale. Compare an unchanged baseline with a one-pass identity control, a two-pass shared middle block, and an untied compute-matched control. Isolate KDA temporal state and MLA KV by execution pass. Keep the existing attention and MoE mechanisms. Defer sparse-bank integration until parity passes. Test repeated-call isolation, full versus streaming agreement, future-prefix perturbations and gradient flow before measuring task quality. The experiment is unregistered and has no results.
