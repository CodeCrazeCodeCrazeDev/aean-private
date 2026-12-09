# DIL02/DIL03 continuation record (2026-12-09)
Parent research checkpoint a4338a25cf10bc8581e7785126254cc92f3c2fd4; DIL03 protocol 6cca28232fe353aa2fa9673080fb61107701ae63. Master remains 9b1991cf9de5fa3a1f3120e36abb22a203380a1d. 27 branches listed, no prior DIL02 result. Devin megaplan-v2 e4f4100 is README correction only. No production changes or expenditure.

DIL02 executed in CPU local runtime using NumPy port of frozen JS algorithm; original JS not directly replayed, numerical parity and independent replication outstanding. Dataset Git blob d39017f2f1ad2e70a4a854d17aada04d45608575; 731 consecutive dates and count=casual+registered verified on source. Transferred count projection verified n=731, sum=3292679, FNV1a=1977fdaf, SHA256 of counts.txt including newline 53b63bf505e240aa361bf86b87e5c1e9a10d4c653a94e71efa8ba7b3ce0c2b44. Original UCI bytes not verified. Seven expanding fits, 184 evaluation days July–December 2012. Five neural seeds, 200 Adam epochs. 1.984 seconds internal measured port runtime including bootstrap, not per model or owner's hardware. Cost units are simulated 4*shortfall+excess, not dollars or actual business outcomes.

| Arm | Cost | Shortage | Coverage |
|---|---:|---:|---:|
| rolling28 | 1385.277174 | 51.907609 | .831522 |
| weekday8 | 1637.760870 | 67.831522 | .831522 |
| knn30 | 1386.673913 | 140.798913 | .701087 |
| ridge_residual | 1233.641304 | 129.907609 | .733696 |
| linear_quantile | 1193.065217 | 78.500000 | .815217 |
| mlp_mean_residual | 1419.233696 | 184.521739 | .614130 |
| mlp_quantile | 1271.836957 | 136.695652 | .701087 |

Candidate vs strongest linear: cost +6.6025%, shortage +74.1346%, absolute reduction -78.771739, 99% paired 14-day circular block bootstrap interval [-228.152174,46.951087]. All five pairwise lower bounds <=0. Frozen proxy gate FALSE. Candidate rejected for promotion. DIL02 forecast-only ablation worse than quantile MLP; no full AEAN or pretrained comparison.

DIL03 ran after protocol commit: add past-28 empirical q80 of raw prediction residuals, first 28 days unchanged. Same consumed holdout; diagnostic not qualification. Full-period calibrated neural cost 1271.505435, shortage 104.038043, coverage .788043; calibrated linear cost 1217.543478, shortage 88.434783, coverage .793478. Post-warmup raw linear cost 1191.346154, shortage 70.878205, coverage .833333; calibrated neural cost 1227.282051, shortage 74.724359, coverage .820513. DIL03 screen FALSE; calibration improves neural service coverage, does not beat raw linear cost or shortage. Reject promotion.

Artifact SHA256: replay.py 95fb43a627d84f4849467f153967ce3c564e543599c32090d85b14fbc4a788f5; result.json (all predictions and weights) 65a22e0dee7c5028448ed8c0674b7fdfd3ec8df958d6e48a23026c9f2fedeece; calibrate.py 32eb98b1668e8e6474a397b1212e2cd4230dc57e97b798929561dda3049954cc; dil03_result.json 6446938a1948c1ea7379f1092343a74862488e984ad3201d0435e217a14b9f9d. Full files delivered as local conversation archive, not GitHub objects. GitHub original executable experiment.mjs and day.csv already pinned.

Next executable action: run original Node experiment against day.csv and compare all daily predictions to port; then acquire licensed UCI Online Retail II (https://archive.ics.uci.edu/dataset/502/online_retail_ii; CC BY 4.0), freeze chronological SKU-level train/dev/holdout with cancellations, missing data, stockout censoring and proxy cost assumptions documented. Test a statistical backbone + shared cross-SKU residual learner against strong statistical and pooled linear baselines; freeze primary cost and shortage thresholds, include independent replication and no production authority. No repeated tuning on DIL02 holdout. Dataset not yet acquired. No superior architecture or real business competence qualified.