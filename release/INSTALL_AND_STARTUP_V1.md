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

CAVEAT [NOT RUN]: a from-scratch clean-venv install of requirements-v1.txt
has not yet been executed (torch download ~200MB on a disk-constrained box);
the curated spec is verified by static import closure over all production,
application-layer (cockpit/awi/ontology), scripts and eval code, but not yet
by a clean install. This is a remaining packaging verification step, not a
known defect.

## 5. Operating mode notes

- Semantic provider: deterministic rules fallback is the V1 operating mode
  (both evaluated small providers failed the frozen capability contract —
  see release/w302/w303). No model download is required for operation.
- Neural planning: SUSPENDED research; not part of the V1 operating loop.
- External actions: none. The system prepares approval items only; the
  operator approves; nothing is sent, deployed or published by the agent.
