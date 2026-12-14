"""O-15: the file_snapshot guards detected foreign writes but left a
post-check/pre-write race — file_lock closes that window for
cooperating writers while the snapshot check remains the detection
layer underneath."""
import json
import os
import subprocess
import sys
import threading
import time

import pytest

from aean.memory import VentureWorkspace, file_lock, file_snapshot
from ops.providers import send_guard


def _ws(path):
    return VentureWorkspace(str(path), "v-lock", "svc")


def _append(path, claim):
    ws = _ws(path)
    return ws.add_evidence(claim, source_id="s",
                           observed_at="2024-01-01",
                           known_at="2024-01-02",
                           basis="reported_by_source")


def test_lock_serializes_threads_and_releases_on_exception(tmp_path):
    path = str(tmp_path / "state.json")
    order = []

    def holder():
        with file_lock(path):
            order.append("in")
            time.sleep(0.05)
            order.append("out")

    t = threading.Thread(target=holder)
    t.start()
    time.sleep(0.01)
    t0 = time.perf_counter()
    with file_lock(path):
        order.append("second")
    waited = time.perf_counter() - t0
    t.join()
    assert waited >= 0.04          # second acquire blocked on the holder
    assert order == ["in", "out", "second"]
    assert os.path.exists(path + ".lock")

    with pytest.raises(RuntimeError):
        with file_lock(path):
            raise RuntimeError("boom")
    with file_lock(path):          # released cleanly after the raise
        pass


def test_stale_detection_still_fires_between_objects(tmp_path):
    path = tmp_path / "v.jsonl"
    ws1 = _ws(path)
    ws2 = _ws(path)
    ws1.add_evidence("a", source_id="s", observed_at="2024-01-01",
                     known_at="2024-01-02", basis="reported_by_source")
    with pytest.raises(ValueError, match="changed on disk"):
        ws2.add_evidence("b", source_id="s", observed_at="2024-01-01",
                         known_at="2024-01-02", basis="reported_by_source")


def test_noncooperating_writer_is_still_detected(tmp_path):
    # a writer bypassing the lock can land between check and write for
    # itself — but the victim's snapshot check still catches it.
    path = tmp_path / "v.jsonl"
    _ws(path)
    ws = _ws(path)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps({"kind": "raw"}) + "\n")
    with pytest.raises(ValueError, match="changed on disk"):
        ws.add_evidence("b", source_id="s", observed_at="2024-01-01",
                        known_at="2024-01-02", basis="reported_by_source")


