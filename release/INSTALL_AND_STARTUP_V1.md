# AEAN V1 — installation and startup instructions

Status: [MEASURED] startup verified on the reference box (2026-12-03);
clean-venv install verification [NOT RUN] — see §4 caveat.

## 1. Requirements

- Python 3.11.x (reference: 3.11.15), Windows 10+ or Linux
- CPU-only operation; 8 GB RAM target environment
- ~2.5 GB disk for dependencies (torch CPU is the bulk), plus workspace
- No GPU required; no external services required for the operating loop

## 2. Install

```
python -3.11 -m venv .venv
.venv\Scripts\activate          # windows; source .venv/bin/activate on linux
pip install torch==2.14.1+cpu --index-url https://download.pytorch.org/whl/cpu
pip install -r release/requirements-v1.txt
```

`release/requirements-v1.txt` is the curated runtime dependency set derived
from static import analysis, pinned to the observed reference environment.
`requirements.lock.txt` remains the full observed freeze of the original
development machine and is NOT the install target.

Development verification additionally needs `pytest==9.1.0 pytest-timeout==2.4.0`.

## 3. Startup

```
PYTHONPATH=. python scripts/serve_cockpit.py --port 8765
```

- Binds 127.0.0.1 only; the server REFUSES a public interface by construction.
- First visit with no passphrase configured is the operator setup flow;
  the passphrase hash lives in `data/private/console.json` (gitignored).
- Phase A the cockpit is a read-only viewer; approvals are Phase B.
- Verified behavior [MEASURED 2026-12-03]: serves HTTP 303 redirect to the
  setup flow on first run; correct refusal on public bind attempt.

## 4. Verification

```
set PYTHONPATH=. && python -m pytest tests -p pytest_timeout --timeout 900 -q
```

Reference result [MEASURED 2026-12-04]: 2862 passed, 11 skipped, 0 failed
in 25m44s on the reference box (8 GB RAM, CPU-only). Use
`PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` and thread limits
(`OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1`) for isolation.

CAVEAT: a from-scratch clean-venv install of requirements-v1.txt has not yet
been executed (disk-resource blocked, torch ~1GB unpacked vs 676MB free).
Partial verification achieved [MEASURED 2026-12-04]: pip dry-run resolution
with --ignore-installed against PyPI + the pytorch cpu index resolves the
COMPLETE transitive closure (46 packages) with zero conflicts — every pin in
the spec exists and is mutually satisfiable, incl. torch-2.14.1+cpu (124MB
wheel confirmed on the cpu index). The spec is also verified by static import
closure over all production, application-layer (cockpit/awi/ontology),
scripts and eval code. What remains unverified is only the final physical
install + import smoke in a clean venv — a remaining packaging step, not a
known defect.

## 5. Operating mode notes

- Semantic provider: deterministic rules fallback is the V1 operating mode
  (both evaluated small providers failed the frozen capability contract —
  see release/w302/w303). No model download is required for operation.
- Neural planning: SUSPENDED research; not part of the V1 operating loop.
- External actions: none. The system prepares approval items only; the
  operator approves; nothing is sent, deployed or published by the agent.

## Clean-environment verification [MEASURED 2026-12-05]

Physical clean-venv verification COMPLETE (previously disk-blocked, unblocked when the
operator freed the C: drive to 8.4GB): fresh Python 3.11.15 venv, all 13 pinned packages
installed from the curated spec with zero conflicts; import chain clean; synthetic
lifecycle completed with valid replay; cockpit served HTTP 200 on localhost.
The verification caught one real spec defect: `python-multipart` is a genuine runtime
dependency (cockpit form handling) missing from the original curated spec — now pinned
at 0.0.27 per the observed lock. CPU-only confirmed (`torch.cuda.is_available()=False`).
