"""Belief provenance -- beliefs are versioned, never silently overwritten.

Idea 13: the model tracks HOW its beliefs changed, not just what they
are now. Each belief update is a versioned record: value, confidence,
the evidence that drove it, and whether it confirmed or contradicted
the prior version. This is what lets the system answer "why do you
believe that?" and detect when it's flip-flopping.

Layered honestly: this is the MODEL HISTORY tier of the memory
hierarchy (working/episodic/semantic live in the tokenizer corpus and
env state; retrieval handles semantic recall).
"""

import hashlib
import json
import math
import time
from datetime import date, datetime, timezone
from dataclasses import dataclass, field, asdict


@dataclass
class BeliefVersion:
    version: int
    value: float
    confidence: float
    evidence: str            # what drove this update
    month: int
    direction: str           # "up" | "down" | "confirm" | "contradict"
    basis: str               # "realized" | "simulated" | "retrieved"


@dataclass
class Belief:
    """A named belief with full version history."""
    tag: str
    current: float
    confidence: float
    versions: list = field(default_factory=list)

    def update(self, value: float, confidence: float, evidence: str,
               month: int, basis: str = "realized"):
        import math
        if not (math.isfinite(value)
                and math.isfinite(confidence)
                and 0.0 <= confidence <= 1.0):
            raise ValueError(
                "belief update needs finite value and confidence in "
                "[0,1] -- a non-finite value is unmeasurable, not "
                "evidence (NaN delta would record a fabricated "
                "direction), and out-of-range confidence is not a "
                "calibrated claim")
        prev = self.current
        if self.versions:
            delta = value - prev
            direction = ("confirm" if abs(delta) < 0.05 else
                         "up" if delta > 0 else "down")
            # a large reversal after confident history = contradiction:
            # confidence drops rather than silently snapping
            last_dir = self.versions[-1].direction
            contradicts = (direction in ("up", "down")
                           and last_dir in ("up", "down")
                           and direction != last_dir)
            if contradicts:
                direction = "contradict"
                confidence = min(confidence, 0.5)
        else:
            direction = "up"
        self.versions.append(BeliefVersion(
            version=len(self.versions) + 1, value=value,
            confidence=confidence, evidence=evidence, month=month,
            direction=direction, basis=basis))
        self.current = value
        self.confidence = confidence


class BeliefHistory:
    """Registry of versioned beliefs -- the audit trail for the
    belief-state layer of the world model."""

    def __init__(self):
        self.beliefs: dict[str, Belief] = {}

    def update(self, tag: str, value: float, confidence: float,
               evidence: str, month: int, basis: str = "realized"):
        b = self.beliefs.setdefault(tag, Belief(tag, value, confidence))
        b.update(value, confidence, evidence, month, basis)

    def provenance(self, tag: str) -> list:
        b = self.beliefs.get(tag)
        return [asdict(v) for v in b.versions] if b else []

    def unstable(self) -> list:
        """Beliefs whose recent history contradicts -- the ones the
        world model keeps getting wrong are worth distrusting."""
        return [t for t, b in self.beliefs.items()
                if any(v.direction == "contradict" for v in b.versions[-3:])]

    def dump(self, path: str):
        with open(path, "w") as f:
            json.dump({t: asdict(b) for t, b in self.beliefs.items()},
                      f, indent=2)


