"""Static inventory of tenant-bearing database access surfaces.

The inventory is a review aid, not a security proof. It finds Python functions
that both access a database and appear venture-scoped, records locally visible
guard calls, and pins the sensitive read entry points migrated in v1.
"""
from __future__ import annotations

import ast
from pathlib import Path
from typing import Any


PROTOCOL = "tenant-data-surface-v1"
SCAN_ROOTS = ("ops", "scripts", "cockpit")
DB_CALLS = {"execute", "executemany", "executescript"}
GUARDS = {"require", "require_tenant_access", "require_tenant_read",
          "tenant_readable_ventures", "_authorize_read",
          "_authorize_write", "_scope", "_authorize_org",
          "_authorize_operator", "_read_scope", "_gate",
          "_read_gate"}

# These are public sensitive reads that must not silently lose their guard.
REQUIRED_GUARDED_READS = {
    "ops/economic_world_model.py:EconomicWorldModel.state":
        "data:research:read",
    "ops/economic_world_model.py:EconomicWorldModel.conflicts":
        "data:research:read",
    "ops/economic_world_model.py:EconomicWorldModel.edges":
        "data:research:read",
    "ops/economic_world_model.py:EconomicWorldModel.exposure":
        "data:research:read",
    "ops/safety_kernel.py:EconomicSafetyKernel.evaluate":
        "data:financial:read",
    "ops/software_commerce.py:SoftwareCommerce.stage":
        "data:order:read",
    "ops/software_commerce.py:SoftwareCommerce.verify_chain":
        "data:order:read",
    "ops/software_commerce.py:SoftwareCommerce.projection":
        "data:order:read",
    "ops/execution_fabric.py:ExecutionFabric.status":
        "data:workflow:read",
    "cockpit/app.py:_marketplace_snapshot":
        "data:marketplace_aggregate:read",
    "ops/approvals.py:Approvals._read_scope": "data:approval:read",
    "ops/approvals.py:Approvals.orphan_receipts": "data:approval:read",
    "ops/authorization.py:AuthorizationLedger.get":
        "data:authorization:read",
    "ops/authorization.py:AuthorizationLedger.list":
        "data:authorization:read",
    "ops/authorization.py:AuthorizationLedger.verify":
        "data:authorization:read",
    "ops/brain_jobs.py:get": "data:model_job:read",
    "ops/tenant_contacts.py:TenantContactBook._resolve":
        "data:contact:read",
    "ops/tenant_contacts.py:TenantContactBook.eligibility":
        "data:contact:read",
    "ops/tenant_contacts.py:TenantContactBook.is_suppressed":
        "data:contact:read",
    "ops/tenant_contacts.py:TenantContactBook.list":
        "data:contact:read",
    "ops/tenant_contacts.py:TenantContactBook.resolve_email":
        "data:contact:read",
    "ops/customer.py:session_summary": "data:contact:read",
    "ops/entitlements.py:EntitlementService.get": "data:entitlement:read",
    "ops/entitlements.py:EntitlementService.list": "data:entitlement:read",
    "ops/entitlements.py:EntitlementService.effective_access":
        "data:entitlement:read",
    "ops/entitlements.py:EntitlementService.replay":
        "data:entitlement:read",
    "ops/financial_journal.py:FinancialJournal.get_account":
        "data:financial:read",
    "ops/financial_journal.py:FinancialJournal.get_entry":
        "data:financial:read",
    "ops/financial_journal.py:FinancialJournal.reconciliation_queue":
        "data:financial:read",
    "ops/financial_journal.py:FinancialJournal.trial_balance":
        "data:financial:read",
    "ops/financial_journal.py:FinancialJournal.verify":
        "data:financial:read",
    "ops/outcome_orders.py:OutcomeOrderService.replay_order":
        "data:order:read",
    "ops/outcome_orders.py:OutcomeOrderService.resolve_subject":
        "data:research:read",
    "ops/operator_time.py:totals": "data:economic:read",
    "ops/selection_closeout.py:closeout_report":
        "data:selection:read",
    "ops/selection_closeout.py:followups_due":
        "data:selection:read",
    "ops/software_selection.py:SoftwareSelectionService.replay":
        "data:selection:read",
    "ops/software_selection_screen.py:build_selection_screen":
        "data:selection:read",
    "ops/tenant_access.py:TenantAccess.organization_view":
        "data:organization:read",
    "ops/evidence_guard.py:memory_snapshot": "data:research:read",
    "ops/evidence_guard.py:report_snapshot": "data:research:read",
    "ops/evidence_guard.py:review_context": "data:research:read",
    "ops/kernel.py:Operator.evidence_bundle": "data:research:read",
    "ops/kernel.py:Operator.get_artifacts": "data:research:read",
    "ops/kernel.py:Operator.read_pool": "data:research:read",
    "ops/kernel.py:Operator.task_table": "data:task:read",
    "ops/kernel.py:Operator.score_episode": "data:process:read",
    "ops/agent_loop.py:AgentLoop.self_model": "data:process:read",
    "ops/agent_loop.py:AgentLoop.memory": "data:research:read",
    "ops/goals.py:GoalEngine.require_execution": "data:goal:read",
    "ops/sensing.py:Sensor.pending": "data:signal:read",
    "ops/research.py:ResearchEngine.confidence_profile":
        "data:research:read",
    "ops/web_research.py:web_brief": "data:research:read",
    "ops/agentos.py:AgentOS.monitor_tick": "data:process:read",
    "ops/controls.py:Controls.is_paused": "data:control:read",
    "ops/venture.py:Venture.escalation_queue": "data:venture:read",
    "ops/venture.py:Venture.balance": "data:venture:read",
    "ops/venture.py:Venture.board": "data:venture:read",
    "ops/commercial.py:CommercialCycle.report": "data:commercial:read",
    "ops/commercial.py:CommercialCycle.capability_report":
        "data:commercial:read",
    "ops/executive.py:ExecutiveCore.goal": "data:goal:read",
    "ops/executive.py:ExecutiveCore.stale_beliefs": "data:exec:read",
    "ops/entrepreneur.py:EntrepreneurEngine.pain_gate":
        "data:venture:read",
    "ops/entrepreneur.py:EntrepreneurEngine.burn_check":
        "data:venture:read",
    "ops/entrepreneur.py:EntrepreneurEngine.assess_business":
        "data:venture:read",
    "ops/entrepreneur.py:EntrepreneurEngine.tick": "data:venture:read",
    "ops/entrepreneur.py:EntrepreneurEngine.commercial_cycle":
        "data:venture:read",
    "ops/autonomy.py:AutonomyPolicy.promotion_review":
        "data:autonomy:read",
    "ops/autonomy.py:AutonomyPolicy.self_funding_status":
        "data:economic:read",
    "ops/memory.py:MemorySystem._owned_memory": "data:research:read",
    "ops/memory.py:MemorySystem._visible_rows": "data:research:read",
    "ops/memory.py:MemorySystem.due": "data:research:read",
    "ops/research.py:ResearchEngine._owned_contract":
        "data:research:read",
    "ops/research.py:ResearchEngine._owned_hypothesis":
        "data:research:read",
    "ops/research.py:ResearchEngine.evaluate_policy":
        "data:research:read",
    "ops/research.py:ResearchEngine.is_stale": "data:research:read",
    "scripts/sleep_cycle.py:stage_attribute": "data:research:read",
    "scripts/sleep_cycle.py:stage_rebuild": "data:research:read",
    "ops/field_trial.py:FieldTrial.evidence": "data:field_trial:read",
    "ops/field_trial.py:FieldTrial.report": "data:field_trial:read",
    "ops/hive.py:Hive.token_allows": "data:hive:read",
    "ops/hive.py:Hive.inbox": "data:hive:read",
    "ops/hive.py:Hive.read": "data:hive:read",
    "ops/hive.py:Hive.history": "data:hive:read",
    "ops/hive.py:Hive.ready_tasks": "data:hive:read",
    "ops/hive.py:Hive.blocked_tasks": "data:hive:read",
    "ops/hive.py:Hive.contest": "data:hive:read",
    "ops/hive.py:Hive.verify_independence": "data:hive:read",
    "ops/hive.py:Hive.calibration": "data:hive:read",
    "ops/hive.py:Hive.meta_coordinate": "data:hive:read",
    "ops/founder.py:FounderLoop.step": "data:task:read",
    "ops/agents.py:VerifierAgent.sweep": "data:research:read",
    "ops/metrics.py:sync_send_evidence": "data:process:read",
    "ops/tenant_contacts.py:TenantContactBridge.verify": "data:contact:read",
    "ops/business_gates.py:assess_business": "data:venture:read",
    "ops/decision_spine.py:build_context": "data:venture:read",
    "ops/adapters.py:make_analytics_snapshot": "data:venture:read",
    "scripts/weekly_report.py:build": "data:venture:read",
    "scripts/venture_decision_report.py:_pending_marketplace":
        "data:process:read",
    "scripts/commercial_readiness.py:run": "data:commercial:read",
    "ops/long_horizon.py:LongHorizonAgentRunner._prediction_health":
        "data:process:read",
}

