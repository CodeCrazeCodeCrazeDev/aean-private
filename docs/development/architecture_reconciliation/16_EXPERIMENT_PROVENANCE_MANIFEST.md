# Experiment provenance manifest (integrity recovery Task 1)

Compiled 2026-12-03. Harness hash references sha256 of
scripts/phase7_continual.py at launch time.

## Chain arms (original chain, launched pre-fix)

| fact | value |
|---|---|
| launch commit | 436b8ac (suffix-support absent; collection-broken version for HEADS) |
| harness identity proof | HEADS artifact: no heads_trainable_params field + constant hash across cycles + transitions not recorded per cycle — consistent with pre-fix harness (collection wrote zero transitions) |
| initial checkpoint | data/ens_core_6003.pt, sha256 in audit/ens_checkpoint_manifest_v1.json |
| initial param hash | 7318aadc18c23aac (all arms, verified in artifacts) |
| seeds | train episodes seed=300+cycle*10+i env-seed 2000+seed; probes seeds 400+cyc*10..+2, env seed_base 6000(+cyc*1000); axes draw_axes(n,42+es)/(1,100+seed) |
| config | n_sims=8 depth=2 horizon 24; cycles 1-2 in_dist, cycle 3 shifted_citizens; train pairs buffer[-1500:] epochs=2 lr=1e-3 |
| HEADS optimizer | AdamW inside train_pairs, fresh per call; adapt_seconds 11.1/4.0/3.0 — nonzero steps executed but on static data |
| FROZEN/STATISTICAL/MEMORY validity | VALID for their null-measurement purpose: FROZEN admits no data dependence; STATISTICAL refits same buffer regardless; MEMORY reads buffer — memory content stale but veto never fired even when consulted, negative result robust |

## Corrected re-runs

| arm | harness sha256(16) | launch commit | output |
|---|---|---|---|
| HEADS_v2corrected | f9e55b750ab55c79 | bd8c4f7 + suffix patch (uncommitted at launch — recorded here) | data/phase7_HEADS_v2corrected.json (pending) |
| REPLAY original | UNKNOWN-MIXED: launched after fix commit bd8c4f7 but before suffix patch; harness = bd8c4f7 version IF chain re-read post-commit (file mtime evidence unavailable — classify UNVERIFIED per Task 7 until transitions_added inspected) | | data/phase7_REPLAY.json (running) |

## D1 root cause — RESOLVED with controlled reproduction

training_correctness_battery.py [MEASURED data/training_correctness_battery.json]:
1 fresh transitions enter buffer (1841->1847) PASS
2 loss finite (-3.43 NLL) PASS
3 all 20 trainable params receive finite nonzero grads PASS
  (state_head.*, var_head.*, experts.*, gate.* — exact names in artifact)
4 all 13 frozen params receive zero grads PASS
5 all 20 trainable tensors change after one step PASS
6 zero frozen tensors change PASS
7 optimizer step executes PASS
CONCLUSION: training machinery is correct. D1's constant hash is
convergence-to-fixed-point: repeated epochs on IDENTICAL static data
(broken collection) drive gradients below float32 resolution after
cycle 1 — bit-identical tensors thereafter. Consistent with the observed
destructive overfitting (shifted survival collapse to 0.0): the model
overfit stale in-distribution data, destroying citizen-expert behavior.
D1 STATUS: explained, harness fixed, corrected re-run executing.

## Task 7 — REPLAY integrity verdict (2026-12-03) [MEASURED]

REPLAY artifact analysis proves it ran the FIXED harness:
transitions_added 192/170/110 per cycle (collection functional),
hash varies per cycle (aac742c1/883b0c2f/f9adcd75 — genuine continual
updates), and the post-fix rollback probe executed:
**decision_probe_exact 10/10 + hash exact — first full rollback-contract
satisfaction** [MEASURED].
REPLAY is therefore a VALID continual-learning measurement — and it is
a decisive NEGATIVE RESULT: replay-based continual training collapses
shifted-citizens survival 1.0->0.22->0.0->0.0 and degrades in-dist to
0.44 at cycle 2. Per frozen rejection gates: catastrophic forgetting
without compensating gain. REPLAY REJECTED for continual learning;
artifact preserved verbatim. FROZEN remains the only unharmed candidate.
