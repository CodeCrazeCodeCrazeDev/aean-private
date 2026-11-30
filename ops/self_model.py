"""UEIA A11 — persistent, empirical self-model.

A canonical, versioned record of what the system *measures* about itself:
capability verdicts, hardware/resource constraints, authorization scope and
open weaknesses. Derives ONLY from capability tests, execution receipts and
measurement artifacts — never from generated self-assessment prose.

Stored under a reserved kernel venture ("aean-system-self") so it reuses the
single-writer, versioned artifact path from ops/business_state.py.

Decides: solve directly / gather information / use a tool / run an
experiment / request the operator / abstain — based on recorded capability,
not confidence.
"""

import hashlib
import json
import time

SELF_VENTURE = "aean-system-self"
LOCATOR_PREFIX = "self_state:"
SOURCE_ID = "self-model-materialization"

EVIDENCE_LABELS = {"measured", "repo", "user", "est", "not_run"}


def validate_capability(name: str, entry: dict) -> dict:
    """Fail-closed: a capability claim without a recognized evidence
    label is recorded as unmeasured, never silently trusted."""
    label = str(entry.get("evidence_label", "not_run")).lower().strip("[]").split()[0]
    status = entry.get("status", "unmeasured")
    if label not in EVIDENCE_LABELS:
        label, status = "not_run", "unmeasured"
    return {"status": status,
            "evidence_label": label,
            "source": entry.get("source", "unspecified"),
            "scope": entry.get("scope", ""),
            "limits": list(entry.get("limits", []))}


def build_self_model(capabilities: dict, constraints: dict | None = None,
                     authorization_scope: dict | None = None,
                     open_weaknesses: list | None = None) -> dict:
    caps = {name: validate_capability(name, e)
            for name, e in capabilities.items()}
    return {
        "record_type": "self_model",
        "generated_at": time.time(),
        "capabilities": caps,
        "constraints": constraints or {},
        "authorization_scope": authorization_scope or {},
        "open_weaknesses": list(open_weaknesses or []),
        "decision_rule": {
            "solve_directly": "capability status=qualified AND evidence_label=measured",
            "gather_or_experiment": "capability partial AND a frozen eval exists",
            "request_operator": "status=blocked_external",
            "abstain": "status=unmeasured or no qualifying provider",
        },
    }


def materialize(kernel, self_model: dict, agent_id: str | None = None) -> dict:
    """Store the self-model as the next canonical versioned artifact."""
    row = kernel.db.execute(
        "SELECT id FROM ventures WHERE name=?", (SELF_VENTURE,)).fetchone()
    if row is None:
        kernel.create_venture(SELF_VENTURE)
        row = kernel.db.execute(
            "SELECT id FROM ventures WHERE name=?",
            (SELF_VENTURE,)).fetchone()
    vid = row["id"]
    prefix = f"{LOCATOR_PREFIX}{SELF_VENTURE}:v"
    rows = kernel.db.execute(
        "SELECT locator FROM artifacts WHERE venture_id=? AND "
        "locator LIKE ?", (vid, prefix + "%")).fetchall()
    version = 1
    for (loc,) in rows:
        try:
            version = max(version, int(loc.rsplit("v", 1)[1]) + 1)
        except (ValueError, IndexError):
            continue
    record = dict(self_model)
    record["version"] = version
    record["fingerprint"] = hashlib.sha256(
        json.dumps(self_model, sort_keys=True, default=str)
        .encode()).hexdigest()
    locator = f"{LOCATOR_PREFIX}{SELF_VENTURE}:v{version}"
    aid = kernel.store_artifact(
        vid, source_id=SOURCE_ID, locator=locator,
        excerpt=json.dumps(record, sort_keys=True, default=str),
        agent_id=agent_id)
    return {"version": version, "artifact_id": aid, "locator": locator}


def load_latest(kernel) -> dict | None:
    row = kernel.db.execute(
        "SELECT id FROM ventures WHERE name=?", (SELF_VENTURE,)).fetchone()
    if row is None:
        return None
    rows = kernel.db.execute(
        "SELECT locator, excerpt FROM artifacts WHERE venture_id=? AND "
        "locator LIKE ? ORDER BY id",
        (row["id"], f"{LOCATOR_PREFIX}{SELF_VENTURE}:v%")).fetchall()
    best, best_v = None, 0
    for loc, content in rows:
        try:
            v = int(loc.rsplit("v", 1)[1])
        except (ValueError, IndexError):
            continue
        if v > best_v:
            best_v, best = v, content
    return json.loads(best) if best else None
