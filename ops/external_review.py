"""external-review-v1 — bind external reviewer evidence into the
adversarial fabric; preserve untested/independence state (CG-06).

CG-06: "Adversarial review is internal and automatic entailment is
incomplete -> bind external reviewer evidence and preserve
untested/independence state."

The AdversarialFabric's own ``independent_votes`` already warns:
"source overlap grouping, not proof of truth or independence."
This module adds the missing external leg WITHOUT letting it
launder internal review into external assurance:

  - ``bind_external_review`` records an operator-supplied external
    review (human / external model / external service) as a claim
    with provenance — evidence ref + sha256 — and an independence
    declaration that is stored but NEVER asserted as verified.
  - ``attest_external_review`` is the only path that can mark a
    bound review ``attested`` — and only with an explicit
    verifier_id; binding alone leaves ``claim_status=unverified``
    (automatic entailment stays incomplete, per the gap).
  - ``external_coverage`` projects domain x attack-class cells into
    three honest states: ``external`` (bound review exists),
    ``internal`` (adversary activity but no external review),
    ``untested`` (neither) — untested cells stay visible, and every
    external cell carries ``independence:"declared_unverified"``
    until attestation.

Writes go through ``op.db`` like every other ops fabric table —
the caller (operator flow) decides when real external evidence
exists to bind. The agent binds nothing real; tests use fixtures.
"""

from __future__ import annotations

import hashlib
import json
import time
from typing import Any, Iterable, Mapping

PROTOCOL = "external-review-v1"

SCHEMA = """
CREATE TABLE IF NOT EXISTS external_reviews(
  id INTEGER PRIMARY KEY, reviewer_id TEXT NOT NULL,
  reviewer_kind TEXT NOT NULL, target TEXT NOT NULL,
  attack_class TEXT NOT NULL, verdict TEXT NOT NULL,
  findings TEXT DEFAULT '[]', evidence_ref TEXT,
  evidence_sha256 TEXT, independence TEXT DEFAULT 'declared',
  claim_status TEXT DEFAULT 'unverified',
  attested_by TEXT, attested_at REAL,
  created_at REAL NOT NULL);
"""

REVIEWER_KINDS = ("human", "external_model", "external_service",
                  "unknown")
VERDICTS = ("pass", "concern", "fail", "inconclusive")
INDEPENDENCE = ("declared", "unknown")  # never "verified" here

DOMAINS = ["perception", "memory", "world_model", "hypotheses",
           "simulation", "agents", "strategy", "risk",
           "execution", "self_improvement", "goals"]
ATTACK_CLASSES = ["logical", "statistical", "causal", "data",
                  "simulation", "risk", "execution", "cognitive",
                  "research", "security", "shift"]


def _now() -> float:
    return time.time()


def _sha(obj: Any) -> str:
    return hashlib.sha256(
        json.dumps(obj, sort_keys=True, default=str).encode()
    ).hexdigest()


class ExternalReviewFabric:
    def __init__(self, op):
        self.op = op
        op.db.executescript(SCHEMA)
        op.db.commit()

    # ---------------- binding ----------------
    def bind_external_review(
            self, *, reviewer_id: str, reviewer_kind: str,
            target: str, attack_class: str, verdict: str,
            findings: Iterable[str] | None = None,
            evidence: Any = None,
            evidence_ref: str | None = None,
            independence: str = "declared") -> int:
        """Record one external review as an unverified claim.
        Validates vocabulary; stores evidence hash when evidence is
        supplied; independence is stored as declared/unknown — this
        function can NEVER mark it verified."""
        if not reviewer_id or not target:
            raise ValueError("reviewer_id and target required")
        if reviewer_kind not in REVIEWER_KINDS:
            raise ValueError(f"reviewer_kind must be one of "
                             f"{REVIEWER_KINDS}")
        if verdict not in VERDICTS:
            raise ValueError(f"verdict must be one of {VERDICTS}")
        if attack_class not in ATTACK_CLASSES:
            raise ValueError(f"attack_class must be one of "
                             f"{ATTACK_CLASSES}")
        if independence not in INDEPENDENCE:
            raise ValueError("independence may only be 'declared' "
                             "or 'unknown' — verification is a "
                             "separate attestation act")
        ev_sha = _sha(evidence) if evidence is not None else None
        cur = self.op.db.execute(
            "INSERT INTO external_reviews(reviewer_id,reviewer_kind,"
            "target,attack_class,verdict,findings,evidence_ref,"
            "evidence_sha256,independence,claim_status,created_at)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (reviewer_id, reviewer_kind, target, attack_class,
             verdict, json.dumps(list(findings or [])),
             evidence_ref, ev_sha, independence, "unverified",
             _now()))
        self.op.db.commit()
        return cur.lastrowid

    def attest_external_review(self, review_id: int,
                               verifier_id: str) -> dict:
        """The ONLY path to claim_status=attested — an explicit
        human/operator attestation act, never automatic entailment.
        Attestation confirms the review was received and read; it
        does NOT upgrade independence (that would need proof of
        reviewer isolation this schema cannot establish)."""
        if not verifier_id:
            raise ValueError("attestation requires verifier_id")
        cur = self.op.db.execute(
            "UPDATE external_reviews SET claim_status='attested',"
            "attested_by=?,attested_at=? WHERE id=? "
            "AND claim_status='unverified'",
            (verifier_id, _now(), review_id))
        self.op.db.commit()
        if cur.rowcount != 1:
            raise ValueError("unknown or already-attested review")
        return {"id": review_id, "claim_status": "attested",
                "independence": "still declared_unverified — "
                                "attestation is receipt, not "
                                "isolation proof"}

    # ---------------- honest coverage ----------------
    def reviews(self) -> list[dict]:
        return [dict(r) for r in self.op.db.execute(
            "SELECT * FROM external_reviews ORDER BY id")]

    def external_coverage(self) -> dict:
        """Domain x attack-class honesty matrix. A cell is:
          external  — >=1 bound external review for that class
          internal  — adversary fabric has attacks/vulns there
          untested  — neither (stays visible, never hidden)
        """
        ext = {}
        for r in self.reviews():
            ext.setdefault(r["attack_class"], []).append(r)
        internal = set()
        try:
            for tbl in ("adversaries", "vulnerabilities"):
                for r in self.op.db.execute(
                        f"SELECT DISTINCT attack_class FROM {tbl}"):
                    internal.add(r["attack_class"])
        except Exception:
            pass  # adversary tables may not exist on this op.db
        matrix = {}
        for cls in ATTACK_CLASSES:
            cell = {"external_reviews": len(ext.get(cls, [])),
                    "independence": "declared_unverified"}
            if ext.get(cls):
                cell["state"] = "external"
            elif cls in internal:
                cell["state"] = "internal"
                cell["independence"] = None
            else:
                cell["state"] = "untested"
                cell["independence"] = None
            matrix[cls] = cell
        n_ext = sum(1 for c in matrix.values()
                    if c["state"] == "external")
        n_int = sum(1 for c in matrix.values()
                    if c["state"] == "internal")
        n_unt = sum(1 for c in matrix.values()
                    if c["state"] == "untested")
        return {
            "protocol": PROTOCOL,
            "cells": matrix,
            "summary": {"external": n_ext, "internal": n_int,
                        "untested": n_unt},
            "boundary": ("external = a review was BOUND, not that "
                         "its claims are true; independence is "
                         "declared, never verified by this fabric"),
        }

    def to_jsonable(self, doc: Mapping[str, Any]) -> str:
        return json.dumps(doc, sort_keys=True, indent=1, default=str)
