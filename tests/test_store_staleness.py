"""Stale-writer guards: a store loaded and then modified by another
writer on disk must refuse to persist, instead of silently clobbering
the intervening update (lost update). Same class as the ledger
chain-fork guard: detection, not locking — the operator reopens."""
import json
import os

import pytest

from aean.memory import VentureWorkspace, file_snapshot
from ops.work_orders import WorkOrderRegistry
from ops.skill_registry import SkillRegistry
from ops.settlement import SettlementLedger
from ops.role_policy import RolePolicyStore
from ops.quotes import QuoteRegistry
from ops.package_registry import PackageRegistry
from ops.org_identity import OrgDirectory
from ops.onboarding_records import OnboardingStore
from ops.manual_outcome import ManualOutcomeStore
from ops.disputes import DisputeRegistry
from ops.connectors import ConnectorRegistry
from ops.claim_graph import ClaimStore

STORES = [WorkOrderRegistry, SkillRegistry, SettlementLedger,
          RolePolicyStore, QuoteRegistry, PackageRegistry,
          OrgDirectory, OnboardingStore, ManualOutcomeStore,
          DisputeRegistry, ConnectorRegistry, ClaimStore]


def _write(path, doc):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(doc, f)


@pytest.mark.parametrize("cls", STORES, ids=lambda c: c.__name__)
def test_store_refuses_stale_persist(tmp_path, cls):
    path = str(tmp_path / "s.json")
    a = cls(path)
    # fresh registry over a missing file persists its contract doc
    if hasattr(a, "save"):
        a.save()
    else:
        a._persist()
    b = cls.load(path)
    # a third writer lands an update on disk behind b's back
    doc = json.loads(file_snapshot(path))
    doc["_external"] = True
    _write(path, doc)

    with pytest.raises(RuntimeError, match="changed on disk since"):
        if hasattr(b, "save"):
            b.save()
        else:
            b._persist()
    # the stale writer's doc must not have clobbered the update
    assert json.loads(file_snapshot(path)).get("_external") is True


@pytest.mark.parametrize("cls", STORES, ids=lambda c: c.__name__)
def test_store_persist_after_own_write_still_works(tmp_path, cls):
    """Sequential writes by the SAME instance are not stale: each
    persist refreshes the snapshot, so back-to-back commits succeed."""
    path = str(tmp_path / "s.json")
    a = cls(path)
    a.save() if hasattr(a, "save") else a._persist()
    a.save() if hasattr(a, "save") else a._persist()
    assert json.loads(file_snapshot(path))["contract"]


def test_venture_workspace_refuses_stale_append(tmp_path):
    path = str(tmp_path / "w.jsonl")
    ws1 = VentureWorkspace(path, "v", business_type="svc")
    ws2 = VentureWorkspace(path, "v", business_type="svc")
    ws2.add_evidence("pain", "s", "2024-01-01", "2024-01-02",
                     "observed")
    size = os.path.getsize(path)
    with pytest.raises(ValueError, match="changed on disk since open"):
        ws1.add_evidence("other", "s", "2024-01-01", "2024-01-02",
                         "observed")
    assert os.path.getsize(path) == size  # nothing was written


def test_send_guard_refuses_stale_counter(tmp_path):
    """note_send reads the counter then writes — a concurrent send
    between the two must not be silently overwritten."""
    from ops.providers import send_guard
    pd = str(tmp_path)
    send_guard.note_send(pd, now=1_700_000_000.0)
    snap = file_snapshot(send_guard._state_path(pd))
    st = send_guard._state(pd)
    # simulate the other writer landing first
    send_guard._save_state(pd, {"2026-12-01": {"n": 5}})
    with pytest.raises(RuntimeError, match="changed on disk"):
        send_guard._save_state(pd, st, expected=snap)


def test_imap_state_refuses_stale_watermark(tmp_path):
    from ops import inbound
    path = str(tmp_path / "imap-state.json")
    snap = file_snapshot(path)
    inbound._save_state(path, {"watermark": 7})
    with pytest.raises(RuntimeError, match="changed on disk"):
        inbound._save_state(path, {"watermark": 3}, expected=snap)
