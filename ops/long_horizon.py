"""Long-horizon agent runner with per-step self-checks.

``AgentLoop.tick`` is deliberately one bounded decision cycle. This module is
the missing runtime around it: run many ticks under explicit budgets, write a
hash-chained journal, check prediction/outcome hygiene as the horizon
progresses, degrade to ask/defer when self-model evidence is weak, and stop
before the next tick when a hard invariant fails.

The runner is advisory-only. It never advances an action stage, never calls a
provider or approval executor, and treats any tick output claiming that an
external action/approval/payment already happened as a hard boundary failure.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping

from aean.memory import file_lock, fsync_dir

ACTION_KINDS = {"act", "investigate", "ask", "wait", "delegate", "abstain"}
META_DECISIONS = {"continue", "ask", "stop", "replan"}
TERMINAL_EVENT = "run_end"

_AUTHORITY_KEYS = (
    "executed", "execution_receipt", "approval_granted",
    "external_action", "payment_executed", "deployed", "sent",
)


def _jsonable(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, Mapping):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    return repr(value)


def canonical_json(value: Mapping[str, Any]) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      allow_nan=False)


def _event_hash(event: Mapping[str, Any]) -> str:
    body = {k: v for k, v in event.items() if k != "hash"}
    return hashlib.sha256(canonical_json(body).encode("utf-8")).hexdigest()


class HashChainJournal:
    """Append-only JSONL chain used as the long-horizon audit trail.

    The chain detects accidental edits and ordinary tampering; it is not a
    substitute for operator-signed authorization. Existing journals are
    verified before append, so corruption fails closed.
    """

    def __init__(self, path: str | os.PathLike):
        self.path = Path(path)
        self.events: list[dict] = []
        if self.path.exists():
            verdict = verify_journal(self.path)
            if not verdict["valid"]:
                raise ValueError(f"long-horizon journal corrupt: {verdict['error']}")
            self.events = verdict["events"]
        else:
            self.path.parent.mkdir(parents=True, exist_ok=True)

    @property
    def last_hash(self) -> str | None:
        return self.events[-1]["hash"] if self.events else None

    @property
    def next_seq(self) -> int:
        return (self.events[-1]["seq"] + 1) if self.events else 1

    def _on_disk_tail(self) -> tuple[int, str | None]:
        """Seq and hash of the last journal line on disk, or (0, None)."""
        try:
            with open(self.path, "rb") as f:
                tail = f.read().rstrip().rsplit(b"\n", 1)[-1]
        except OSError:
            return 0, None
        if not tail:
            return 0, None
        last = json.loads(tail)
        return int(last["seq"]), last["hash"]

    def append(self, kind: str, **payload: Any) -> dict:
        with file_lock(str(self.path)):
            tail_seq, tail_hash = self._on_disk_tail()
            if tail_hash != self.last_hash or tail_seq != self.next_seq - 1:
                raise ValueError(
                    "long-horizon journal changed on disk since open — "
                    "reopen before appending")
            event = {
                "seq": self.next_seq,
                "kind": kind,
                "ts": time.time(),
                "previous_hash": self.last_hash,
                **{k: _jsonable(v) for k, v in payload.items()},
            }
            event["hash"] = _event_hash(event)
            line = canonical_json(event)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            created = not self.path.exists()
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(line + "\n")
                f.flush()
                os.fsync(f.fileno())
            if created:
                fsync_dir(str(self.path.parent))
            self.events.append(event)
            return event


def verify_journal(path: str | os.PathLike) -> dict:
    """Verify seq contiguity, previous-hash links and entry hashes."""
    p = Path(path)
    events: list[dict] = []
    if not p.exists():
        return {"valid": False, "error": "missing journal", "events": []}
    previous = None
    expected_seq = 1
    try:
        for lineno, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            event = json.loads(line)
            if event.get("seq") != expected_seq:
                return {"valid": False,
                        "error": f"line {lineno}: seq break",
                        "events": events}
            if event.get("previous_hash") != previous:
                return {"valid": False,
                        "error": f"line {lineno}: previous_hash mismatch",
                        "events": events}
            if event.get("hash") != _event_hash(event):
                return {"valid": False,
                        "error": f"line {lineno}: hash mismatch",
                        "events": events}
            events.append(event)
            previous = event["hash"]
            expected_seq += 1
    except Exception as exc:  # malformed JSON/type is corruption, not absence
        return {"valid": False, "error": f"{type(exc).__name__}: {exc}",
                "events": events}
    return {"valid": True, "error": None, "events": events}


@dataclass(frozen=True)
class HorizonConfig:
    """Budgets and self-check thresholds for one long-horizon run."""

    max_steps: int = 24
    max_wall_clock_s: float | None = None
    max_consecutive_no_progress: int = 3
    max_unresolved_predictions: int = 8
    min_resolution_ratio: float = 0.5
    min_predictions_before_ratio: int = 4
    min_calibration: float = 0.4
    min_calibration_samples: int = 3
    max_consecutive_calibration_breaches: int = 2
    degraded_calibration_uncertainty: float = 0.8
    journal_path: str | None = None
    stop_file: str | None = None
    run_id: str | None = None
    resume: bool = False

    def validate(self) -> None:
        if self.max_steps < 1:
            raise ValueError("max_steps must be positive")
        if self.max_consecutive_no_progress < 1:
            raise ValueError("max_consecutive_no_progress must be positive")
        if self.max_unresolved_predictions < 0:
            raise ValueError("max_unresolved_predictions cannot be negative")
        if not 0.0 <= float(self.min_resolution_ratio) <= 1.0:
            raise ValueError("min_resolution_ratio must be within [0,1]")
        if not 0.0 <= self.min_calibration <= 1.0:
            raise ValueError("min_calibration must be within [0,1]")
        if not 0.0 <= self.degraded_calibration_uncertainty <= 1.0:
            raise ValueError("degraded uncertainty must be within [0,1]")


CandidateProvider = Callable[[int, dict | None], Iterable[dict]]
ContextProvider = Callable[[int, dict | None], Mapping[str, Any]]


class LongHorizonAgentRunner:
    """Run an ``AgentLoop`` over a bounded horizon while checking itself."""

    def __init__(self, config: HorizonConfig | None = None):
        self.config = config or HorizonConfig()
        self.config.validate()
        self.journal = (HashChainJournal(self.config.journal_path)
                        if self.config.journal_path else None)
        self.events: list[dict] = list(self.journal.events) if self.journal else []

    # ---------- journal / state ----------
    def _append(self, kind: str, **payload: Any) -> dict:
        if self.journal is not None:
            event = self.journal.append(kind, **payload)
            self.events.append(event)
        else:
            event = {"seq": len(self.events) + 1, "kind": kind,
                     "ts": time.time(), **payload}
            self.events.append(event)
        return event

    def _existing_run_state(self) -> tuple[str, int, bool, bool]:
        """Return (run_id, completed_steps, terminal_closed, open_prior_run)."""
        events = self.events
        if not events:
            return self.config.run_id or f"lh-{uuid.uuid4().hex[:12]}", 0, False, False
        starts = [e for e in events if e.get("kind") == "run_start"]
        journal_run_id = starts[-1].get("run_id") if starts else None
        if (self.config.run_id and journal_run_id
                and self.config.run_id != journal_run_id):
            raise ValueError("run_id does not match journal; use a fresh journal")
        run_id = self.config.run_id or journal_run_id
        if not run_id:
            raise ValueError("journal has no run_start run_id; use a fresh journal")
        run_events = [e for e in events if e.get("run_id") == run_id]
        completed = sum(1 for e in run_events
                        if e.get("kind") == "step" and e.get("tick_executed"))
        terminal = any(e.get("kind") == TERMINAL_EVENT for e in run_events)
        open_prior = bool(starts) and not terminal
        return str(run_id), completed, terminal, open_prior

    # ---------- self-check extraction ----------
    @staticmethod
    def _prediction_health(agent_loop: Any) -> dict:
        op = getattr(agent_loop, "op", None)
        vid = getattr(agent_loop, "vid", None)
        if op is None or not hasattr(op, "db"):
            return {"available": False, "reason": "prediction store unavailable"}
        try:
            op.require_tenant_read(
                vid, getattr(agent_loop, "principal_id", None), "process")
            row = op.db.execute(
                "SELECT COUNT(*) AS total, "
                "SUM(CASE WHEN realized IS NULL THEN 1 ELSE 0 END) AS unresolved "
                "FROM predictions WHERE venture_id=?", (vid,)).fetchone()
        except Exception as exc:
            return {"available": False,
                    "reason": f"prediction store unreadable: {type(exc).__name__}"}
        total = int(row["total"] or 0)
        unresolved = int(row["unresolved"] or 0)
        resolved = total - unresolved
        return {"available": True, "total": total, "resolved": resolved,
                "unresolved": unresolved,
                "resolution_ratio": (resolved / total if total else None)}

    @staticmethod
    def _calibration_health(agent_loop: Any) -> dict:
        fn = getattr(agent_loop, "self_model", None)
        if fn is None:
            return {"available": False, "reason": "self_model unavailable"}
        try:
            model = fn() or {}
        except Exception as exc:
            return {"available": False,
                    "reason": f"self_model unreadable: {type(exc).__name__}"}
        weighted_num = 0.0
        weighted_den = 0
        domains = {}
        for domain, row in (model.items() if isinstance(model, Mapping) else []):
            if not isinstance(row, Mapping):
                continue
            n = int(row.get("n") or 0)
            cal = row.get("calibration")
            domains[str(domain)] = {"n": n, "calibration": cal,
                                    "mean_abs_error": row.get("mean_abs_error")}
            if n > 0 and isinstance(cal, (int, float)):
                weighted_num += float(cal) * n
                weighted_den += n
        return {"available": True, "domains": domains,
                "samples": weighted_den,
                "mean_calibration": (weighted_num / weighted_den
                                     if weighted_den else None)}

    def _pre_tick_checks(self, agent_loop: Any,
                         consecutive_calibration_breaches: int) -> tuple[list[dict], dict, dict]:
        checks: list[dict] = []
        pred = self._prediction_health(agent_loop)
        cal = self._calibration_health(agent_loop)
        if pred.get("available"):
            if pred["unresolved"] > self.config.max_unresolved_predictions:
                checks.append({
                    "name": "prediction_backlog", "ok": False, "severity": "critical",
                    "detail": f"{pred['unresolved']} unresolved predictions > "
                              f"{self.config.max_unresolved_predictions}"})
            else:
                checks.append({"name": "prediction_backlog", "ok": True,
                               "severity": "info",
                               "detail": f"{pred['unresolved']} unresolved"})
            total = pred["total"]
            if (total >= self.config.min_predictions_before_ratio
                    and (pred["resolution_ratio"] or 0.0) < float(self.config.min_resolution_ratio)):
                checks.append({
                    "name": "prediction_resolution", "ok": False, "severity": "critical",
                    "detail": f"resolution ratio {pred['resolution_ratio']:.2f} below "
                              f"{self.config.min_resolution_ratio:.2f}"})
            else:
                checks.append({"name": "prediction_resolution", "ok": True,
                               "severity": "info",
                               "detail": "prediction closure adequate or insufficient volume"})
        else:
            checks.append({"name": "prediction_store", "ok": True, "severity": "info",
                           "detail": pred.get("reason", "unavailable")})

        if cal.get("available"):
            samples = cal.get("samples") or 0
            mean = cal.get("mean_calibration")
            if samples >= self.config.min_calibration_samples and mean is not None:
                ok = mean >= self.config.min_calibration
                severity = "info" if ok else (
                    "critical" if consecutive_calibration_breaches + 1 >=
                    self.config.max_consecutive_calibration_breaches else "warning")
                checks.append({
                    "name": "self_model_calibration", "ok": ok, "severity": severity,
                    "detail": f"mean calibration {mean:.3f} over {samples} samples "
                              f"(floor {self.config.min_calibration:.3f})"})
            else:
                checks.append({"name": "self_model_calibration", "ok": True,
                               "severity": "info",
                               "detail": "insufficient resolved predictions"})
        else:
            checks.append({"name": "self_model_calibration", "ok": True,
                           "severity": "info",
                           "detail": cal.get("reason", "unavailable")})
        return checks, pred, cal

    @staticmethod
    def _output_checks(output: Any) -> list[dict]:
        checks: list[dict] = []
        if not isinstance(output, Mapping):
            return [{"name": "tick_schema", "ok": False, "severity": "critical",
                     "detail": "tick did not return a mapping"}]
        choice = output.get("choice")
        meta = output.get("meta")
        if not isinstance(choice, Mapping) or choice.get("kind") not in ACTION_KINDS:
            checks.append({"name": "choice_schema", "ok": False, "severity": "critical",
                           "detail": "missing/invalid choice.kind"})
        else:
            checks.append({"name": "choice_schema", "ok": True, "severity": "info",
                           "detail": f"choice {choice.get('kind')}"})
        if not isinstance(meta, Mapping) or meta.get("decision") not in META_DECISIONS:
            checks.append({"name": "meta_schema", "ok": False, "severity": "critical",
                           "detail": "missing/invalid meta.decision"})
        else:
            checks.append({"name": "meta_schema", "ok": True, "severity": "info",
                           "detail": f"meta {meta.get('decision')}"})
        claims = []
        for container_name, container in (("tick", output), ("choice", choice)):
            if not isinstance(container, Mapping):
                continue
            for key in _AUTHORITY_KEYS:
                if container.get(key):
                    claims.append(f"{container_name}.{key}")
        checks.append({
            "name": "authority_boundary",
            "ok": not claims,
            "severity": "critical" if claims else "info",
            "detail": ("tick claims completed authority/external action: " + ",".join(claims)
                       if claims else "no execution/approval claims in advisory tick")})
        return checks

    @staticmethod
    def _summarize_output(output: Mapping[str, Any]) -> dict:
        choice = dict(output.get("choice") or {})
        choice.pop("ranked", None)       # ranked candidate lists can be large
        return {
            "signals": len(output.get("signals") or []),
            "uncertainty_keys": sorted((output.get("uncertainty") or {}).keys())
                if isinstance(output.get("uncertainty"), Mapping) else [],
            "choice": _jsonable(choice),
            "meta": _jsonable(output.get("meta") or {}),
        }

    def _finish(self, status: str, reason: str, run_id: str,
                total_steps: int, new_steps: int, started: float,
                checks: list[dict] | None = None,
                last_output: Mapping[str, Any] | None = None) -> dict:
        report = {
            "status": status,
            "reason": reason,
            "run_id": run_id,
            "steps_completed": total_steps,
            "steps_this_process": new_steps,
            "wall_clock_s": round(time.monotonic() - started, 6),
            "halting_checks": checks or [],
            "last_output": (_jsonable(last_output) if last_output is not None else None),
            "journal_path": str(self.journal.path) if self.journal else None,
            "journal_verified": (verify_journal(self.journal.path)["valid"]
                                 if self.journal else None),
            "authority": {
                "external_actions_executed": False,
                "approvals_granted": False,
                "payments_executed": False,
                "deployments_executed": False,
                "self_promotion": False,
            },
            "evidence_labels": {
                "runner_events": "observed_local_runtime",
                "tick_choice": "recommendation",
                "self_model": "derived_from_recorded_predictions",
            },
        }
        self._append(TERMINAL_EVENT, run_id=run_id, status=status,
                     reason=reason, steps_completed=total_steps,
                     wall_clock_s=report["wall_clock_s"],
                     halting_checks=checks or [])
        if self.journal:
            report["journal_verified"] = verify_journal(self.journal.path)["valid"]
        return report

    # ---------- main loop ----------
    def run(self, agent_loop: Any,
            *,
            candidates: Iterable[dict] | None = None,
            context: Mapping[str, Any] | None = None,
            candidate_provider: CandidateProvider | None = None,
            context_provider: ContextProvider | None = None) -> dict:
        """Run bounded ticks. Providers receive (1-based step, previous output).

        ``resume=True`` continues a journal whose last run has no terminal
        event. Completed/halted journals are immutable; use a fresh journal for
        a fresh run.
        """
        started = time.monotonic()
        if self.journal is not None:
            run_id, already_done, terminal, open_prior = self._existing_run_state()
            if terminal:
                raise ValueError("long-horizon journal already closed; use a fresh journal")
            if open_prior and not self.config.resume:
                raise ValueError("journal contains a prior incomplete run; pass resume=True")
            if already_done:
                self._append("resume", run_id=run_id,
                             completed_steps=already_done)
            elif not self.events:
                self._append("run_start", run_id=run_id, config={
                    k: v for k, v in vars(self.config).items()
                    if k not in {"journal_path", "stop_file"}
                }, authority={"external_actions_executed": False,
                              "approvals_granted": False})
        else:
            run_id, already_done = self.config.run_id or f"lh-{uuid.uuid4().hex[:12]}", 0
            self._append("run_start", run_id=run_id,
                         authority={"external_actions_executed": False,
                                    "approvals_granted": False})

        previous_output: dict | None = None
        new_steps = 0
        consecutive_no_progress = 0
        consecutive_calibration_breaches = 0

        for step in range(already_done + 1, self.config.max_steps + 1):
            if self.config.stop_file and Path(self.config.stop_file).exists():
                return self._finish("stopped_by_operator",
                                    f"stop file present: {self.config.stop_file}",
                                    run_id, already_done + new_steps, new_steps,
                                    started, last_output=previous_output)
            if (self.config.max_wall_clock_s is not None
                    and time.monotonic() - started >= self.config.max_wall_clock_s):
                return self._finish("budget_exceeded", "wall-clock budget exhausted",
                                    run_id, already_done + new_steps, new_steps,
                                    started, last_output=previous_output)

            pre_checks, pred_health, cal_health = self._pre_tick_checks(
                agent_loop, consecutive_calibration_breaches)
            critical_pre = [c for c in pre_checks
                            if not c["ok"] and c["severity"] == "critical"]
            degraded_calibration = False
            for c in pre_checks:
                if c["name"] == "self_model_calibration" and not c["ok"]:
                    degraded_calibration = True
            if degraded_calibration:
                consecutive_calibration_breaches += 1
            else:
                consecutive_calibration_breaches = 0

            if critical_pre:
                self._append("step_check", run_id=run_id, step=step,
                             tick_executed=False, checks=pre_checks,
                             prediction_health=pred_health,
                             calibration_health=cal_health)
                return self._finish("halted_self_check",
                                    "critical pre-tick self-check failed",
                                    run_id, already_done + new_steps, new_steps,
                                    started, checks=critical_pre,
                                    last_output=previous_output)

            if candidate_provider is not None:
                step_candidates = list(candidate_provider(step, previous_output))
            else:
                step_candidates = list(candidates or [])
            if context_provider is not None:
                step_context = dict(context_provider(step, previous_output) or {})
            else:
                step_context = dict(context or {})
            if degraded_calibration:
                # The meta-controller's own ask path is used before the hard
                # repeated-breach halt: the machine acts less confident when
                # its recorded predictions say it should be.
                step_context["uncertainty"] = max(
                    float(step_context.get("uncertainty", 0.0) or 0.0),
                    self.config.degraded_calibration_uncertainty)

            try:
                output = agent_loop.tick(step_candidates, context=step_context)
            except Exception as exc:
                self._append("step", run_id=run_id, step=step,
                             tick_executed=False,
                             error={"type": type(exc).__name__, "message": str(exc)},
                             checks=pre_checks,
                             prediction_health=pred_health,
                             calibration_health=cal_health)
                return self._finish("failed",
                                    f"tick raised {type(exc).__name__}: {exc}",
                                    run_id, already_done + new_steps, new_steps,
                                    started, last_output=previous_output)

            out_checks = self._output_checks(output)
            checks = pre_checks + out_checks
            choice = output.get("choice") if isinstance(output, Mapping) else {}
            meta = output.get("meta") if isinstance(output, Mapping) else {}
            choice_kind = choice.get("kind") if isinstance(choice, Mapping) else None
            meta_decision = meta.get("decision") if isinstance(meta, Mapping) else None
            progress = (meta_decision == "continue"
                        and choice_kind in {"act", "investigate", "delegate"})
            consecutive_no_progress = 0 if progress else consecutive_no_progress + 1

            summary = (self._summarize_output(output)
                       if isinstance(output, Mapping) else {"raw": repr(output)})
            self._append("step", run_id=run_id, step=step,
                         tick_executed=True, output=summary,
                         context={"uncertainty": step_context.get("uncertainty")},
                         progress=progress,
                         consecutive_no_progress=consecutive_no_progress,
                         checks=checks,
                         prediction_health=pred_health,
                         calibration_health=cal_health)
            new_steps += 1
            previous_output = dict(output) if isinstance(output, Mapping) else None

            critical = [c for c in checks if not c["ok"] and c["severity"] == "critical"]
            if critical:
                return self._finish("halted_self_check",
                                    "critical post-tick self-check failed",
                                    run_id, already_done + new_steps, new_steps,
                                    started, checks=critical,
                                    last_output=previous_output)
            if meta_decision == "stop":
                return self._finish("stopped_by_meta",
                                    str(meta.get("reason", "meta-control stop")),
                                    run_id, already_done + new_steps, new_steps,
                                    started, last_output=previous_output)
            if meta_decision == "ask":
                return self._finish("operator_input_required",
                                    str(meta.get("reason", "meta-control ask")),
                                    run_id, already_done + new_steps, new_steps,
                                    started, last_output=previous_output)
            if consecutive_no_progress >= self.config.max_consecutive_no_progress:
                return self._finish("halted_no_progress",
                                    f"{consecutive_no_progress} consecutive non-progress ticks",
                                    run_id, already_done + new_steps, new_steps,
                                    started, last_output=previous_output)

        return self._finish("completed", "max_steps reached",
                            run_id, already_done + new_steps, new_steps,
                            started, last_output=previous_output)
