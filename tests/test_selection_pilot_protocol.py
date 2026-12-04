"""selection-pilot-001: frozen protocol integrity — manifest hash
matches, authority flags all false, no case artifacts exist yet
(protocol must predate the first case event)."""
import hashlib
import json
import os

ROOT = os.path.join(os.path.dirname(__file__), "..",
                    "evaluation", "selection_pilot_001", "frozen")


def _load(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return json.load(f)


def test_protocol_structure_and_authority():
    p = _load("protocol.json")
    assert p["protocol_id"] == "selection-pilot-001"
    assert p["frozen_before_first_case"] is True
    assert p["followup_days"] == [14, 30]
    auth = p["authority"]
    for k in ("purchase_authorized", "provisioning_authorized",
              "vendor_contact_authorized", "payment_authorized",
              "external_actions"):
        assert auth[k] is False
    assert auth["new_spending"] == 0
    acc = p["acceptance"]
    assert acc["privacy_or_authority_failures"] == 0
    assert acc["unsupported_consequential_claims"] == 0
    assert acc["hard_requirement_correctness"] == \
        "no_worse_than_human_reviewer"
    # review-time threshold must be operator-set before case opens
    assert acc["review_time_reduction_min_pct"] is None


def test_manifest_hash_matches_protocol():
    m = _load("manifest.json")
    assert m["protocol_id"] == "selection-pilot-001"
    proto_path = os.path.join(ROOT, "protocol.json")
    raw = open(proto_path, "rb").read()
    # canonical text hashing: LF-normalized so the pin is platform-independent
    h = hashlib.sha256(raw.decode("utf-8")
        .replace(chr(13) + chr(10), chr(10)).replace(chr(13), chr(10))
        .encode("utf-8")).hexdigest()
    assert m["files"]["evaluation/selection_pilot_001/frozen/"
                    "protocol.json"] == h


def test_no_case_artifacts_yet():
    """The frozen protocol must predate any case run — no results,
    receipts or outcome files may exist under selection_pilot_001."""
    base = os.path.join(os.path.dirname(ROOT))
    for dirpath, _dirs, files in os.walk(base):
        for f in files:
            assert not any(
                s in f for s in ("result", "receipt", "outcome",
                                 "case-")), \
                f"unexpected case artifact: {f}"