# This screen contains no database query itself; it delegates to the guarded
# replay entry point. The declaration is verified against real source paths and
# the target must remain in REQUIRED_GUARDED_READS.
REQUIRED_DELEGATED_READS = {
    "ops/approvals.py:Approvals.expire_old":
        "ops/approvals.py:Approvals._read_scope",
    "ops/approvals.py:Approvals.history":
        "ops/approvals.py:Approvals._read_scope",
    "ops/approvals.py:Approvals.pending":
        "ops/approvals.py:Approvals._read_scope",
    "ops/outcome_order_screen.py:build_order_screen":
        "ops/outcome_orders.py:OutcomeOrderService.replay_order",
    "scripts/approval_exec.py:main":
        "ops/metrics.py:sync_send_evidence",
    "scripts/research_web.py:main":
        "ops/web_research.py:web_brief",
    "scripts/customer_interview.py:main":
        "ops/customer.py:session_summary",
    "scripts/founder_tick.py:main":
        "ops/selection_closeout.py:followups_due",
}

REQUIRED_GUARDED_MUTATIONS = {
    "ops/economic_world_model.py:EconomicWorldModel.add_entity":
        "research:write",
    "ops/economic_world_model.py:EconomicWorldModel.assert_fact":
        "research:write",
    "ops/economic_world_model.py:EconomicWorldModel.link":
        "research:write",
    "ops/safety_kernel.py:EconomicSafetyKernel.set_policy":
        "financial:configure",
    "ops/safety_kernel.py:EconomicSafetyKernel.record_cash":
        "financial:configure",
    "ops/safety_kernel.py:EconomicSafetyKernel.release":
        "financial:configure",
    "ops/safety_kernel.py:EconomicSafetyKernel.reserve":
        "financial:write",
    "ops/safety_kernel.py:EconomicSafetyKernel.settle":
        "financial:write",
    "ops/software_commerce.py:SoftwareCommerce.list_software":
        "order:write",
    "ops/software_commerce.py:SoftwareCommerce.approve":
        "order:write",
    "ops/software_commerce.py:SoftwareCommerce.advance":
        "order:write",
    "ops/software_commerce.py:SoftwareCommerce.record_outcome":
        "order:write",
    "ops/execution_fabric.py:ExecutionFabric.define":
        "workflow:write",
    "ops/execution_fabric.py:ExecutionFabric.run_step":
        "workflow:write",
    "ops/approvals.py:Approvals.request": "approval:request",
    "ops/approvals.py:Approvals.decide": "approval:decide",
    "ops/approvals.py:Approvals.execute": "approval:execute",
    "ops/authorization.py:AuthorizationLedger.issue":
        "authorization:issue",
    "ops/authorization.py:AuthorizationLedger.revoke":
        "authorization:revoke",
    "ops/brain_jobs.py:enqueue": "brain:enqueue",
    "ops/brain_jobs.py:run_pending": "brain:execute",
    "ops/tenant_contacts.py:TenantContactBridge.bind": "contact:bind",
    "ops/tenant_contacts.py:TenantContactBridge.release": "contact:bind",
    "ops/controls.py:Controls.require": "controls:intervene",
    "ops/tool_registry.py:TrustedToolRegistry.execute": "tool:execute",
    "ops/tenant_contacts.py:TenantContactBook.add": "contact:add",
    "ops/tenant_contacts.py:TenantContactBook.import_csv": "contact:add",
    "ops/tenant_contacts.py:TenantContactBook.resolve_email":
        "contact:resolve",
    "ops/tenant_contacts.py:TenantContactBook.suppress":
        "contact:suppress",
    "ops/customer.py:delete_session": "customer:session:delete",
    "ops/evidence_guard.py:bind_task_evidence": "research:write",
    "ops/kernel.py:Operator.commit_report": "research:write",
    "ops/kernel.py:Operator.grant": "permission:grant",
    "ops/kernel.py:Operator.revoke": "permission:revoke",
    "ops/kernel.py:Operator.reconcile_tool_receipt":
        "receipt:reconcile",
    "ops/agent_loop.py:AgentLoop.predict": "loop:predict",
    "ops/agent_loop.py:AgentLoop.observe_result": "loop:observe",
    "ops/goals.py:GoalEngine.lock_contract": "goal:contract",
    "ops/goals.py:GoalEngine.review_contract": "goal:review",
    "ops/self_improve.py:SelfImproveLoop.freeze_release": "release:freeze",
    "ops/capability_map.py:file_intake": "improve:intake",
    "ops/sensing.py:Sensor._signal": "sense:emit",
    "ops/sensing.py:Sensor.resolve_signal": "sense:resolve",
    "ops/research_observer.py:ResearchObserver.create": "research:write",
    "ops/web_research.py:record_source_origin": "research:write",
    "ops/controls.py:Controls.monitor": "controls:monitor",
    "ops/controls.py:Controls.customer_event": "controls:event",
    "ops/cognitive_runtime.py:UnifiedCognitiveRuntime.run":
        "cognitive:run",
    "ops/kernel.py:Operator.spawn_task": "task:spawn",
    "ops/kernel.py:Operator.store_artifact": "research:write",
    "ops/kernel.py:Operator.submit_report": "research:write",
    "ops/kernel.py:Operator.verify_report": "research:write",
    "ops/memory.py:MemorySystem.admit": "research:write",
    "ops/memory.py:MemorySystem.consolidate": "research:write",
    "ops/memory.py:MemorySystem.correct": "research:correct",
    "ops/memory.py:MemorySystem.delete": "research:delete",
    "ops/memory.py:MemorySystem.invalidate": "research:correct",
    "ops/memory.py:MemorySystem.link": "research:write",
    "ops/outcome_orders.py:OutcomeOrderService.record_claim":
        "research:write",
    "ops/operator_time.py:record": "operator_time:record",
    "ops/outcome_orders.py:OutcomeOrderService.withdraw_consent":
        "order:consent:withdraw",
    "ops/research.py:ResearchEngine.add_hypothesis": "research:write",
    "ops/research.py:ResearchEngine.generate_attacks": "research:write",
    "ops/research.py:ResearchEngine.invalidate": "research:correct",
    "ops/research.py:ResearchEngine.link_evidence": "research:write",
    "ops/research.py:ResearchEngine.next_investigations":
        "research:write",
    "ops/research.py:ResearchEngine.open_contract": "research:write",
    "ops/research.py:ResearchEngine.record_decision_outcome":
        "research:write",
    "ops/research.py:ResearchEngine.record_replication":
        "research:write",
    "ops/research.py:ResearchEngine.resolve_attack": "research:write",
    "ops/research.py:ResearchEngine.set_boundary": "research:write",
    "ops/research.py:ResearchEngine.synthesize": "research:export",
    "ops/tenant_access.py:TenantAccess.bind_venture":
        "tenant:venture:bind",
    "ops/tenant_access.py:TenantAccess.release_venture":
        "tenant:venture:release",
    "ops/venture.py:Venture.add_contact": "venture:contact",
    "ops/venture.py:Venture.add_offer": "venture:offer",
    "ops/venture.py:Venture.open_experiment": "venture:experiment",
    "ops/venture.py:Venture.amend_experiment": "venture:experiment",
    "ops/venture.py:Venture.lock_experiment": "experiment:lock",
    "ops/venture.py:Venture.add_opportunity": "venture:opportunity",
    "ops/venture.py:Venture.corroborate_opportunity":
        "venture:opportunity",
    "ops/venture.py:Venture.record_pattern": "venture:pattern",
    "ops/venture.py:Venture.escalate": "venture:escalate",
    "ops/venture.py:Venture.drain_escalations": "venture:escalate",
    "ops/venture.py:Venture.record_outcome": "venture:outcome",
    "ops/venture.py:Venture.cash": "venture:cash",
    "ops/commercial.py:CommercialCycle.create_case": "commercial:case",
    "ops/commercial.py:CommercialCycle.draft_offer": "commercial:offer",
    "ops/commercial.py:CommercialCycle.record": "commercial:record",
    "ops/commercial.py:CommercialCycle.review": "commercial:review",
    "ops/commercial.py:CommercialCycle.close": "commercial:close",
    "ops/executive.py:ExecutiveCore.compile_goal": "exec:goal",
    "ops/executive.py:ExecutiveCore.record_belief": "exec:belief",
    "ops/executive.py:ExecutiveCore.tick": "exec:tick",
    "ops/entrepreneur.py:EntrepreneurEngine.record_pain":
        "entrepreneur:pain",
    "ops/entrepreneur.py:EntrepreneurEngine.score_opportunity":
        "entrepreneur:score",
    "ops/entrepreneur.py:EntrepreneurEngine.unit_economics":
        "entrepreneur:economics",
    "ops/entrepreneur.py:EntrepreneurEngine.cashflow_survival":
        "entrepreneur:cashflow",
    "scripts/sleep_cycle.py:stage_consolidate": "research:write",
    "ops/field_trial.py:FieldTrial.create": "field_trial:create",
    "ops/field_trial.py:FieldTrial.consent": "field_trial:consent",
    "ops/field_trial.py:FieldTrial.constraints": "field_trial:configure",
    "ops/field_trial.py:FieldTrial.sampling": "field_trial:configure",
    "ops/field_trial.py:FieldTrial.record": "field_trial:record",
    "ops/field_trial.py:FieldTrial.followup": "field_trial:record",
    "ops/field_trial.py:FieldTrial.freeze": "field_trial:decide",
    "ops/field_trial.py:FieldTrial.recommend": "field_trial:decide",
    "ops/field_trial.py:FieldTrial.start": "field_trial:decide",
    "ops/field_trial.py:FieldTrial.stop": "field_trial:decide",
    "ops/field_trial.py:FieldTrial.close": "field_trial:decide",
    "ops/field_trial.py:FieldTrial.review": "field_trial:review",
    "ops/hive.py:Hive.spawn": "hive:agent",
    "ops/hive.py:Hive.terminate": "hive:agent",
    "ops/hive.py:Hive.transition": "hive:agent",
    "ops/hive.py:Hive.evaluate_agent": "hive:agent",
    "ops/hive.py:Hive.post": "hive:message",
    "ops/hive.py:Hive.write": "hive:write",
    "ops/hive.py:Hive.add_task": "hive:task",
    "ops/hive.py:Hive.assign": "hive:task",
    "ops/hive.py:Hive.complete_task": "hive:task",
    "ops/hive.py:Hive.reclaim_stale": "hive:task",
    "ops/hive.py:Hive.submit": "hive:task",
    "ops/hive.py:Hive.referee": "hive:task",
    "ops/revenue.py:RevenueGraph.emit": "revenue:emit",
}


