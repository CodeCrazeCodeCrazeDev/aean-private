# DIL04-PANEL / DIL05-PARTIAL result ledger — 2026-12-09
Parent abbc9c2; production master 9b1991c unchanged. DIL04 frozen protocol 04965e1; DIL05 diagnostic protocol d8cc108. Online Retail II official archive download blocked by DNS/network. Alternative Grunfeld public-domain investment panel from statsmodels 0.14.6; numpy 2.3.5, sklearn 1.8.0. 220 firm-years, 11 firms, 1935–1954; 99 train,44 dev,55 test,55 chronological OOF residuals. No spending.

DIL04 test MAE (log1p investment): pooled ridge .1607055560; residual ridge .1607055560; gated residual MLP .1607055560; mean change .1711998063; persistence .1858495348; direct MLP .2936756340. Both correction coefficients selected 0 on dev. Candidate improvement versus ridge 0, year-cluster 95% interval [0,0], no firm harm because identical predictions. Screen false, reject promotion. No convergence warnings; CPU fit/eval 0.662 s on chat runtime. Six inputs, eight hidden units, one output; 65 parameters per neural member. Five seeds. Historical revised annual observations not point-in-time audited; only five test years, no decision utility/causality claims.

DIL05 partial pooling diagnostic, same already-consumed DIL04 dev period; no 1950–54 targets used for this diagnostic. 55 validation observations 1941–45,44 diagnostic 1946–49. Selected local fraction .5 (validation MAE .216421865 vs pooled .231365153 and local .242347462). Diagnostic MAE pooled .193161379, local .273296812, blend .197777656, persistence .186512977, mean change .190581753. Blend 2.3899% worse than pooled, 27.6327% better than local; worst firm relative error increase 70.9594% (Goodyear); screen false, reject promotion. Firm errors are not stakeholder losses. No independent qualification.

Reproducibility package delivered in conversation, not committed as raw files. SHA256:
experiment.py 4f3111e81c573994655c381f6df4242e95864134b81ec57aa9aeeaf1694db8c9
panel.csv 3085a56560eb2506f02328f23c30c8055db8be4eafc1cf8dc22a0ee3b520853a
predictions.csv 7c9cf628336d796af4ef453917b8c6acd7d8508262ee3cc9e986d32e30fe511f
weights.json 25199ab2ce10719986a84a1e29a0131088927b4b0fbd779d61c10449c7627220
result.json 4317ca4c24f62679c7646e7cb25bff9ab2b9bc3b65013a6508898e38abb6eb3d
partial_pool.py 3bdb7d9810efa255e3d9a1d818a9f1a958e710325f2414c4904949957e94e5b0
partial_pool_result.json 663380e4f95e796c43847ace7b2222306ffb4673d9f7ddf5e17ea2c0494c02c4
partial_pool_predictions.csv 8932b32332d2303e9208da4f153fe6c74bbd38fff908f1b44efaf9b1ce708090

Next: stop tuning tiny consumed panels. Acquire Online Retail II (Chen 2012 DOI 10.24432/C5CG6D, CC BY 4.0) or another licensed large independent multi-entity panel; verify source and freeze new task, strong baselines, gates, holdout and resource limit. Prioritize data scale and genuine shared representation test, compare pooled linear and statistical hierarchical models, residual neural candidate and pretrained representation if feasible. Exact original DIL02 Node vs NumPy parity remains outstanding; not executed this cycle. Full AEAN controller, pretrained models and independent reviewer remain untested. No architecture qualifies.