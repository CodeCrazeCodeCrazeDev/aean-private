"""ops package — lazy exports.

Historically every name above was imported eagerly, which pulled in
~30 subsystems including the torch chain and cost ~20s on `import
ops` — expensive enough that staged-restart tests bypassed the
package entirely. Module-level names are now resolved on first
access via __getattr__ (PEP 562): `from ops import Controls` still
works identically, `import ops` is nearly free.
"""
import importlib
import os.path

_EXPORTS = {
    "kernel": ("Operator", "Report", "BudgetExceeded",
               "PermissionDenied", "VerificationError", "PROVENANCE",
               "NEEDS_VERIFIER", "VERIFICATION_OUTCOMES"),
    "agents": ("RetrieverAgent", "VerifierAgent", "AnalystAgent"),
    "local_verifier": ("make_check_fn",),
    "venture": ("Venture",),
    "adapters": ("make_file_read", "make_draft_write", "safe_calc"),
    "founder": ("FounderLoop",),
    "research": ("ResearchEngine",),
    "sensing": ("Sensor",),
    "agent_loop": ("AgentLoop",),
    "long_horizon": ("HorizonConfig", "HashChainJournal",
                     "LongHorizonAgentRunner", "verify_journal"),
    "self_improve": ("SelfImproveLoop",),
    "hypotheses": ("HypothesisEngine",),
    "executive": ("ExecutiveCore",),
    "hive": ("Hive",),
    "discovery": ("DiscoveryEngine",),
    "memory": ("MemorySystem",),
    "invariants": ("InvariantAuditor",),
    "selfmodel": ("SelfModel",),
    "goals": ("GoalEngine",),
    "perception": ("PerceptionFabric",),
    "simulate": ("SimulationEngine",),
    "adversary": ("AdversarialFabric",),
    "entrepreneur": ("EntrepreneurEngine",),
    "controls": ("Controls",),
    "revenue": ("RevenueGraph",),
    "identity": ("IdentityResolver",),
    "platform": ("PlatformRisk",),
    "eos": ("EOSSubstrate",),
    "orchestrate": ("Orchestrator",),
    "selftrain": ("SelfTrain",),
    "verifier": ("Verifier",),
}

_NAME_TO_MOD = {n: m for m, names in _EXPORTS.items() for n in names}

__all__ = sorted(_NAME_TO_MOD)


def __getattr__(name):
    mod = _NAME_TO_MOD.get(name)
    if mod is not None:
        v = getattr(importlib.import_module(f".{mod}", __name__), name)
        globals()[name] = v            # cache: import once per name
        return v
    # submodule attribute access (ops.contacts etc.) still resolves
    if os.path.exists(os.path.join(os.path.dirname(__file__),
                                   name + ".py")):
        return importlib.import_module(f".{name}", __name__)
    raise AttributeError(f"module {__name__!r} has no attribute "
                         f"{name!r}")


def __dir__():
    return sorted(__all__)
