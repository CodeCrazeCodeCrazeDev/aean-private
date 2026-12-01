# Recovery and publication verification

The GitHub review on December 1, 2026 preceded publication of the local KL-EFM branch. The recovered branch already contained these three commits:

| Commit | Recovered work |
| --- | --- |
| `7840b3d` | Source reconstruction, architecture diagrams, tiny CPU profiling and qualification records |
| `4b14df2` | Isolated scalar-ranker substitution and checkpoint-backed numerical measurements |
| `ad985fb` | Reproduction of Kimi economic-input validation gaps |

The reconciliation source remains `943e8eb5ac822e21d342b4c86d9260e309074557`. The recovered tip contains research records and standalone executable probes. Kimi and Loop Transformer remain separate model implementations. URI through SII have no verified implementation under this directive.

## Verification

- The expanded focused suite passed 160 tests. This includes the Kimi and Loop reference configurations, both Loop ablation harnesses and Constitution verification. Historical ablation training was not repeated.
- Both profiles reproduced the published parameter counts and cache and causal-prefix deltas. Timing varied between runs. The second measurements are retained alongside the original.
- Devin's unchanged selector reproduced five cache failures. A detached checkout with only the selector substituted passed all 45. Neither comparison worktree was merged.
- The economic input and scalar-ranker probes reproduced their previously recorded results.
- The mandatory offline suite and unresolved failures are recorded in the machine-readable evidence. NAR remains in remediation. The existing authority paths and Constitution pins match the reconciliation baseline.

[Commands](EXPERIMENT_PROTOCOLS.json) · [Results](EXPERIMENT_RESULTS.json) · [Qualification](QUALIFICATION_CERTIFICATES.json) · [Independent review packet](10_INDEPENDENT_REVIEW.md)
