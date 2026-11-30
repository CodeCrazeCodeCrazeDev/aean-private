"""AEAN simulation environments.

Exports are resolved lazily (PEP 562) so stdlib-only modules such as
`env.supply_network` can be imported without requiring PyTorch.
"""

from importlib import import_module

_EXPORTS = {
    "EconomyEnv": ".economy",
    "EconomyConfig": ".economy",
    "CompanyState": ".economy",
    "CompetitorFirm": ".economy",
    "DEATH_MODES": ".economy",
    "REGIME_NAMES": ".economy",
    "SectorAxes": ".generation",
    "EconomySpec": ".generation",
    "sample_axes": ".generation",
    "spec_from_axes": ".generation",
    "AdversarialSampler": ".generation",
    "HeuristicCompetitor": ".agents",
    "CheckpointAgent": ".agents",
    "InvestorAgent": ".agents",
    "CustomerSegment": ".agents",
    "TraceLogger": ".trace",
    "counterfactual_replay": ".trace",
    "action_grid": ".trace",
    "BranchResult": ".trace",
    "load_trajectories": ".trajectories",
    "generate_history": ".trajectories",
    "consistency_pairs": ".trajectories",
    "scripted_founder": ".trajectories",
}

__all__ = list(_EXPORTS)


def __getattr__(name: str):
    mod_name = _EXPORTS.get(name)
    if mod_name is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    mod = import_module(mod_name, __name__)
    val = getattr(mod, name)
    globals()[name] = val
    return val