def test_concurrent_objects_chain_stays_valid(tmp_path):
    # N in-process writers on separate objects, each retrying on stale —
    # every append lands exactly once and the hash chain verifies.
    path = tmp_path / "v.jsonl"
    _ws(path)
    errors = []

    def writer(tag):
        for i in range(4):
            for _ in range(200):
                try:
                    _append(path, f"{tag}-{i}")
                    break
                except ValueError:
                    # stale snapshot OR a torn read while another writer
                    # was mid-append — reopen converges either way
                    time.sleep(0.002)
            else:
                errors.append(f"{tag}-{i} exhausted retries")

    threads = [threading.Thread(target=writer, args=(f"w{n}",))
               for n in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []

    reopened = _ws(path)  # __init__ verifies the loaded hash chain
    kinds = [e["kind"] for e in reopened.events]
    assert kinds.count("evidence") == 16
    claims = sorted(e["claim"] for e in reopened.events
                    if e["kind"] == "evidence")
    assert claims == sorted(f"w{n}-{i}" for n in range(4)
                            for i in range(4))


def test_cross_process_appends_chain_stays_valid(tmp_path):
    # two real processes appending with retry — the sidecar lock
    # serializes the check+write window across processes.
    path = tmp_path / "v.jsonl"
    _ws(path)
    script = (
        "import sys, time\n"
        "from aean.memory import VentureWorkspace\n"
        "path = sys.argv[1]\n"
        "for i in range(3):\n"
        "    for _ in range(200):\n"
        "        try:\n"
        "            ws = VentureWorkspace(path, 'v-lock', 'svc')\n"
        "            ws.add_evidence(sys.argv[2] + '-' + str(i),\n"
        "                source_id='s', observed_at='2024-01-01',\n"
        "                known_at='2024-01-02',\n"
        "                basis='reported_by_source')\n"
        "            break\n"
        "        except ValueError:\n"
        "            time.sleep(0.01)\n"
        "    else: sys.exit(2)\n")
    procs = [subprocess.Popen(
        [sys.executable, "-c", script, str(path), f"p{n}"],
        env={**os.environ, "PYTHONPATH": "."},
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for n in range(2)]
    for p in procs:
        assert p.wait(timeout=60) == 0

    reopened = _ws(path)
    claims = sorted(e["claim"] for e in reopened.events
                    if e["kind"] == "evidence")
    assert claims == sorted(f"p{n}-{i}" for n in range(2)
                            for i in range(3))


def test_send_state_cas_never_loses_an_update(tmp_path):
    # note_send's read->increment->CAS used to be able to silently lose
    # an update inside the check/write window; under the lock every
    # retry converges on the true count.
    private = tmp_path / "private"
    private.mkdir()
    now = time.time() - 5
    errors = []

    def sender():
        for _ in range(3):
            for _ in range(50):
                try:
                    send_guard.note_send(str(private), now=now)
                    break
                except RuntimeError as e:
                    if "changed on disk" not in str(e):
                        raise
            else:
                errors.append("exhausted")

    threads = [threading.Thread(target=sender) for _ in range(3)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []
    assert send_guard.sends_today(str(private), now=now) == 9


def test_send_state_replace_retries_transient_windows_lock(
        tmp_path, monkeypatch):
    """Windows sharing violations can be brief when a reader overlaps
    replace; a transient failure must not lose the safety-cap update."""
    private = tmp_path / "private"
    private.mkdir()
    real_replace = os.replace
    failures = []

    def flaky_replace(src, dst):
        if not failures:
            failures.append((src, dst))
            raise PermissionError(5, "Access is denied")
        return real_replace(src, dst)

    monkeypatch.setattr(os, "replace", flaky_replace)
    now = time.time() - 5
    send_guard.note_send(str(private), now=now)
    assert failures
    assert send_guard.sends_today(str(private), now=now) == 1


def test_journal_append_fails_closed_on_foreign_tail(tmp_path):
    # HashChainJournal had no snapshot guard at all: a second object
    # appending in between corrupted seq/previous_hash silently. Now the
    # tail check inside the lock fails closed — reopen, then append.
    from ops.long_horizon import HashChainJournal, verify_journal
    path = tmp_path / "run.journal.jsonl"
    j1 = HashChainJournal(path)
    j2 = HashChainJournal(path)
    j1.append("tick", n=1)
    with pytest.raises(ValueError, match="changed on disk"):
        j2.append("tick", n=2)
    j2 = HashChainJournal(path)          # reopen re-syncs the tail
    j2.append("tick", n=2)
    assert verify_journal(path)["valid"] is True
    assert [e["seq"] for e in j2.events] == [1, 2]


def test_waitlist_seen_update_is_serialized(tmp_path):
    # _note_seen's read-modify-replace had no CAS at all; concurrent
    # calls now converge under the lock instead of losing updates.
    from ops.waitlist import _note_seen, _seen
    private = str(tmp_path / "private")
    errors = []

    def noter(tag):
        for i in range(5):
            try:
                _note_seen(private, "v-1", f"{tag}-{i}", f"sha-{tag}-{i}")
            except Exception as e:  # noqa: BLE001 — surface, don't lose
                errors.append(f"{tag}-{i}: {e}")

    threads = [threading.Thread(target=noter, args=(f"n{n}",))
               for n in range(3)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []
    seen = _seen(private, "v-1")
    assert sorted(seen["source_ids"]) == sorted(
        f"n{n}-{i}" for n in range(3) for i in range(5))
    assert sorted(seen["email_shas"]) == sorted(
        f"sha-n{n}-{i}" for n in range(3) for i in range(5))


def test_atomic_replace_store_serializes_two_objects(tmp_path):
    # DisputeRegistry._persist (check -> tmp -> os.replace) runs the
    # whole window under the lock — a second object's persist still
    # fails stale, never silently clobbers.
    from ops.disputes import DisputeRegistry
    path = str(tmp_path / "disputes.json")
    a = DisputeRegistry(path)
    b = DisputeRegistry(path)
    a._persist()
    with pytest.raises(RuntimeError, match="changed on disk"):
        b._persist()


def test_cockpit_secret_mint_single_winner(tmp_path):
    """Concurrent first-hit secret mints must converge on ONE secret —
    under the unlocked read-mint-write each thread could mint its own
    and the last save won, invalidating sessions minted by the rest."""
    from cockpit.app import CockpitSettings, _serializer, _console_state

    settings = CockpitSettings(private_dir=str(tmp_path))
    secrets_seen = []
    barrier = threading.Barrier(8)

    def mint():
        barrier.wait()
        secrets_seen.append(_serializer(settings).secret_key)

    threads = [threading.Thread(target=mint) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(set(secrets_seen)) == 1
    assert (_console_state(settings)["session_secret"]
            == secrets_seen[0].decode())


def test_cockpit_rotation_never_loses_fields_under_contention(tmp_path):
    """A rotation racing a first-hit mint must leave a complete state:
    passphrase hash + session secret together. Unlocked, the mint's
    whole-dict save could land after the rotation's and drop the new
    passphrase — the rotation reported success while silently lost."""
    from cockpit.app import (CockpitSettings, _serializer,
                             rotate_console_passphrase, _console_state,
                             _hash_passphrase)
    import hmac

    for _ in range(6):
        d = tmp_path / f"r{_}"
        settings = CockpitSettings(private_dir=str(d))
        barrier = threading.Barrier(2)

        def rotate():
            barrier.wait()
            rotate_console_passphrase(settings, "rotated passphrase")

        def mint():
            barrier.wait()
            _serializer(settings)

        a, b = threading.Thread(target=rotate), threading.Thread(
            target=mint)
        a.start(); b.start(); a.join(); b.join()

        state = _console_state(settings)
        assert "passphrase_pbkdf2" in state, (
            "rotation's passphrase update was lost to a racing write")
        salt, want = state["passphrase_pbkdf2"].split("$", 1)
        assert hmac.compare_digest(
            _hash_passphrase("rotated passphrase", salt), want)
        assert len(state["session_secret"]) == 64
