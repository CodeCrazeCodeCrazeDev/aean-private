# Regression inputs and recovery boundary

The reviewed clean checkout contains no usable original copies of the inputs below. Searches covered the inspected workspace directories and the reachable local Git history. This does not establish absence from operator backups or remote artifact stores. Restore approved originals with their provenance, version and available digest. Locally generated substitutes cannot satisfy historical receipt evidence.

| Input | Current evidence and effect |
|---|---|
| `data/edgar_corpus.jsonl` | Absent. The historical episode corpus cannot be replayed. |
| `data/lm_docs.review.json` | Absent. The approved research data manifest cannot be verified. |
| `data/lm_baseline/stage0.pt` | Absent. Existing batched SFT regressions cannot load their pinned starting point. |
| `data/bakeoff_ckpt_19f.pt` | Absent. The forgetting suite still has a failed verification and four setup errors. |
| `data/economics/software_selection_economic_model_v1.json` | Absent. The economic model and master mandate remain unable to verify the original inputs. |
| `data/nanbeige4_1` | No approved local snapshot or tokenizer found. Full tokenizer and model fixture checks remain open. |
| `data/research-output/research-1.md`, `research-2.md` | Original research inputs for the frozen local-model corpus were unavailable. |
| `data/typed_s1_falsification.json` | Required historical falsification artifact absent. |
| AEAN-EB measured arm receipts | Declared originals such as `data/canonical_verdict.json`, `data/e1_merged.json`, `data/e4_merged.json` and `data/awi_mech_v2.json` were unavailable in the inspected locations. The current contract still fails. See its authoritative path list in `audit/aean_eb_v1.json`. |
| `site/` | Generated and Git-ignored. An existing local draft was present outside the clean checkout. The current tracked inputs can generate a fresh local draft. The fresh draft's digest and file inventory differ from the existing draft. |

The frozen-ID rejection test used to require `data/canonical_verdict.json` merely to exercise identifier mismatch. Source `a7c752de2426222a156a3a82113e68ea7ccc1ebe` uses a temporary labelled receipt, first checks matching identity, then verifies that the same artifact is rejected after changing the expected identity. The production validator, original AEAN-EB contract and current-contract assertion stay intact.

For the locally buildable site dependency, use a separate clean worktree and run:

```sh
python scripts/build_landing.py --venture aean-beta --out site
python -m pytest tests/test_goal_directives.py -q
```

The focused site verification passed nine checks after the local build. No deployment payload was prepared. The site is a current local draft, and its presence satisfies an artifact-path check only. It cannot establish customer outcomes, production readiness or historical byte identity.
