"""Resource measurement, preflight, locking and atomic checkpoint utilities.

Research experiments in this repository run on a memory-constrained CPU-only
workstation.  These helpers make resource posture explicit before training,
provide a cross-process advisory lock for memory-heavy work, and write
resumable JSON checkpoints atomically.  They do not authorize compute and do
not delete evidence.
"""
from __future__ import annotations

import json
import os
import time
import uuid
from pathlib import Path

import psutil


def resource_snapshot(path: str | os.PathLike = ".") -> dict:
    """Return measured RAM, disk and CPU posture for the filesystem at path."""
    root = Path(path).resolve()
    vm = psutil.virtual_memory()
    du = psutil.disk_usage(str(root.anchor or root))
    try:
        usable_cpus = len(os.sched_getaffinity(0))  # type: ignore[attr-defined]
    except (AttributeError, OSError):
        usable_cpus = psutil.cpu_count(logical=True) or 1
    return {
        "schema": "research-resource-snapshot-v1",
        "measured_at_unix": time.time(),
        "path": str(root),
        "ram_total_bytes": int(vm.total),
        "ram_available_bytes": int(vm.available),
        "ram_used_percent": float(vm.percent),
        "disk_total_bytes": int(du.total),
        "disk_free_bytes": int(du.free),
        "disk_used_percent": float(du.percent),
        "logical_cpus": int(psutil.cpu_count(logical=True) or 1),
        "usable_cpus": int(usable_cpus),
        "cpu_percent_1s": float(psutil.cpu_percent(interval=0.1)),
        "cuda_available": _cuda_available(),
        "thread_env": {
            key: os.environ.get(key)
            for key in ("OMP_NUM_THREADS", "MKL_NUM_THREADS",
                        "OPENBLAS_NUM_THREADS")
        },
    }


def _cuda_available() -> bool:
    try:
        import torch
        return bool(torch.cuda.is_available())
    except Exception:
        return False


def preflight(path: str | os.PathLike = ".", *,
              min_ram_available_bytes: int = 256 * 1024**2,
              min_disk_free_bytes: int = 128 * 1024**2,
              max_ram_used_percent: float | None = 97.0) -> dict:
    """Check resource requirements and return a machine-readable report."""
    snap = resource_snapshot(path)
    violations = []
    if snap["ram_available_bytes"] < min_ram_available_bytes:
        violations.append({
            "kind": "insufficient_available_ram",
            "measured_bytes": snap["ram_available_bytes"],
            "required_bytes": int(min_ram_available_bytes),
        })
    if snap["disk_free_bytes"] < min_disk_free_bytes:
        violations.append({
            "kind": "insufficient_free_disk",
            "measured_bytes": snap["disk_free_bytes"],
            "required_bytes": int(min_disk_free_bytes),
        })
    if max_ram_used_percent is not None and \
            snap["ram_used_percent"] > max_ram_used_percent:
        violations.append({
            "kind": "memory_pressure_above_limit",
            "measured_percent": snap["ram_used_percent"],
            "limit_percent": float(max_ram_used_percent),
        })
    return {
        "schema": "research-resource-preflight-v1",
        "ok": not violations,
        "violations": violations,
        "snapshot": snap,
    }


def set_process_memory_limit(max_bytes: int) -> dict:
    """Set an address-space limit where the platform exposes RLIMIT_AS.

    Windows does not provide a stdlib equivalent, so this function reports
    unsupported rather than pretending enforcement exists.
    """
    try:
        import resource
    except ImportError:
        return {
            "supported": False,
            "reason": "resource module unavailable on this platform",
            "requested_bytes": int(max_bytes),
        }
    if not hasattr(resource, "RLIMIT_AS"):
        return {
            "supported": False,
            "reason": "RLIMIT_AS unavailable",
            "requested_bytes": int(max_bytes),
        }
    soft, hard = resource.getrlimit(resource.RLIMIT_AS)
    new_soft = int(max_bytes)
    if hard not in (resource.RLIM_INFINITY, -1) and new_soft > hard:
        return {
            "supported": False,
            "reason": "requested soft limit exceeds hard limit",
            "requested_bytes": int(max_bytes),
            "hard_limit_bytes": int(hard),
        }
    resource.setrlimit(resource.RLIMIT_AS, (new_soft, hard))
    return {
        "supported": True,
        "requested_bytes": int(max_bytes),
        "previous_soft_bytes": int(soft),
        "hard_limit_bytes": int(hard),
    }


