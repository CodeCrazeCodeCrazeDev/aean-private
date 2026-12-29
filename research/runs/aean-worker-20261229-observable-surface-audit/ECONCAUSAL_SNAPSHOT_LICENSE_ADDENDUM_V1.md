# EconCausal frozen snapshot verification addendum

Date: 2026-12-29
Parent: OBSERVABLE_DECISION_SURFACE_AUDIT_V1.md
Status: METADATA AND LICENSE FILES INSPECTED; NO DATA ROWS DOWNLOADED OR EVALUATED.

Hugging Face repository: qwqw3535/econcausal-benchmark
Revision SHA: b812c182bb6c40bfa73631bb901b675ab39f1724
Last modified: 2026-10-14T04:47:11Z
Visibility: public
Dataset license metadata: cc-by-nc-4.0

Inspected the actual README.md, LICENSE_DATA.txt, LICENSE_SOFTWARE.txt, manifest.json and README_SOFTWARE.md through the Hugging Face connector. Exact file object IDs:
- README.md: 508c99dcd559ebb1e001af8e17bc511220e6a34b
- LICENSE_DATA.txt: b2a01c634a67959fac1ab691864c00e4f4d41208
- LICENSE_SOFTWARE.txt: a541339081e893e5242d4860c39d0a14590c2f32
- manifest.json: ec5bc89d84584b6523f08e0e2fd087e6458f16ef
- README_SOFTWARE.md: dc20eb51e8a17175bd5aabb7d7941f390a206cbf

## Frozen manifest

Release date 2026-10-13; anonymous snapshot revision 51ffd74c.
- causal_triplets/causal_triplets.jsonl: 10,490 rows; SHA256 cb8ebe480be466e1132fc39a7300488ca50ce142ea2b85b7a11fdeb453ceecf0
- tasks/task1_econ.jsonl: 947 rows; SHA256 cbb38339539019b41a86ce3d339c938c2c898542e9622d9584b844cfcf172bb6
- tasks/task1_finance.jsonl: 860 rows; SHA256 d44774774af79a72da0c7229cd0921e9f8d84bb8b8c174651551b35e523855c4
- tasks/task2.jsonl: 415 rows; SHA256 a31ed7e249a1afc333fcd5ae7c624ce4df603888030e513ca7bc0d4fed0c95dd
- tasks/task3.jsonl: 1,245 rows; SHA256 b0bf0777d441e444099531d0ed6c8ec8c3b1ae86fad7a1a5c479caab76a4f610
- Task 2 sign-mismatch pairs: 124; unique targets 273; target papers 178.
- Task 3 has three corrupted-reference variants per Task 2 pair.

The dataset card explicitly says the public GitHub repository's current May 26 revision is an older release; the October 13 HF snapshot defines this version. Do not mix the older 284-pair/852-variant files with this snapshot.

## Licensing decision

- Data files: CC BY-NC 4.0, confirmed by LICENSE_DATA.txt and card. This is non-commercial; it is not permission for commercial model training or use.
- Companion evaluator/templates: MIT, confirmed by LICENSE_SOFTWARE.txt. This license applies to the software, not the dataset.
- Underlying source papers remain rights-held by their authors/publishers; benchmark artifacts do not include the paper PDFs.
- The card's intended input is the exact question field only. Keep answer, expected_sign, paper metadata and Task 3 original_sign outside model inputs. Labels include literal string "None", not null.
- README_SOFTWARE.md says request preparation and scoring are offline and require no third-party packages; API inference is an optional explicit separate command. No API calls were made.

No dataset rows, JSONL files, source papers, model weights or code archive were acquired/executed. This is source/license/provenance verification only. No inference or training authorization is implied. EconCausal remains a non-commercial context-dependent sign-reasoning diagnostic, not an identified economic simulator or planning benchmark.