class VentureWorkspace:
    """Local append-only evidence -> draft -> review -> measured outcome.

    The hash chain detects accidental edits, not malicious tampering. There
    are no external tool calls or implicit approvals in this workspace.
    """

    EVIDENCE_BASIS = {"observed", "reported_by_source", "inferred",
                      "simulated", "counterfactual", "proxy"}

    def __init__(self, path: str, venture_id: str,
                 business_type: str | None = None):
        if not venture_id:
            raise ValueError("venture id is required")
        self.path = path
        self.events = []
        try:
            with open(path, encoding="utf-8") as f:
                self.events = [json.loads(line) for line in f if line.strip()]
        except FileNotFoundError:
            pass
        previous = None
        for event in self.events:
            if event["previous_hash"] != previous or event["hash"] != self._hash(
                    {k: v for k, v in event.items() if k != "hash"}):
                raise ValueError("venture audit chain is inconsistent")
            previous = event["hash"]
        if self.events:
            first = self.events[0]
            if (first.get("kind") != "venture" or
                    first.get("venture_id") != venture_id):
                raise ValueError("venture metadata differs from audit log")
            if (business_type is not None and
                    first.get("business_type") != business_type):
                raise ValueError("venture metadata differs from audit log")
            business_type = business_type or first["business_type"]
        else:
            if not business_type:
                raise ValueError("business type is required for a new venture")
            self._append("venture", venture_id=venture_id,
                         business_type=business_type, basis="operator_input")
        self.venture_id = venture_id
        self.business_type = business_type

    @staticmethod
    def _hash(value: dict) -> str:
        return hashlib.sha256(json.dumps(value, sort_keys=True,
                                          allow_nan=False).encode()).hexdigest()

    @staticmethod
    def _dates(observed_at: str, known_at: str):
        observation, known = date.fromisoformat(observed_at), date.fromisoformat(known_at)
        if observation > known or known > date.today():
            raise ValueError("evidence cannot be known before observed or in the future")

    def _append(self, kind: str, **payload) -> dict:
        event = {"kind": kind, "created_at": datetime.fromtimestamp(
            time.time(), timezone.utc).isoformat(),
            "previous_hash": self.events[-1]["hash"] if self.events else None,
            **payload}
        event["hash"] = self._hash(event)
        event["id"] = event["hash"][:16]
        event["hash"] = self._hash({k: v for k, v in event.items() if k != "hash"})
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(event, sort_keys=True) + "\n")
        self.events.append(event)
        return event

    def _find(self, event_id: str, kind: str) -> dict:
        event = next((e for e in self.events if e["id"] == event_id
                      and e["kind"] == kind), None)
        if event is None:
            raise ValueError(f"unknown {kind}: {event_id}")
        return event

    def add_evidence(self, claim: str, source_id: str, observed_at: str,
                     known_at: str, basis: str, fields: dict | None = None) -> dict:
        if not claim or not source_id or basis not in self.EVIDENCE_BASIS:
            raise ValueError("evidence needs a claim, source, and valid basis")
        self._dates(observed_at, known_at)
        for entry in (fields or {}).values():
            if not all(k in entry for k in ("value", "basis", "known_at",
                                             "source_id")):
                raise ValueError("each evidence field needs provenance")
            if entry["basis"] not in self.EVIDENCE_BASIS or not entry["source_id"]:
                raise ValueError("invalid field provenance")
            if isinstance(entry["value"], float) \
                    and not math.isfinite(entry["value"]):
                raise ValueError("evidence field value must be "
                                 "finite — NaN/inf is a corrupted "
                                 "measurement, not a value")
            self._dates(observed_at, entry["known_at"])
        return self._append("evidence", claim=claim, source_id=source_id,
                            observed_at=observed_at, known_at=known_at,
                            basis=basis, fields=fields or {})

    def draft_bounded_experiment(self, hypothesis: str, metric: str,
                                 predicted_value: float,
                                 baseline: str, capacity_limit: str,
                                 stop_rule: str, alternatives: list,
                                 evidence_ids: list,
                                 what_would_change: str,
                                 failure_modes: list,
                                 consent_ref: str,
                                 provenance: dict | None = None) -> dict:
        """The consent-gated pilot contract: a manually operated,
        zero-spend experiment may only be drafted with a declared
        baseline, a capacity limit, a stop rule AND a consent
        reference. cost_cap is forced to 0 — it is zero-spend by
        construction, not by promise. permissions record only that a
        human performs it."""
        if not baseline or not capacity_limit or not consent_ref:
            raise ValueError("bounded experiment requires a baseline, "
                             "a capacity limit and a consent_ref")
        prop = self.draft_experiment(
            hypothesis, metric, predicted_value, 0.0, stop_rule,
            alternatives, evidence_ids,
            what_would_change=what_would_change,
            failure_modes=failure_modes,
            permissions_needed=["manual_operator_execution"],
            provenance=provenance)
        prop["bounded"] = {"baseline": baseline,
                           "capacity_limit": capacity_limit,
                           "zero_spend": True,
                           "consent_ref": consent_ref}
        return prop

    def record_outcomes(self, proposal_id: str, metrics: dict,
                        source_id: str, observed_at: str,
                        known_at: str) -> dict:
        """Delayed-outcome record: the honest measurement is not the
        first reply but downstream results — bookings, cancellations,
        complaints, owner minutes. Each metric lands with its own
        provenance rather than collapsing to one number."""
        proposal = self._find(proposal_id, "proposal")
        reviews = [e for e in self.events if e["kind"] == "review"
                   and e["proposal_id"] == proposal_id and e["approved"]]
        self._dates(observed_at, known_at)
        if (not reviews or not source_id or not metrics
                or not all(type(v) in (int, float)
                           and math.isfinite(v)
                           for v in metrics.values())):
            raise ValueError("outcomes need prior approval and named "
                             "finite numeric metrics")
        return self._append("outcomes", proposal_id=proposal_id,
                            metrics=metrics, observed_at=observed_at,
                            known_at=known_at, source_id=source_id,
                            basis="reported_by_source")

    def reopen_on_outcome(self, proposal_id: str, outcome_id: str,
                          trigger: str, detail: str = "") -> dict:
        """A delayed outcome (refund, cancellation, complaint, miss)
        can invalidate a *committed* decision. Reopen re-queues the
        proposal for review rather than letting the stale verdict
        stand — the original records stay; a reopen event links the
        outcome that triggered it. `outcome_id` may name an `outcomes`
        event or a `result` event: a preregistered metric that lands
        far from its prediction is a delayed outcome too."""
        prop = self._find(proposal_id, "proposal")
        out = next((e for e in self.events if e["id"] == outcome_id
                    and e["kind"] in ("outcomes", "result")), None)
        if out is None:
            raise ValueError(f"unknown outcome: {outcome_id}")
        if out["proposal_id"] != proposal_id:
            raise ValueError("outcome does not belong to that proposal")
        if not trigger:
            raise ValueError("reopen requires a named trigger")
        return self._append("reopen", proposal_id=proposal_id,
                            outcome_id=outcome_id, trigger=trigger,
                            detail=detail)

    def is_reopened(self, proposal_id: str) -> bool:
        """Persisted state: a reopen event exists in the ledger —
        survives process reload; a mutable flag would not."""
        return any(e["kind"] == "reopen"
                   and e["proposal_id"] == proposal_id
                   for e in self.events)

    HARM_OUTCOME_METRICS = ("refund", "cancellation", "complaint",
                            "churn")

    @staticmethod
    def _parse_falsifier(text: "str | None") -> "dict | None":
        """Mechanical parse of a declared `what_would_change` falsifier.

        Only two grammars are recognized — anything else returns None
        and the text is surfaced verbatim for the operator:
          "<metric> below|above|under|over <x>"   (e.g. 'reply_rate
              below 0.05' -> crossed when realized < 0.05)
          "(fewer|less) than <n> in <d>"          (e.g. 'fewer than
              1 in 4 owners report ...' -> crossed when realized < n/d)
        """
        import re
        if not text:
            return None
        t = text.lower()
        m = re.search(r"(\w[\w-]*)\s+(?:is\s+|be\s+)?"
                      r"(below|above|under|over)\s+(\d*\.?\d+)", t)
        if m:
            direction = ("below" if m.group(2) in ("below", "under")
                         else "above")
            return {"expr": m.group(0), "metric_ref": m.group(1),
                    "direction": direction,
                    "threshold": float(m.group(3))}
        m = re.search(r"(?:fewer|less) than\s+(\d*\.?\d+)\s*in\s*(\d+)",
                      t)
        if m:
            n, d = float(m.group(1)), float(m.group(2))
            if d:
                return {"expr": m.group(0), "metric_ref": None,
                        "direction": "below", "threshold": n / d}
        return None

    def outcome_review(self, confirm_tol: float = 0.10,
                       miss_tol: float = 0.25,
                       pending_window_days: int = 14,
                       today: "date | None" = None) -> dict:
        """Outcome-side control, read-only: pair every proposal with its
        review/result/outcomes and produce typed attribution plus the
        reopen recommendations a sleep cycle should surface.

        Lifecycle per proposal:
          drafted -> approved/rejected -> closed (result) / reopened
        Attribution for closed proposals:
          band = confirmed | off_target | miss   (vs confirm_tol/miss_tol)
          premise_bases = basis mix of the premise evidence AFTER
          corrections; corrected_premise flags evidence superseded
          after drafting (the premise the approval actually saw).
        Reopen recommendations (deterministic triggers):
          harm_outcome:<metric>  - an `outcomes` event carries a
                                 nonzero harm metric (refund/
                                 cancellation/complaint/churn)
          prediction_miss        - |realized - predicted| >= miss_tol
        Nothing is appended here; `reopen_on_outcome` remains the only
        writer. `today` is injectable for deterministic tests."""
        today = today or date.today()
        proposals = [e for e in self.events if e["kind"] == "proposal"]
        out, recs, pending = [], [], []
        agg = {"confirmed": 0, "off_target": 0, "miss": 0}
        errors = []
        for p in proposals:
            pid = p["id"]
            reviews = [e for e in self.events if e["kind"] == "review"
                       and e["proposal_id"] == pid]
            approved = any(r["approved"] for r in reviews)
            result = next((e for e in self.events
                           if e["kind"] == "result"
                           and e["proposal_id"] == pid), None)
            outcomes = [e for e in self.events
                        if e["kind"] == "outcomes"
                        and e["proposal_id"] == pid]
            artifacts = [e["id"] for e in self.events
                         if e["kind"] == "artifact"
                         and e["proposal_id"] == pid]
            reopened = self.is_reopened(pid)
            state = ("reopened" if reopened else
                     "closed" if result else
                     "approved_pending" if approved else
                     "rejected" if reviews else "drafted")
            row = {"id": pid, "metric": p["metric"],
                   "predicted_value": p["predicted_value"],
                   "state": state, "approved": approved,
                   "reopened": reopened, "artifacts": artifacts,
                   "created_at": p["created_at"]}
            premise = [self._live_evidence(eid)
                       for eid in p["evidence_ids"]]
            row["premise_bases"] = {
                b: sum(1 for e in premise if e["basis"] == b)
                for b in self.EVIDENCE_BASIS
                if any(e["basis"] == b for e in premise)}
            row["corrected_premise"] = any(
                e.get("corrected") for e in premise)
            row["what_would_change"] = p.get("what_would_change")
            falsifier = self._parse_falsifier(p.get("what_would_change"))
            row["falsifier_check"] = falsifier
            if state == "approved_pending":
                days_open = (today - date.fromisoformat(
                    p["created_at"][:10])).days
                pending.append({
                    "proposal_id": pid, "metric": p["metric"],
                    "days_open": days_open,
                    "overdue": days_open >= pending_window_days,
                    "stop_rule": p["stop_rule"]})
            if result:
                err = round(result["metric_value"]
                            - p["predicted_value"], 6)
                errors.append(err)
                band = ("confirmed" if abs(err) <= confirm_tol
                        else "miss" if abs(err) >= miss_tol
                        else "off_target")
                agg[band] += 1
                row.update(result_id=result["id"],
                           realized=result["metric_value"], error=err,
                           band=band,
                           days_to_result=(date.fromisoformat(
                               result["observed_at"]) -
                               date.fromisoformat(
                                   p["created_at"][:10])).days)
                crossed = None
                if falsifier is not None:
                    thr = falsifier["threshold"]
                    crossed = (result["metric_value"] < thr
                               if falsifier["direction"] == "below"
                               else result["metric_value"] > thr)
                    row["falsifier_check"] = {**falsifier,
                                              "crossed": crossed}
                if crossed and not reopened:
                    recs.append({"kind": "reopen",
                                 "proposal_id": pid,
                                 "outcome_id": result["id"],
                                 "trigger": "falsifier_crossed",
                                 "reason": f"realized "
                                           f"{result['metric_value']} "
                                           f"crossed declared falsifier "
                                           f"'{falsifier['expr']}'"})
                elif band == "miss" and not reopened:
                    recs.append({"kind": "reopen",
                                 "proposal_id": pid,
                                 "outcome_id": result["id"],
                                 "trigger": "prediction_miss",
                                 "reason": f"|err| {abs(err):.2f} "
                                           f">= {miss_tol}"})
            if not reopened:
                for o in outcomes:
                    hit = next(
                        ((m, v) for m, v in o["metrics"].items()
                         if v > 0 and m.rstrip("s") in
                         self.HARM_OUTCOME_METRICS), None)
                    if hit:
                        m, v = hit
                        recs.append({"kind": "reopen",
                                     "proposal_id": pid,
                                     "outcome_id": o["id"],
                                     "trigger": "harm_outcome:"
                                                + m.rstrip("s"),
                                     "reason": f"{m}={v}"})
            out.append(row)
        return {"protocol": "outcome-loop-v1",
                "venture_id": self.venture_id,
                "constants": {"confirm_tol": confirm_tol,
                              "miss_tol": miss_tol,
                              "pending_window_days":
                                  pending_window_days,
                              "harm_metrics":
                                  list(self.HARM_OUTCOME_METRICS)},
                "proposals": out,
                "reopen_recommendations": recs,
                "awaiting_outcome": pending,
                "calibration": {
                    "closed": len(errors),
                    "mean_signed_error": round(
                        sum(errors) / len(errors), 6) if errors
                        else None,
                    "mean_abs_error": round(
                        sum(abs(e) for e in errors) / len(errors), 6)
                        if errors else None,
                    **agg},
                "external_actions": 0}

    def correct_evidence(self, evidence_id: str, reason: str,
                         replacement_claim: str | None = None,
                         corrected_by: str = "operator") -> dict:
        """Supersede a mistaken assumption without rewriting history —
        Gate 1 requires the operator to be able to correct evidence.
        The original stays in the chain; downstream reads take the
        newest correction."""
        self._find(evidence_id, "evidence")
        if not reason or not corrected_by:
            raise ValueError("correction needs a reason and a corrector")
        return self._append("correction", evidence_id=evidence_id,
                            reason=reason,
                            replacement_claim=replacement_claim,
                            corrected_by=corrected_by,
                            basis="operator_input")

    def _live_evidence(self, evidence_id: str) -> dict:
        """The evidence event plus its newest correction, if any."""
        e = dict(self._find(evidence_id, "evidence"))
        for ev in self.events:
            if (ev["kind"] == "correction"
                    and ev["evidence_id"] == evidence_id):
                e["corrected"] = True
                e["correction_reason"] = ev["reason"]
                e["corrected_by"] = ev["corrected_by"]
                if ev["replacement_claim"] is not None:
                    e["claim"] = ev["replacement_claim"]
        return e

    def draft_experiment(self, hypothesis: str, metric: str,
                         predicted_value: float, cost_cap: float,
                         stop_rule: str, alternatives: list,
                         evidence_ids: list,
                         what_would_change: str | None = None,
                         failure_modes: list | None = None,
                         permissions_needed: list | None = None,
                         provenance: dict | None = None,
                         *, allow_simulated_evidence: bool = False) -> dict:
        if (not hypothesis or not metric or not stop_rule or not alternatives
                or not evidence_ids
                or type(predicted_value) not in (int, float)
                or not 0 <= predicted_value <= 1
                or type(cost_cap) not in (int, float)
                or not math.isfinite(cost_cap) or cost_cap < 0
                or not what_would_change or not failure_modes
                or permissions_needed is None):
            raise ValueError("experiment needs a metric, evidence and bounded plan")
        if provenance is not None and not isinstance(provenance, dict):
            raise ValueError("provenance must be a dict, e.g. "
                             "{'sources': ['founder_tick', ...]}")
        if not isinstance(allow_simulated_evidence, bool):
            raise ValueError("allow_simulated_evidence must be explicit boolean")
        evidence = [self._find(e, "evidence") for e in evidence_ids]
        empirical = any(e["basis"] in ("observed", "reported_by_source")
                        for e in evidence)
        if not empirical and not allow_simulated_evidence:
            raise ValueError("simulated evidence cannot be the sole basis")
        payload = {"hypothesis": hypothesis, "metric": metric,
                   "predicted_value": predicted_value, "cost_cap": cost_cap,
                   "stop_rule": stop_rule, "alternatives": alternatives,
                   "evidence_ids": evidence_ids,
                   "what_would_change": what_would_change,
                   "failure_modes": failure_modes,
                   "permissions_needed": permissions_needed,
                   "basis": "draft"}
        if provenance is not None:
            # which spine arm(s) recommended this proposal — the
            # outcome-attribution link; absent on operator-drafted
            # proposals (existing ledgers have no such key).
            payload["provenance"] = provenance
        return self._append("proposal", **payload)

    def review_experiment(self, proposal_id: str, reviewer: str,
                          approve: bool, approved_budget: float = 0.0,
                          acknowledge_stale: bool = False) -> dict:
        proposal = self._find(proposal_id, "proposal")
        if (not reviewer or not isinstance(approve, bool)
                or type(approved_budget) not in (int, float)
                or not math.isfinite(approved_budget)
                or approved_budget < 0
                or approved_budget > proposal["cost_cap"]
                or (not approve and approved_budget != 0)
                or any(e["kind"] == "review" and e["proposal_id"] == proposal_id
                       for e in self.events)):
            raise ValueError("review requires an operator and a valid budget")
        # premise staleness: evidence corrected AFTER the proposal was
        # drafted means the operator would be approving a premise the
        # system already knows is wrong — surface it, don't hide it.
        # Ledger position decides "after", not created_at: wall-clock
        # resolution (~15ms on some timers) can give two events the same
        # timestamp, while the append order is the chain of record.
        prop_pos = self.events.index(proposal)
        stale = [c["id"] for eid in proposal["evidence_ids"]
                 for c in self.events[prop_pos + 1:]
                 if c["kind"] == "correction"
                 and c["evidence_id"] == eid]
        if stale and not acknowledge_stale:
            raise PermissionError(
                f"proposal {proposal_id} is stale: {len(stale)} premise "
                f"evidence item(s) corrected after drafting "
                f"({stale}) — re-read the brief and pass "
                "acknowledge_stale=True only if the correction "
                "doesn't change the decision")
        return self._append("review", proposal_id=proposal_id,
                            reviewer=reviewer, approved=approve,
                            approved_budget=approved_budget,
                            stale_premise=bool(stale),
                            basis="operator_input")

    def record_result(self, proposal_id: str, metric_value: float,
                      source_id: str, observed_at: str, known_at: str,
                      *, basis: str = "reported_by_source") -> dict:
        proposal = self._find(proposal_id, "proposal")
        reviews = [e for e in self.events if e["kind"] == "review"
                   and e["proposal_id"] == proposal_id and e["approved"]]
        if basis not in {"observed", "reported_by_source", "inferred",
                         "simulated", "proxy"}:
            raise ValueError("result basis must describe a realized or proxy measurement")
        self._dates(observed_at, known_at)
        if (not reviews or not source_id
                or type(metric_value) not in (int, float)
                or not 0 <= metric_value <= 1
                or date.fromisoformat(observed_at) < date.fromisoformat(
                    proposal["created_at"][:10])
                or any(e["kind"] == "result" and e["proposal_id"] == proposal_id
                       for e in self.events)):
            raise ValueError("result requires prior approval and new dated evidence")
        return self._append("result", proposal_id=proposal_id,
                            metric=proposal["metric"], metric_value=metric_value,
                            observed_at=observed_at, known_at=known_at,
                            source_id=source_id, basis=basis)

    def confirm_result(self, result_id: str, confirmed_by: str,
                       *, observed_at: str | None = None,
                       known_at: str | None = None) -> dict:
        """Operator confirmation of an attributed outcome.

        A measured `result` keeps the basis it was recorded with
        (simulated for synthetic fixtures, reported_by_source for real
        feeds). Only when the operator attests the realized value does it
        enter the validated outcome stream — as a separate append-only
        `outcomes` event with basis operator_input linked to the result
        via confirms_result. The original record is never mutated or
        re-based; a synthetic result cannot become validated history by
        rewriting it, only by an operator recording an independent
        attestation of it."""
        result = self._find(result_id, "result")
        if not isinstance(confirmed_by, str) or not confirmed_by.strip():
            raise ValueError("confirmation requires an operator identity")
        value = result["metric_value"]
        if not math.isfinite(value):
            raise ValueError("cannot confirm a non-finite outcome")
        if any(e["kind"] == "outcomes" and e.get("confirms_result") == result_id
               for e in self.events):
            raise ValueError("result already confirmed")
        observed_at = observed_at or result["observed_at"]
        known_at = known_at or date.today().isoformat()
        self._dates(observed_at, known_at)
        return self._append(
            "outcomes", proposal_id=result["proposal_id"],
            metrics={result["metric"]: value},
            observed_at=observed_at, known_at=known_at,
            source_id=f"operator-confirm:{result_id}:{confirmed_by.strip()}",
            basis="operator_input", confirms_result=result_id)

    def draft_artifact(self, proposal_id: str, kind: str,
                       content: str, request_id: str) -> dict:
        self._find(proposal_id, "proposal")
        if (kind not in {"product_spec", "outreach", "crm_note",
                         "finance_plan", "support_reply"}
                or not content or not request_id):
            raise ValueError("artifact needs a supported type, text and request id")
        prior = next((e for e in self.events if e["kind"] == "artifact"
                      and e["request_id"] == request_id), None)
        if prior:
            if (prior["proposal_id"], prior["artifact_type"], prior["content"]) != (
                    proposal_id, kind, content):
                raise ValueError("idempotency key already used for another draft")
            return prior
        return self._append("artifact", proposal_id=proposal_id,
                            artifact_type=kind, content=content,
                            request_id=request_id, basis="draft",
                            external_actions=0)

    def review_artifact(self, artifact_id: str, reviewer: str,
                        approve: bool) -> dict:
        self._find(artifact_id, "artifact")
        if (not reviewer or not isinstance(approve, bool)
                or any(e["kind"] == "artifact_review"
                       and e["artifact_id"] == artifact_id for e in self.events)):
            raise ValueError("artifact needs one explicit operator review")
        return self._append("artifact_review", artifact_id=artifact_id,
                            reviewer=reviewer, approved=approve,
                            basis="operator_input", external_actions=0)

    def decision_brief(self, proposal_id: str, cash: float | None = None,
                       monthly_burn: float | None = None,
                       simulated: dict | None = None) -> dict:
        """Operator-facing brief. `simulated` may carry the sandbox's
        world-model output (certificate dict or scenario list) -- it is
        REQUIRED to carry basis="simulated" and ground_truth=False or the
        brief refuses it. The venture log and the model live in separate
        modules by design; this is the one seam where simulated evidence
        is allowed in, explicitly labeled."""
        proposal = self._find(proposal_id, "proposal")
        if cash is not None and cash < 0:
            raise ValueError("cash must not be negative")
        if monthly_burn is not None and monthly_burn < 0:
            raise ValueError("monthly burn must not be negative")
        sim_scen, unc = [], None
        if simulated is not None:
            if (simulated.get("basis") != "simulated"
                    or simulated.get("ground_truth", True)):
                raise ValueError(
                    "simulated payload must carry simulated provenance")
            sim_scen = [simulated]
            unc = simulated.get("uncertainty")
        evidence = [self._live_evidence(e) for e in proposal["evidence_ids"]]
        runway = (cash / monthly_burn if cash is not None
                  and monthly_burn is not None and monthly_burn > 0 else None)
        return {"venture_id": self.venture_id,
                "business_type": self.business_type,
                "proposal_id": proposal_id, "hypothesis": proposal["hypothesis"],
                "metric": proposal["metric"],
                "predicted_value": proposal["predicted_value"],
                "cost_cap": proposal["cost_cap"], "runway_months": runway,
                "alternatives": proposal["alternatives"],
                "stop_rule": proposal["stop_rule"],
                "what_would_change": proposal.get("what_would_change"),
                "failure_modes": proposal.get("failure_modes", []),
                "permissions_needed": proposal.get(
                    "permissions_needed", []),
                "evidence": [{"id": e["id"], "claim": e["claim"],
                              "corrected": e.get("corrected", False),
                              "source_id": e["source_id"],
                              "known_at": e["known_at"], "basis": e["basis"]}
                             for e in evidence],
                "uncertainty": unc, "simulated_scenarios": sim_scen,
                "basis": "draft", "ground_truth": False,
                "needs_operator_approval": True,
                "external_actions": 0}

    def report(self) -> dict:
        proposals = [e for e in self.events if e["kind"] == "proposal"]
        results = {e["proposal_id"]: e for e in self.events
                   if e["kind"] == "result"}
        return {"venture_id": self.venture_id,
                "business_type": self.business_type,
                "experiments_drafted": len(proposals),
                "experiments_with_results": len(results),
                "prediction_errors": {
                    p["id"]: round(results[p["id"]]["metric_value"]
                                   - p["predicted_value"], 6)
                    for p in proposals if p["id"] in results},
                "basis": "mixed", "external_actions": 0}
