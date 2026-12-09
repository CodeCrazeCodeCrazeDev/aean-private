"""AEAN public API with fault-isolated, lazy component loading.

Importing a deterministic submodule such as ``aean.local_model_v2`` must not
initialize Torch or the neural backbone. Marketplace and Kernel code remain
available when experimental model dependencies are absent or unhealthy. A
public symbol loads its owning module only when that symbol is requested.
"""
from __future__ import annotations

from importlib import import_module


_EXPORTS = {
    "AEANConfig": (".config", "AEANConfig"),
    "aean_3b": (".config", "aean_3b"),
    "aean_seed": (".config", "aean_seed"),
    "aean_scale": (".config", "aean_scale"),
    "aean_tiny": (".config", "aean_tiny"),
    "aean_mid": (".config", "aean_mid"),
    "kimi_k3_compact": (".config", "kimi_k3_compact"),
    "quarantined_preset": (".config", "quarantined_preset"),
    "assert_instantiable": (".config", "assert_instantiable"),
    "KimiK3Backbone": (".backbone", "KimiK3Backbone"),
    "backbone_spec": (".backbone", "backbone_spec"),
    "AEANModel": (".model", "AEANModel"),
    "param_count": (".model", "param_count"),
    "ActionType": (".actions", "ActionType"),
    "ACTION_NAMES": (".actions", "ACTION_NAMES"),
    "MuonClip": (".optim", "MuonClip"),
    "qk_clip": (".optim", "qk_clip"),
    "plan": (".planner", "plan"),
    "act_planned": (".planner", "act_planned"),
    "advisor_report": (".planner", "advisor_report"),
    "PlanResult": (".planner", "PlanResult"),
    "mcts_plan": (".planner", "mcts_plan"),
    "puct_plan": (".planner", "puct_plan"),
    "wm_rollout": (".planner", "wm_rollout"),
    "imagine_future": (".worldsim", "imagine_future"),
    "simulate_futures": (".worldsim", "simulate_futures"),
    "sandbox_decide": (".sandbox", "sandbox_decide"),
    "render_certificate": (".sandbox", "render_certificate"),
    "DecisionCertificate": (".sandbox", "DecisionCertificate"),
    "stakes_estimate": (".sandbox", "stakes_estimate"),
    "adaptive_budget": (".sandbox", "adaptive_budget"),
    "escalate": (".escalation", "escalate"),
    "MockAdapter": (".escalation", "MockAdapter"),
    "SiblingAdapter": (".escalation", "SiblingAdapter"),
    "HTTPEndpointAdapter": (".escalation", "HTTPEndpointAdapter"),
    "OptionalStrongAIAdapter": (".escalation", "OptionalStrongAIAdapter"),
    "WorldState": (".worldstate", "WorldState"),
    "FIELD_SCHEMA": (".worldstate", "FIELD_SCHEMA"),
    "counterfactual": (".causal", "counterfactual"),
    "compare_interventions": (".causal", "compare_interventions"),
    "affected_by": (".causal", "affected_by"),
    "wm_predict_ensemble": (".ensemble", "wm_predict_ensemble"),
    "disagreement_map": (".ensemble", "disagreement_map"),
    "ErrorEngine": (".error_engine", "ErrorEngine"),
    "observation_candidates": (".active", "observation_candidates"),
    "BeliefHistory": (".memory", "BeliefHistory"),
    "VentureWorkspace": (".memory", "VentureWorkspace"),
    "WorldSystem": (".worldsystem", "WorldSystem"),
    "propose_edges": (".causal_discover", "propose_edges"),
    "BackboneCache": (".cache", "BackboneCache"),
    "generate": (".generate", "generate"),
    "encode_windows": (".longctx", "encode_windows"),
    "chunk_ids": (".longctx", "chunk_ids"),
    "ToolRegistry": (".toolcall", "ToolRegistry"),
    "parse_tool_calls": (".toolcall", "parse_tool_calls"),
    "run_calls": (".toolcall", "run_calls"),
    "default_registry": (".toolcall", "default_registry"),
    "agent_step": (".toolcall", "agent_step"),
    "run_workflow": (".toolcall", "run_workflow"),
    "save_checkpoint": (".weights", "save_checkpoint"),
    "load_checkpoint": (".weights", "load_checkpoint"),
    "trusted_torch_load": (".weights", "trusted_torch_load"),
    "ExternalK3Provider": (".weights", "ExternalK3Provider"),
    "MoonViTV2": (".moonvit", "MoonViTV2"),
    "load_moonvit": (".moonvit", "load_moonvit"),
    "LoopTransformer": (".loop_transformer", "LoopTransformer"),
    "LoopTFConfig": (".loop_transformer", "LoopTFConfig"),
    "loop_tf_spec": (".loop_transformer", "loop_tf_spec"),
    "loop_tf_tiny": (".loop_transformer", "loop_tf_tiny"),
    "loop_tf_10b": (".loop_transformer", "loop_tf_10b"),
    "quarantined_looptf_preset": (".loop_transformer",
                                  "quarantined_looptf_preset"),
    "assert_looptf_instantiable": (".loop_transformer",
                                   "assert_looptf_instantiable"),
}

__all__ = sorted(_EXPORTS)


def __getattr__(name: str):
    target = _EXPORTS.get(name)
    if target is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    module_name, attribute = target
    value = getattr(import_module(module_name, __name__), attribute)
    globals()[name] = value
    return value


def __dir__():
    return sorted(set(globals()) | set(__all__))