def _call_name(node: ast.Call) -> str | None:
    function = node.func
    if isinstance(function, ast.Attribute):
        return function.attr
    if isinstance(function, ast.Name):
        return function.id
    return None


def _strings(node: ast.AST) -> list[str]:
    return [child.value for child in ast.walk(node)
            if isinstance(child, ast.Constant)
            and isinstance(child.value, str)]


def _access_kinds(text: str) -> list[str]:
    upper = text.upper()
    kinds = []
    if any(word in upper for word in ("SELECT ", "PRAGMA ", "WITH ")):
        kinds.append("read")
    if any(word in upper for word in (
            "INSERT ", "UPDATE ", "DELETE ", "REPLACE ", "ALTER ",
            "CREATE ", "DROP ")):
        kinds.append("write")
    return kinds or ["unknown"]


def _function_rows(tree: ast.AST, relative: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []

    def walk(body, class_name: str | None = None):
        for node in body:
            if isinstance(node, ast.ClassDef):
                walk(node.body, node.name)
                continue
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            calls = [child for child in ast.walk(node)
                     if isinstance(child, ast.Call)]
            has_db_call = any(_call_name(call) in DB_CALLS for call in calls)
            has_guard_call = any(_call_name(call) in GUARDS for call in calls)
            if not has_db_call and not has_guard_call:
                continue
            text = "\n".join(_strings(node))
            args = {arg.arg for arg in (
                list(node.args.posonlyargs) + list(node.args.args) +
                list(node.args.kwonlyargs))}
            venture_scoped = (
                "venture_id" in text.lower() or
                any(isinstance(child, ast.Attribute) and
                    child.attr in {"venture_id", "vid"}
                    for child in ast.walk(node)) or
                bool(args & {"venture_id", "venture", "vid"}) or
                has_guard_call)
            if not venture_scoped:
                continue
            guards = sorted({_call_name(call) for call in calls
                             if _call_name(call) in GUARDS})
            name = f"{class_name}.{node.name}" if class_name else node.name
            rows.append({
                "surface": f"{relative}:{name}",
                "file": relative,
                "function": name,
                "line": node.lineno,
                "access": _access_kinds(text) if has_db_call else ["delegated"],
                "direct_guards": guards,
                "tenant_filter_visible": "venture_id" in text.lower(),
            })
    walk(getattr(tree, "body", []))
    return rows


def inventory(root: str | Path) -> list[dict[str, Any]]:
    base = Path(root).resolve()
    rows = []
    for folder in SCAN_ROOTS:
        directory = base / folder
        if not directory.is_dir():
            continue
        for path in sorted(directory.rglob("*.py")):
            relative = path.relative_to(base).as_posix()
            try:
                tree = ast.parse(path.read_text(encoding="utf-8"),
                                 filename=relative)
            except (OSError, UnicodeError, SyntaxError) as exc:
                rows.append({"surface": relative, "file": relative,
                             "function": None, "line": None,
                             "access": ["parse_error"],
                             "direct_guards": [],
                             "tenant_filter_visible": False,
                             "error": type(exc).__name__})
                continue
            rows.extend(_function_rows(tree, relative))
    return sorted(rows, key=lambda row: (
        row["file"], row["line"] if row["line"] is not None else -1,
        row["function"] or ""))


def _surface_call_names(base: Path, surface: str) -> set[str]:
    """Return call names in one declared function surface."""
    relative, qualified = surface.split(":", 1)
    class_name, separator, function_name = qualified.rpartition(".")
    try:
        tree = ast.parse((base / relative).read_text(encoding="utf-8"),
                         filename=relative)
    except (OSError, UnicodeError, SyntaxError):
        return set()
    body = tree.body
    if separator:
        classes = [node for node in body
                   if isinstance(node, ast.ClassDef)
                   and node.name == class_name]
        if not classes:
            return set()
        body = classes[0].body
    for node in body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and \
                node.name == function_name:
            return {_call_name(call) for call in ast.walk(node)
                    if isinstance(call, ast.Call) and _call_name(call)}
    return set()


def report(root: str | Path) -> dict[str, Any]:
    base = Path(root).resolve()
    rows = inventory(base)
    indexed = {row["surface"]: row for row in rows}
    required = []
    errors = []
    for surface, action in REQUIRED_GUARDED_READS.items():
        row = indexed.get(surface)
        guarded = bool(row and any(
            guard in row["direct_guards"] for guard in
            ("require_tenant_read", "tenant_readable_ventures",
             "_authorize_read", "_scope", "_read_gate")))
        required.append({"surface": surface, "action": action,
                         "present": row is not None,
                         "directly_guarded": guarded})
        if row is None:
            errors.append(f"required surface missing: {surface}")
        elif not guarded:
            errors.append(f"required tenant-read guard missing: {surface}")
    delegated = []
    for surface, target in REQUIRED_DELEGATED_READS.items():
        path_text = surface.split(":", 1)[0]
        present = (base / path_text).is_file()
        target_call = target.split(":", 1)[-1].rsplit(".", 1)[-1]
        delegates = target_call in _surface_call_names(base, surface)
        target_guarded = any(
            row["surface"] == target and row["directly_guarded"]
            for row in required)
        delegated.append({"surface": surface, "target": target,
                          "present": present, "delegates": delegates,
                          "target_guarded": target_guarded})
        if not present:
            errors.append(f"delegating surface missing: {surface}")
        if present and not delegates:
            errors.append(
                f"delegating surface no longer calls guard target: {surface}")
        if not target_guarded:
            errors.append(f"delegated guard target invalid: {target}")
    mutations = []
    for surface, action in REQUIRED_GUARDED_MUTATIONS.items():
        row = indexed.get(surface)
        guarded = bool(row and any(
            guard in row["direct_guards"] for guard in
            ("require_tenant_access", "_authorize_write", "_gate")))
        mutations.append({"surface": surface, "action": action,
                          "present": row is not None,
                          "directly_guarded": guarded})
        if row is None:
            errors.append(f"required mutation surface missing: {surface}")
        elif not guarded:
            errors.append(f"required tenant guard missing: {surface}")
    directly_guarded = [row for row in rows if row["direct_guards"]]
    unguarded = [row for row in rows if not row["direct_guards"]]
    return {
        "protocol_id": PROTOCOL,
        "valid": not errors,
        "errors": errors,
        "scan_roots": list(SCAN_ROOTS),
        "surface_count": len(rows),
        "directly_guarded_count": len(directly_guarded),
        "unmigrated_surface_count": len(unguarded),
        "required_guarded_reads": required,
        "required_delegated_reads": delegated,
        "required_guarded_mutations": mutations,
        "unmigrated_surfaces": unguarded,
        "static_inventory_is_security_proof": False,
        "complete_query_coverage": False,
        "production_isolation_qualified": False,
    }
