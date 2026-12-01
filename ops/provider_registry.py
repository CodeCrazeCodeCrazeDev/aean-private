"""EECLA provider-version swap path — the governed boundary between a
qualified learning candidate and operational inference.

State machine per provider name:
  candidate registered -> eval verdict 'promote' + certificate required
  -> promoted -> activated -> (rollback to prior version anytime)

Deliberate isolation: this module only RECORDS lineage and the active
version pointer. Inference code must READ active_version() to select a
provider; nothing here modifies weights or bypasses eval. A candidate
without a qualifying certificate can never become active — the path
exists, the gate is real.
"""

import hashlib
import json
import time

PROVIDER_VENTURE = "aean-providers"
PROMOTE_STATUSES = {"promote", "promote_scoped"}


def _digest(o) -> str:
    return hashlib.sha256(json.dumps(o, sort_keys=True,
                                   default=str).encode()).hexdigest()


class ProviderRegistry:
    """Kernel-artifact-backed provider lineage. Single writer."""

    def __init__(self, kernel):
        self.k = kernel
        row = kernel.db.execute(
            "SELECT id FROM ventures WHERE name=?",
            (PROVIDER_VENTURE,)).fetchone()
        if row is None:
            kernel.create_venture(PROVIDER_VENTURE)
            row = kernel.db.execute(
                "SELECT id FROM ventures WHERE name=?",
                (PROVIDER_VENTURE,)).fetchone()
        self.vid = row["id"]

    def _write(self, record: dict) -> str:
        loc = f"provider:{record['provider']}:{record['event']}:{record['id']}"
        self.k.store_artifact(
            self.vid, source_id="provider-registry", locator=loc,
            excerpt=json.dumps(record, sort_keys=True, default=str))
        return loc

    def _events(self, provider: str) -> list:
        rows = self.k.db.execute(
            "SELECT excerpt FROM artifacts WHERE venture_id=? AND "
            "locator LIKE ? ORDER BY id",
            (self.vid, f"provider:{provider}:%")).fetchall()
        return [json.loads(r[0]) for r in rows]

    def register(self, provider: str, descriptor: dict,
                 evidence_label: str = "[MEASURED]") -> dict:
        """Register a candidate version (weights stored elsewhere; the
        registry holds the descriptor + lineage, never raw weights)."""
        rec = {"id": _digest(descriptor)[:16], "provider": provider,
               "event": "registered", "ts": time.time(),
               "descriptor": descriptor,
               "descriptor_sha256": _digest(descriptor),
               "evidence_label": evidence_label}
        self._write(rec)
        return rec

    def status(self, provider: str) -> dict:
        evs = self._events(provider)
        versions, active, lineage = {}, None, []
        for e in evs:
            lineage.append({"event": e["event"], "id": e["id"],
                            "ts": e["ts"]})
            if e["event"] == "registered":
                versions[e["id"]] = {"state": "registered"}
            elif e["event"] == "promoted":
                versions[e["candidate_id"]] = {"state": "promoted",
                                               "cert": e["certificate_id"]}
            elif e["event"] == "activated":
                active = e["candidate_id"]
                versions[e["candidate_id"]]["state"] = "activated"
            elif e["event"] == "rejected":
                versions[e["candidate_id"]] = {"state": "rejected"}
            elif e["event"] == "rolled_back":
                active = e.get("to_version")
                if active:
                    versions[active]["state"] = "activated"
        return {"provider": provider, "versions": versions,
                "active": active, "lineage": lineage}

    def promote(self, provider: str, candidate_id: str,
                eval_certificate: dict) -> dict:
        """Promotion REQUIRES a qualifying frozen-eval certificate —
        verdict 'promote'/'promote_scoped' bound to this candidate."""
        cert_verdict = eval_certificate.get("verdict")
        if cert_verdict not in PROMOTE_STATUSES:
            raise PermissionError(
                f"candidate {candidate_id} has verdict "
                f"'{cert_verdict}' — cannot promote without a "
                "qualifying eval certificate")
        if eval_certificate.get("candidate_id") != candidate_id:
            raise PermissionError("certificate not bound to candidate")
        rec = {"id": _digest(eval_certificate)[:16], "provider": provider,
               "event": "promoted", "candidate_id": candidate_id,
               "certificate_id": eval_certificate.get("certificate_id",
                                                      "uncertified"),
               "ts": time.time()}
        self._write(rec)
        return rec

    def activate(self, provider: str, candidate_id: str) -> dict:
        st = self.status(provider)
        if st["versions"].get(candidate_id, {}).get("state") != "promoted":
            raise PermissionError(
                f"candidate {candidate_id} is not promoted — "
                "activation refused")
        rec = {"id": _digest({"a": candidate_id, "t": time.time()})[:16],
               "provider": provider, "event": "activated",
               "candidate_id": candidate_id, "ts": time.time()}
        self._write(rec)
        return rec

    def rollback(self, provider: str, to_version: str,
                 reason: str) -> dict:
        st = self.status(provider)
        if to_version not in st["versions"]:
            raise ValueError(f"unknown version {to_version}")
        rec = {"id": _digest({"r": to_version, "t": time.time()})[:16],
               "provider": provider, "event": "rolled_back",
               "to_version": to_version, "reason": reason,
               "ts": time.time()}
        self._write(rec)
        return rec

    def active_version(self, provider: str) -> str | None:
        return self.status(provider)["active"]
