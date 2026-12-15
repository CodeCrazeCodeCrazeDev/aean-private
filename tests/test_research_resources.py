"""Tests for resource preflight/checkpoint utilities."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

from ops.research_resources import JsonCheckpoint, ResearchResourceLock, \
    ResourceLockError, atomic_write_json, preflight, resource_snapshot, \
    scan_disposable_artifacts, set_process_memory_limit


def test_resource_snapshot_has_measured_fields():
    snap = resource_snapshot()
    assert snap["ram_total_bytes"] > 0
    assert snap["ram_available_bytes"] >= 0
    assert snap["disk_free_bytes"] >= 0
    assert snap["logical_cpus"] >= 1
    assert "cuda_available" in snap


def test_preflight_reports_violations_for_impossible_requirements():
    report = preflight(min_ram_available_bytes=10**15,
                       min_disk_free_bytes=10**15,
                       max_ram_used_percent=None)
    assert report["ok"] is False
    kinds = {v["kind"] for v in report["violations"]}
    assert "insufficient_available_ram" in kinds
    assert "insufficient_free_disk" in kinds


def test_memory_limit_reports_platform_support_without_throwing():
    out = set_process_memory_limit(1024**3)
    assert "supported" in out
    assert "requested_bytes" in out


def test_atomic_write_and_checkpoint_roundtrip(tmp_path):
    target = tmp_path / "artifact.json"
    digest = atomic_write_json(target, {"x": 1})
    assert target.exists()
    assert len(digest) == 64
    assert not list(tmp_path.glob("*.tmp-*"))
    ckpt = JsonCheckpoint(tmp_path / "run.checkpoint.json", "exp-test")
    ckpt.save({"done": ["row1"]}, complete=False)
    env = ckpt.load()
    assert env["complete"] is False
    assert ckpt.load_state() == {"done": ["row1"]}
    ckpt.save({"done": ["row1", "row2"]}, complete=True)
    assert ckpt.is_complete() is True


def test_atomic_write_checkout_crlf_digest_matches_raw_bytes(tmp_path):
    target = tmp_path / "artifact-crlf.json"
    digest = atomic_write_json(target, {"x": 1}, checkout_crlf=True)
    raw = target.read_bytes()
    assert raw.count(bytes([13, 10])) == raw.count(bytes([10]))
    assert digest == hashlib.sha256(raw).hexdigest()


def test_checkpoint_rejects_experiment_mismatch(tmp_path):
    path = tmp_path / "run.checkpoint.json"
    JsonCheckpoint(path, "a").save({"x": 1})
    with pytest.raises(ValueError):
        JsonCheckpoint(path, "b").load()


def test_lock_excludes_second_holder_and_releases(tmp_path):
    lock_path = tmp_path / "memory-heavy.lock"
    first = ResearchResourceLock(lock_path, "test")
    first.acquire()
    second = ResearchResourceLock(lock_path, "test")
    with pytest.raises(ResourceLockError):
        second.acquire()
    assert first.release() is True
    second.acquire()
    assert second.release() is True


def test_disposable_scan_reports_temp_files_without_deleting(tmp_path):
    (tmp_path / "x.tmp").write_text("junk", encoding="utf-8")
    (tmp_path / "important.json").write_text("{}", encoding="utf-8")
    out = scan_disposable_artifacts(tmp_path)
    assert out["candidate_count"] == 1
    assert out["deleted"] is False
    assert (tmp_path / "x.tmp").exists()


def test_cli_measure_outputs_json():
    proc = subprocess.run(
        [sys.executable, "scripts/resource_preflight.py", "measure"],
        cwd=Path(__file__).resolve().parents[1], text=True,
        capture_output=True, check=True)
    out = json.loads(proc.stdout)
    assert out["schema"] == "research-resource-snapshot-v1"
