# Research Runtime — Stage 1

A small Python 3.11-compatible SQLite queue for deterministic, approved research jobs.

## Safety boundary

This package is queue infrastructure only. It does not execute commands, call an LLM, access credentials, connect to a broker, deploy software, or promote research candidates. Only allowlisted project and task-kind labels are accepted. A future executor must use a fixed command registry; task payloads must never be interpreted as shell commands.

## Local verification

From the repository root:

```powershell
python -m unittest discover -s tests -p "test_research_runtime.py" -v
```

## Current limitations

- Stage 1 does not start a background worker or install a Windows Scheduled Task.
- Lease times use the local system clock; significant clock changes require operator review.
- SQLite is intended for one local host and a low-concurrency worker pool, not distributed multi-host coordination.
- The event table is operational history, not tamper-proof evidence storage.
- CPU and memory limits are not enforced here; they belong to the Stage 2 executor.
- No job is run merely because it is submitted. A separately reviewed executor is required.

Do not use this queue for trading orders or production actions.