def atomic_write_json(path: str | os.PathLike, payload: dict, *, checkout_crlf: bool = False) -> str:
    """Atomically write JSON to path and return its sha256 hex digest."""
    import hashlib
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(target.name + f".tmp-{os.getpid()}-{uuid.uuid4().hex}")
    text = json.dumps(payload, indent=2, sort_keys=True)
    if checkout_crlf:
        data = (text.replace("\n", "\r\n") + "\r\n").encode("utf-8")
    else:
        data = text.encode("utf-8") + b"\n"
    with open(tmp, "wb") as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, target)
    return hashlib.sha256(data).hexdigest()


class JsonCheckpoint:
    """Small atomic JSON checkpoint for resumable experiments."""

    def __init__(self, path: str | os.PathLike, experiment_id: str):
        self.path = Path(path)
        self.experiment_id = experiment_id

    def save(self, state: dict, *, complete: bool = False) -> str:
        envelope = {
            "schema": "research-json-checkpoint-v1",
            "experiment_id": self.experiment_id,
            "complete": bool(complete),
            "updated_at_unix": time.time(),
            "state": state,
        }
        return atomic_write_json(self.path, envelope)

    def load(self) -> dict | None:
        if not self.path.exists():
            return None
        with open(self.path, encoding="utf-8") as fh:
            envelope = json.load(fh)
        if envelope.get("schema") != "research-json-checkpoint-v1":
            raise ValueError("not a research-json-checkpoint-v1 file")
        if envelope.get("experiment_id") != self.experiment_id:
            raise ValueError("checkpoint experiment_id mismatch")
        return envelope

    def load_state(self) -> dict:
        envelope = self.load()
        return {} if envelope is None else dict(envelope.get("state", {}))

    def is_complete(self) -> bool:
        envelope = self.load()
        return bool(envelope and envelope.get("complete"))


class ResourceLockError(RuntimeError):
    """Raised when a memory-heavy resource lock is already held."""


class ResearchResourceLock:
    """Advisory cross-process lock file for memory-heavy research work."""

    def __init__(self, path: str | os.PathLike, name: str):
        self.path = Path(path)
        self.name = name
        self.token = uuid.uuid4().hex
        self.acquired = False

    def acquire(self, *, stale_after_seconds: float = 3600.0) -> dict:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "schema": "research-resource-lock-v1",
            "name": self.name,
            "pid": os.getpid(),
            "token": self.token,
            "created_at_unix": time.time(),
        }
        try:
            fd = os.open(str(self.path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            existing = self._inspect_existing()
            if existing.get("stale_recoverable"):
                self.path.unlink()
                return self.acquire(stale_after_seconds=stale_after_seconds)
            raise ResourceLockError(
                f"memory-heavy research lock already held: {self.path}; "
                f"holder={existing}") from None
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, sort_keys=True)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
        self.acquired = True
        return payload

    def _inspect_existing(self) -> dict:
        try:
            with open(self.path, encoding="utf-8") as fh:
                payload = json.load(fh)
        except Exception as exc:
            return {"unreadable": True, "error": str(exc),
                    "stale_recoverable": False}
        pid = payload.get("pid")
        age = time.time() - float(payload.get("created_at_unix", 0) or 0)
        pid_exists = bool(isinstance(pid, int) and psutil.pid_exists(pid))
        return {
            "holder_pid": pid,
            "holder_pid_exists": pid_exists,
            "age_seconds": age,
            "stale_recoverable": bool((not pid_exists) and age > 1.0),
        }

    def release(self) -> bool:
        if not self.acquired:
            return False
        try:
            with open(self.path, encoding="utf-8") as fh:
                payload = json.load(fh)
            if payload.get("token") == self.token:
                self.path.unlink()
        finally:
            self.acquired = False
        return not self.path.exists()

    def __enter__(self):
        self.acquire()
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False


def scan_disposable_artifacts(root: str | os.PathLike = "data") -> dict:
    """Report transient generated files without deleting them.

    Only unambiguous temporary suffixes are candidates. Evidence artifacts,
    checkpoints and partial-result JSON files are not marked disposable merely
    because they live under data/.
    """
    rootp = Path(root)
    suffixes = (".tmp", ".part", ".pyc")
    candidates = []
    total = 0
    if rootp.exists():
        for dirpath, dirnames, filenames in os.walk(rootp):
            dirnames[:] = [d for d in dirnames if d != ".git"]
            for name in filenames:
                lower = name.lower()
                if lower.endswith(suffixes) or ".tmp-" in lower:
                    p = Path(dirpath) / name
                    try:
                        size = p.stat().st_size
                    except OSError:
                        continue
                    total += size
                    candidates.append({
                        "path": str(p),
                        "size_bytes": int(size),
                        "reason": "temporary_suffix",
                    })
    return {
        "schema": "research-disposable-scan-v1",
        "root": str(rootp),
        "candidate_count": len(candidates),
        "candidate_bytes": int(total),
        "candidates": candidates,
        "deleted": False,
        "note": "operator disposition required before deletion",
    }
