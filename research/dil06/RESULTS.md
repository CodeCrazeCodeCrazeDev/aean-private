# DIL06 global panel / DIL07 robust learning results
Date 2026-12-09. Parent 208b96b75b1849d24d2aa80ebc2d5ac374e3aa54. DIL06 frozen protocol 596cfc829431074160c5f11a8c3c12a3dfaf2347; DIL07 diagnostic protocol 0179a2321663f7681d8f09c445e86760bf7f12b3. Production master 9b1991cf9de5fa3a1f3120e36abb22a203380a1d unchanged. 28 branches listed before DIL06 branch creation; no newer DIL04/05 checkpoint. Online Retail II official archive curl fails DNS. Dataset substitution: installed Plotly Gapminder excerpt, 1704 rows, 142 countries, 1952–2007, source attribution https://www.gapminder.org/data/ ; R data reference https://cran.r-project.org/web/packages/gapminder/refman/gapminder.html ; not source-vintage independently audited. Research reference Montero-Manso & Hyndman 2021 arXiv:2008.00444. No spending.

## DIL06
535 training, 214 development, 214 known-country test, 70 held-country test. 35 countries held out by deterministic stratified hash, no held-country targets in train or dev. Only prior observations used as features. Two test dates 2002/2007. Five deterministic torch CPU seed members, no hyperparameter tuning; hierarchical candidate 230 parameters/member, shared ablation 145. MSE training, mean absolute log GDPpc growth error evaluation. No business decisions, no causal claims.
| Model | Seen | Unseen | Pooled |
|---|---:|---:|---:|
| zero | .155934 | .141955 | .152488 |
| last | .137423 | .098576 | .127848 |
| mean | .119671 | .090272 | .112424 |
| region mean | .119001 | .092566 | .112485 |
| ridge | .115163 | .093670 | .109865 |
| histboost | .130431 | .101590 | .123322 |
| shared | .122405 | .084343 | .113023 |
| hierarchical | .137256 | .111812 | .130984 |

Hierarchical relative error reduction vs best nonneural seen -19.18396%, 99% country cluster bootstrap absolute reduction CI [-.03635868,-.00830561]; unseen -23.86153%, CI [-.05583720,.00863672]. These intervals do not capture shared time shocks, only two dates; diagnostic only. Region error relative increase vs pooled-best ridge: Africa .321427, Americas .113466, Asia .022059, Europe .257922, Oceania -.205987. Gate FALSE; reject promotion. Shared ablation 6.57% lower unseen error vs strongest nonneural but worse seen and pooled; no qualification or post-hoc promotion. Measured CPU fit/predict times ridge .00174 s, histboost .05364 s, shared ensemble .51121 s, hierarchical ensemble .65226 s; not owner hardware or matched compute.

## DIL07
Alternate robust shared MLP SmoothL1 beta .1 versus MSE shared, ridge and Huber. Excluded 2002/07 outcomes; 428 train through 1982,107 dev 1987,214 seen and70 unseen diagnostic 1992/97; DIL06 dev already consumed, not independent. No threshold tuning.
| Model | Seen | Unseen | Pooled |
|---|---:|---:|---:|
| zero | .152414 | .132106 | .147408 |
| last | .165734 | .145412 | .160725 |
| mean | .153319 | .109280 | .142464 |
| ridge | .131438 | .104704 | .124849 |
| huber | .133308 | .102260 | .125655 |
| MSE shared | .134751 | .113388 | .129485 |
| robust shared | .140456 | .114295 | .134008 |
Robust error increase 6.8604% seen vs ridge, 11.7691% unseen vs Huber. Regional error increase vs pooled ridge: Africa 19.3929%, Americas 17.0779%, Asia -6.1693%, Europe -.6786%, Oceania 32.4179% (two countries only). Gate FALSE; reject promotion. No independent replication.

## Reproducibility
Full source, dataset, predictions, weights and results in conversation archive AEAN_DIL06_DIL07_reproducibility.zip; ZIP integrity verified. Raw artifacts not committed to GitHub; SHA256:
experiment.py 9f591fced9a3074e6c94a8c26c1e09de2e837a746566765cd908e460cce649fa
gapminder.csv 5983707fa24db77f86cebfc2d574b8b977e1ed8ea55cfa9c4c477af6a45be46b
predictions.csv 54a0e88b662c601efd1ff04026188ba19459a8f4c5668b1636dcdc4ab8dd3dcf
result.json 0946d31253de2d1abd813fca33981e436962ea14a3c9cb53f843d7afc70a5339
robust.py 4fb5cf75d61871951ff6bfee9c1e1bfaa59077c4f9eef1fc9b922604a0b6a4a6
robust_predictions.csv b0e87d2e1adf5e7a0dfc2d707615ef25c5595b3d8a0dce30fb45e1ba6bcc0322
robust_result.json beb33c89a2ba454573a3cff039ac4ef290344d6224fff28af51c73282221a2bf
robust_weights.json 9cad1abe5fbd6341da8bbba13f6ee2d2422352b447f00a04049b4a19cdcc457d
weights.json e0763e890e74b24a156a632fc1390c15e8573c2e2ac4a86ccaf8c4ceabfd0410
numpy 2.3.5, torch 2.10.0+cpu, sklearn 1.8.0. Re-run python experiment.py then python robust.py. Exact original DIL02 Node replay remains unresolved (local Node available but original source+dataset not materialized; do not assume parity). Full AEAN controller and pretrained foundation model remain untested in these experiments.

## Next action
Do not retune Gapminder. Prioritize a new licensed long-frequency multi-entity panel with sufficient independent time blocks and decision cost, ideally original UCI Online Retail II or another source with documented provenance. If data access remains blocked, prioritize exact DIL02 replay and audit actual AEAN controller via repository sources instead of inventing further proxy benchmarks. Investigate whether shared representation plus statistical baseline can improve selective predictions on independent data with abstention coverage controlled; freeze loss, data and thresholds before train. No architectural superiority or real-world entrepreneurial ability qualified. Production unchanged.