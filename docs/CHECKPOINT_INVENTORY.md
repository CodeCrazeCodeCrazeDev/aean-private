# Checkpoint inventory + model-vs-rules verdict (as of 34e98ca)

## Trained weights on disk

| Checkpoint | Params | Trained on | Dated | Withheld-case result |
|---|---|---|---|---|
| bakeoff_ckpt.pt | ~2.15M (KDA backbone + heads) | env episodes, bakeoff corpus | Oct 13 | PUCT beats rules only under ToM (0.75 vs 0.31); ties in-dist; collapses under citizens (0.06 vs 0.38) |
| bakeoff_ckpt_19f.pt / ckpt_19f.pt | ~2.15M | same + 19-field variant | Oct 14 | same profile |
| ranker_v2.pt / ranker_v3.pt | ~105k GRU | obs+action sequences | Oct 24 | v2: DEMOTED — falsifier hit. v3: promoted on 9 episodes, weak n |
| ranker_defer_frozen.pt | ~105k GRU | same, frozen eval protocol | Oct 24 | **lost to rules on withheld seeds** (below) |

## Withheld-case comparison (ranker_defer, eval_seeds 290001/291001 — frozen weights, separate train seed)

| Regime | Rules | GRU ranker | Verdict |
|---|---|---|---|
| in_distribution | 0.92 | 0.67 | rules win |
| shifted_tom | 0.83 | 0.50 | rules win |
| shifted_citizens | 0.58 | 0.58 | tie |
| shifted_both | 0.50 | 0.50 | tie |

E3's earlier ToM edge (0.75 vs 0.31) does not replicate under the
frozen-checkpoint withheld-seed protocol — the strongest clean
comparison available says **no learned checkpoint beats rules**.

## Decision (per the predeclared stop rule)

Nothing learned beats rules by ≥0.15 survival in any regime on
withheld cases → the learned-core line stops. Operating policy stays
rules + VoI probe. The checkpoints are kept as experiment artifacts
with their evaluation history — not as production weights.

## Improvement path (from the three options)

1. **Better evidence handling** — chosen. The ops layer (scoped
   memory, receipts, premise staleness, monitors) is where measurable
   reliability is still being built. This is unglamorous and is the
   honest next dollar.
2. **Existing pretrained model** — defensible only for drafting /
   research (with provider audit + budget caps), never as the
   decision core on this laptop.
3. **Targeted training** — not justified. The withheld evidence says
   the current learned components don't beat rules; more compute on
   the same formulation repeats the loss.
