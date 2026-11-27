"""Full-system architecture registry and repository drift checks.

This module is an architecture fitness function, not an authority or
orchestration layer. It validates that the canonical architecture contract
matches the repository's current control planes, retired/model routes,
read-only integration seams, target-layer claims and operator-facing docs.
It never writes to the repositories it inspects.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Mapping

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "audit/full_system_architecture_v1.json"
PROTOCOL = "full-system-architecture-v1"

PLANE_IDS = (
    "evidence_authority",
    "cognitive_decision",
    "world_model_planning",
    "model_training",
    "evaluation_promotion",
    "execution_provider",
    "venture_lifecycle",
    "marketplace_commercial",
    "security_privacy_resilience",
    "operator_experience",
)
ADVISORY_PLANES = {
    "cognitive_decision", "world_model_planning", "model_training",
    "evaluation_promotion", "venture_lifecycle", "marketplace_commercial",
    "operator_experience",
}
PLANE_FIELDS = {
    "id", "name", "status", "execution_authority", "implementation_paths",
    "authority_effect", "known_limits",
}

FLOW_IDS = (
    "evidence_decision_outcome",
    "protected_external_action",
    "simulation_decision",
    "training_evaluation_promotion",
    "tenant_revocation",
    "correction_invalidation",
    "recovery_verification",
)
FLOW_ORDER = {
    "protected_external_action": (
        ("operator_decision", "kernel_execute_tool"),
        ("kernel_execute_tool", "bounded_provider"),
        ("bounded_provider", "receipt"),
    ),
    "simulation_decision": (
        ("world_model_simulation", "decision_certificate"),
        ("decision_certificate", "advisory_decision_envelope"),
    ),
    "training_evaluation_promotion": (
        ("frozen_hash_pin", "paired_evaluation"),
        ("promotion_recommendation", "operator_promotion_decision"),
    ),
    "tenant_revocation": (
        ("operator_revocation", "kernel_tenant_deny"),
        ("kernel_tenant_deny", "audit_event"),
    ),
    "correction_invalidation": (
        ("evidence_correction", "claim_dependency_invalidation"),
        ("claim_dependency_invalidation", "review_queue"),
    ),
}

LAYER_IDS = ("L0", "L1", "L2", "L3", "L4", "L5")
EXPECTED_LAYER_STATUS = {
    "L0": "as_built_with_known_gaps",
    "L1": "partial_adapter_built",
    "L2": "experimental_positive_not_shipped",
    "L3": "measured_negative_deleted",
    "L4": "experimental_positive_not_shipped",
    "L5": "target_design_only",
}

ROUTE_IDS = (
    "kimi_k3_compact", "loop_transformer", "ranker_family",
    "nanbeige4_1", "qwen3_5_2b", "aean_model_v1",
)
EXPECTED_ROUTE_STATUS = {
    "kimi_k3_compact": "reference_built",
    "loop_transformer": "reference_measured_neutral",
    "ranker_family": "experimental_decision_aid",
    "nanbeige4_1": "registered_weights_missing",
    "qwen3_5_2b": "retired",
    "aean_model_v1": "skeleton_reference_untrained",
}

GAP_STATUSES = {
    "open", "partially_mitigated", "read_only_projection_done",
    "operator_blocked", "external_review_required",
}
EXPECTED_GAP_STATUS = {
    "CG-01": "partially_mitigated",
    "CG-02": "read_only_projection_done",
    "CG-03": "read_only_projection_done",
    "CG-04": "operator_blocked",
    "CG-05": "partially_mitigated",
    "CG-06": "partially_mitigated",
    "CG-07": "operator_blocked",
    "EOS-01": "partially_mitigated",
    "EOS-02": "partially_mitigated",
    "EOS-03": "partially_mitigated",
    "EOS-04": "read_only_projection_done",
    "EOS-05": "external_review_required",
    "EOS-06": "operator_blocked",
    "EOS-07": "external_review_required",
    "EOS-08": "operator_blocked",
    "MKT-01": "partially_mitigated",
    "MKT-02": "external_review_required",
    "MKT-03": "partially_mitigated",
    "MKT-04": "partially_mitigated",
    "MKT-05": "partially_mitigated",
    "MKT-06": "read_only_projection_done",
    "MKT-07": "open",
    "MKT-08": "operator_blocked",
    "MKT-09": "partially_mitigated",
}
GAP_IDS = tuple(EXPECTED_GAP_STATUS)

CONTROL_STATUSES = {"built", "partial", "prototype", "target_not_built"}
CONTROL_IDS = (
    "policy_decision_enforcement",
    "end_to_end_decision_trace",
    "tenant_security",
    "privacy_data_governance",
    "resilience_recovery",
    "evaluation_governance",
    "observability_operator_load",
    "financial_controls",
    "connector_supply_chain",
    "model_risk_management",
)
EXPECTED_CONTROL_STATUS = {
    "policy_decision_enforcement": "partial",
    "end_to_end_decision_trace": "partial",
    "tenant_security": "partial",
    "privacy_data_governance": "partial",
    "resilience_recovery": "prototype",
    "evaluation_governance": "built",
    "observability_operator_load": "partial",
    "financial_controls": "prototype",
    "connector_supply_chain": "partial",
    "model_risk_management": "partial",
}

TRUE_INVARIANTS = {
    "cognition_advisory_only",
    "kernel_independent",
    "operator_root_authority",
    "approval_required_for_external_effects",
    "idempotent_execution_required",
    "cancellation_required",
    "evidence_hash_chained",
    "provenance_labels_required",
    "simulation_separate_from_observation",
    "corrections_invalidate_dependents",
    "unknown_distinct_from_zero",
    "evaluation_is_append_only",
    "frozen_artifacts_immutable",
    "model_promotion_requires_operator",
    "no_auto_download",
}
FALSE_INVARIANTS = {
    "payment_execution_enabled",
    "purchase_authorization_enabled",
    "model_self_promotion_enabled",
    "learning_can_modify_authority",
    "simulated_results_count_as_observed",
    "production_qualified",
    "scale_authorized",
    "external_actions_authorized",
    "real_world_competence_demonstrated",
}

RETIREMENT_DATE = "2026-11-26"
RETIREMENT_BAD_DATE = "2026-11-27"


def load_architecture(path: str | Path = DEFAULT) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _inside(root: Path, rel: Any) -> tuple[Path | None, str | None]:
    if not isinstance(rel, str) or not rel:
        return None, "path must be a non-empty repository-relative string"
    if rel.startswith(("/", "\\")) or re.match(r"^[A-Za-z]:[\\/]", rel):
        return None, f"path is absolute: {rel}"
    try:
        path = (root / rel).resolve()
        path.relative_to(root.resolve())
    except (OSError, ValueError):
        return None, f"path escapes repository: {rel}"
    return path, None


def _check_paths(value: Any, label: str, root: Path, errors: list[str],
                 *, allow_empty: bool = False) -> None:
    if not isinstance(value, list):
        errors.append(f"{label} must be a path list")
        return
    if not value:
        if not allow_empty:
            errors.append(f"{label} must not be empty")
        return
    for rel in value:
        path, error = _inside(root, rel)
        if error:
            errors.append(f"{label}: {error}")
        elif not path.exists():
            errors.append(f"{label}: missing path {rel}")


def _read_text(root: Path, rel: str,
               overrides: Mapping[str, str] | None) -> str:
    if overrides and rel in overrides:
        return overrides[rel]
    path, error = _inside(root, rel)
    if error or path is None or not path.exists():
        raise FileNotFoundError(rel)
    return path.read_text(encoding="utf-8", errors="replace")


def _validate_flow_order(data: Mapping[str, Any], errors: list[str]) -> None:
    flows = data.get("flows")
    if not isinstance(flows, list):
        errors.append("flows must be a list")
        return
    by_id = {row.get("id"): row for row in flows if isinstance(row, Mapping)}
    if tuple(by_id) != FLOW_IDS:
        errors.append("flows must exactly match the ordered architecture flow set")
    for flow_id, pairs in FLOW_ORDER.items():
        row = by_id.get(flow_id)
        if not isinstance(row, Mapping):
            continue
        steps = row.get("steps")
        if not isinstance(steps, list) or not all(
                isinstance(step, str) for step in steps):
            errors.append(f"flow {flow_id} requires string steps")
            continue
        for first, second in pairs:
            if first not in steps or second not in steps:
                errors.append(f"flow {flow_id} missing {first} or {second}")
            elif steps.index(first) >= steps.index(second):
                errors.append(f"flow {flow_id} orders {second} before {first}")
    sim = by_id.get("simulation_decision", {})
    if isinstance(sim, Mapping):
        steps = sim.get("steps", [])
        if "external_execution" in steps:
            errors.append("simulation flow must not execute externally")
        if not any("simulated" in step for step in steps):
            errors.append("simulation flow must label simulated basis")


def _validate_repository(data: Mapping[str, Any], root: Path,
                         errors: list[str],
                         overrides: Mapping[str, str] | None) -> None:
    docs = data.get("documentation_invariants")
    if not isinstance(docs, Mapping):
        errors.append("documentation invariants are missing")
        return

    for rel in docs.get("retired_qwen_paths", []):
        path, error = _inside(root, rel)
        if error:
            errors.append(f"retired path invalid: {error}")
        elif path.exists():
            errors.append(f"retired Qwen path still exists: {rel}")
    scripts_dir = root / "scripts"
    if scripts_dir.is_dir():
        leftovers = sorted(p.name for p in scripts_dir.glob("qwen*.py"))
        if leftovers:
            errors.append("retired Qwen scripts remain: " + ", ".join(leftovers))

    try:
        hf = _read_text(root, "aean/hf_route.py", overrides)
    except FileNotFoundError:
        errors.append("aean/hf_route.py missing")
    else:
        if "qwen" in hf.lower():
            errors.append("aean/hf_route.py still registers or names Qwen")

    try:
        readme = _read_text(root, "README.md", overrides)
    except FileNotFoundError:
        errors.append("README.md missing")
    else:
        for needle in docs.get("readme_forbidden_strings", []):
            if needle in readme:
                errors.append(f"README still contains retired reference: {needle}")
        for needle in docs.get("readme_required_strings", []):
            if needle not in readme:
                errors.append(f"README missing current architecture note: {needle}")

    if docs.get("qwen_retirement_date") != RETIREMENT_DATE:
        errors.append("Qwen retirement date in contract is not 2026-11-26")
    for rel in docs.get("retirement_docs", []):
        try:
            text = _read_text(root, rel, overrides)
        except FileNotFoundError:
            errors.append(f"retirement documentation missing: {rel}")
            continue
        if RETIREMENT_DATE not in text:
            errors.append(f"{rel} does not record the 2026-11-26 retirement")
        # The original error was a retirement row misdated 2026-11-27.
        # 2026-11-27 is also a legitimate calendar date in session
        # logs, so the check is context-aware: a line only fails when
        # the bad date appears together with retirement context —
        # the exact shape of the original error. A bare date ban
        # would make the verifier permanently red on that calendar
        # day and train agents to ignore red.
        for line in text.splitlines():
            if RETIREMENT_BAD_DATE in line and re.search(
                    r"retir|qwen", line, re.IGNORECASE):
                errors.append(
                    f"{rel} still uses the incorrect 2026-11-27 date "
                    f"in retirement context: {line.strip()[:120]}")
                break

    try:
        megaplan = _read_text(root, "docs/MEGAPLAN_V2.md", overrides)
    except FileNotFoundError:
        errors.append("docs/MEGAPLAN_V2.md missing")
    else:
        if "Amendment 2026-11-26: the Qwen-specific portions" not in megaplan:
            errors.append("Megaplan T-M model track lacks the Qwen retirement amendment")

    try:
        index = _read_text(root, "docs/24_CONTRACT_INDEX.md", overrides)
    except FileNotFoundError:
        errors.append("docs/24_CONTRACT_INDEX.md missing")
    else:
        for contract in docs.get("required_index_contracts", []):
            if contract not in index:
                errors.append(f"contract index missing architecture contract: {contract}")
        invariants = index.split("## Invariants held everywhere", 1)
        if len(invariants) == 2 and "| `" in invariants[1]:
            errors.append("contract rows appear after the invariant epilogue")


def validate_architecture(
        data: Mapping[str, Any], *, root: Path = ROOT,
        text_overrides: Mapping[str, str] | None = None) -> dict:
    """Validate the canonical architecture contract and live repo references.

    ``text_overrides`` exists only for tests; keys are repository-relative
    paths and values replace file contents without touching disk.
    """
    errors: list[str] = []
    if not isinstance(data, Mapping):
        return {"protocol_id": PROTOCOL, "valid": False,
                "errors": ["architecture contract must be an object"],
                "mutates": False, "authorizes": False}
    if data.get("protocol_id") != PROTOCOL:
        errors.append("unsupported full-system architecture protocol")

    invariants = data.get("authority_invariants")
    if not isinstance(invariants, Mapping):
        errors.append("authority invariants are missing")
    else:
        for key in TRUE_INVARIANTS:
            if invariants.get(key) is not True:
                errors.append(f"required architecture invariant is not true: {key}")
        for key in FALSE_INVARIANTS:
            if invariants.get(key) is not False:
                errors.append(f"prohibited architecture capability is not false: {key}")
        if str(invariants.get("new_spending_cap")) != "0":
            errors.append("architecture must preserve zero new spending")

    planes = data.get("architecture_planes")
    if not isinstance(planes, list):
        errors.append("architecture planes must be a list")
        planes = []
    plane_ids = tuple(row.get("id") for row in planes if isinstance(row, Mapping))
    if plane_ids != PLANE_IDS:
        errors.append("architecture planes do not match the ordered canonical set")
    for row in planes:
        if not isinstance(row, Mapping):
            errors.append("architecture plane must be an object")
            continue
        missing = PLANE_FIELDS - set(row)
        if missing:
            errors.append(f"plane {row.get('id')} missing fields: {sorted(missing)}")
            continue
        if row["id"] in ADVISORY_PLANES and row["execution_authority"] != "none":
            errors.append(f"advisory plane {row['id']} claims execution authority")
        if not isinstance(row["status"], str) or not row["status"]:
            errors.append(f"plane {row['id']} requires a status")
        if not isinstance(row["authority_effect"], str) or not row["authority_effect"]:
            errors.append(f"plane {row['id']} requires an authority effect")
        if not isinstance(row["known_limits"], list) or not row["known_limits"]:
            errors.append(f"plane {row['id']} requires known limits")
        _check_paths(row["implementation_paths"],
                     f"plane {row['id']}", root, errors)

    _validate_flow_order(data, errors)

    layers = data.get("target_layer_overlay")
    if not isinstance(layers, list):
        errors.append("target layer overlay must be a list")
        layers = []
    layer_ids = tuple(row.get("id") for row in layers if isinstance(row, Mapping))
    if layer_ids != LAYER_IDS:
        errors.append("target layer overlay must be exactly L0 through L5 in order")
    for row in layers:
        if not isinstance(row, Mapping):
            continue
        expected = EXPECTED_LAYER_STATUS.get(row.get("id"))
        if expected and row.get("status") != expected:
            errors.append(f"layer {row['id']} status overstates or misstates reality")
        if row.get("id") in {"L1", "L2", "L3", "L4", "L5"}:
            if not isinstance(row.get("target_limits"), list) or not row["target_limits"]:
                errors.append(f"layer {row['id']} requires explicit target limits")
        _check_paths(row.get("implementation_paths", []),
                     f"layer {row.get('id')}", root, errors,
                     allow_empty=row.get("id") == "L5")

    routes = data.get("model_routes")
    if not isinstance(routes, list):
        errors.append("model routes must be a list")
        routes = []
    route_ids = tuple(row.get("id") for row in routes if isinstance(row, Mapping))
    if route_ids != ROUTE_IDS:
        errors.append("model routes do not match the canonical route register")
    for row in routes:
        if not isinstance(row, Mapping):
            continue
        expected = EXPECTED_ROUTE_STATUS.get(row.get("id"))
        if expected and row.get("status") != expected:
            errors.append(f"model route {row['id']} has incorrect status")
        if row.get("id") == "qwen3_5_2b":
            if row.get("retired_at") != RETIREMENT_DATE:
                errors.append("qwen route retirement date must be 2026-11-26")
            if row.get("implementation_paths"):
                errors.append("retired qwen route must not list active implementation paths")
        else:
            _check_paths(row.get("implementation_paths", []),
                         f"model route {row.get('id')}", root, errors)
        if row.get("auto_download") is not False:
            errors.append(f"model route {row.get('id')} does not forbid auto-download")

    gaps = data.get("integration_gap_register")
    if not isinstance(gaps, list):
        errors.append("integration gap register must be a list")
        gaps = []
    gap_ids = tuple(row.get("id") for row in gaps if isinstance(row, Mapping))
    if gap_ids != GAP_IDS:
        errors.append("integration gap register does not exactly cover CG/EOS/MKT gaps")
    for row in gaps:
        if not isinstance(row, Mapping):
            continue
        gid = row.get("id")
        if row.get("status") not in GAP_STATUSES:
            errors.append(f"gap {gid} has unknown status")
        elif row.get("status") != EXPECTED_GAP_STATUS.get(gid):
            errors.append(f"gap {gid} status misstates current evidence")
        for field in ("source_contract", "severity", "remaining_gap", "next_change"):
            if not isinstance(row.get(field), str) or not row[field]:
                errors.append(f"gap {gid} requires {field}")
        _check_paths(row.get("mitigation_paths", []),
                     f"gap {gid}", root, errors,
                     allow_empty=row.get("status") in {"open", "operator_blocked"})
        if row.get("status") in {"operator_blocked", "external_review_required"}:
            if row.get("operator_or_external_input_required") is not True:
                errors.append(f"gap {gid} must require operator/external input")

    controls = data.get("cross_cutting_controls")
    if not isinstance(controls, list):
        errors.append("cross-cutting controls must be a list")
        controls = []
    control_ids = tuple(row.get("id") for row in controls if isinstance(row, Mapping))
    if control_ids != CONTROL_IDS:
        errors.append("cross-cutting controls do not match the canonical set")
    for row in controls:
        if not isinstance(row, Mapping):
            continue
        cid = row.get("id")
        if row.get("status") not in CONTROL_STATUSES:
            errors.append(f"control {cid} has unknown status")
        elif row.get("status") != EXPECTED_CONTROL_STATUS.get(cid):
            errors.append(f"control {cid} status misstates current implementation")
        if not isinstance(row.get("current_limit"), str) or not row["current_limit"]:
            errors.append(f"control {cid} requires a current limit")
        _check_paths(row.get("implementation_paths", []),
                     f"control {cid}", root, errors)

    docs = data.get("documentation_invariants")
    if not isinstance(docs, Mapping):
        errors.append("documentation invariants are missing")
    else:
        for field in ("retired_qwen_paths", "readme_forbidden_strings",
                      "readme_required_strings", "retirement_docs",
                      "required_index_contracts"):
            if not isinstance(docs.get(field), list) or not docs[field]:
                errors.append(f"documentation invariant {field} must be a non-empty list")
        if PROTOCOL not in docs.get("required_index_contracts", []):
            errors.append("full-system-architecture-v1 must itself be indexed")

    if not errors:
        _validate_repository(data, root, errors, text_overrides)

    counts: dict[str, int] = {}
    for row in gaps:
        if isinstance(row, Mapping) and isinstance(row.get("status"), str):
            counts[row["status"]] = counts.get(row["status"], 0) + 1
    flow_count = len(data.get("flows", [])) if isinstance(data.get("flows"), list) else 0
    return {
        "protocol_id": PROTOCOL,
        "valid": not errors,
        "errors": errors,
        "plane_count": len(planes),
        "flow_count": flow_count,
        "integration_gap_count": len(gaps),
        "gap_status_counts": counts,
        "cross_cutting_control_count": len(controls),
        "target_layers_not_shipped": [
            row.get("id") for row in layers
            if isinstance(row, Mapping) and row.get("status") != "as_built_with_known_gaps"
        ],
        "external_actions_authorized": False,
        "production_qualified": False,
        "real_world_competence_demonstrated": False,
        "mutates": False,
        "authorizes": False,
    }
