# Architecture search space

| Family | Current evidence and eligibility |
| --- | --- |
| Feed-forward, gated, residual and mixture models | Keep as measured controls. The tested residual-to-ridge correction lost. The continuous mixture plus loop is the policy reference. |
| GRU, LSTM, explicit temporal state and selective state-space models | The existing GRU and explicit commitment variants missed their gates. Unmeasured variants require a new information or inductive-bias hypothesis. |
| Compact Transformers, KDA, MLA, sparse shared depth and adaptive recurrence | Source and tiny configurations verified in KL-EFM. Two-pass value failed the tested economic comparison. Integrating large backbones cannot answer the leaf-value question efficiently. |
| JEPA, action-conditioned latent predictors and multiscale objectives | Eligible when a frozen objective and same-resource control distinguish predictive representation from policy value. Existing source alone provides no qualification. |
| Entity slots, relational attention and graph economic models | Require a multi-entity held-out task with meaningful cross-entity signal. Changes here belong to a distinct experiment after the current mechanism is resolved. |
| Frozen pretrained provider plus economic heads | Snapshot, resource and authorization dependencies remain open. |

Prioritize separating leaf-value error from transition error. A longer search or broader model would confound both. Model-based value expansion documents this dependence on model reliability. MuZero offers a useful comparison for jointly learned reward and value, while Sutton's temporal-difference work motivates checking directly supervised continuation targets against the existing bootstrap. [Model-Based Value Expansion](https://arxiv.org/abs/1803.00101) · [MuZero](https://arxiv.org/abs/1911.08265) · [Learning to Predict by the Methods of Temporal Differences](https://doi.org/10.1007/BF00115009)
