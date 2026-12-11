"""The world-model system loop -- the architecture as one executable cycle.

Idea 21 / the full diagram:

    OBSERVE -> GROUND -> ESTIMATE STATE -> UPDATE BELIEFS
      -> PREDICT FUTURES -> COUNTERFACTUALS -> ENSEMBLE DISAGREEMENT
      -> SANDBOX DECIDE -> (optional) ACT IN REALITY
      -> COMPARE PREDICTION WITH REALITY -> ATTRIBUTE ERROR
      -> UPDATE WORLD STATE

One step() call runs the whole loop and returns the auditable record.
Every artifact carries basis tags: realized env output is synthetic
environment data, everything the model generates is simulated, and neither
is silently promoted to real-world commercial evidence.
"""

import torch

from .worldstate import WorldState
from .ensemble import wm_predict_ensemble
from .sandbox import sandbox_decide
from .error_engine import ErrorEngine
from .memory import BeliefHistory
from .causal import counterfactual, compare_interventions


class WorldSystem:
    """The persistent world-model loop. State that survives across steps:
    the belief history, the prediction-error engine, agent models."""

    def __init__(self, model, n_competitors: int = 0,
                 temporal_predictor=None):
        self.model = model
        self.errors = ErrorEngine()
        self.beliefs = BeliefHistory()
        # optional JEPA temporal predictor: when set, each executed step
        # scores whether the realized obs is plausible under the
        # (prev_obs, action) view pair -- the corruption check the
        # channel gate cannot give, since the temporal views are
        # independent observations
        self.temporal_predictor = temporal_predictor
        from env.agent_model import AgentModels
        self.agents = AgentModels(n_competitors) if n_competitors else None
        self.history = []

    def step(self, env, candidates, commit_execute: bool = False,
             sandbox_kw: dict | None = None) -> dict:
        """One full cycle through the loop. commit_execute=False is the
        safe default: the sandbox decides, the cycle LOGS, and nothing
        touches the real env unless explicitly permitted. This method
        updates prediction-error and belief ledgers only; it does not call
        an optimizer or update neural weights."""
        obs = env.obs_tokens()
        month = env.state.month

        # -- GROUND: hierarchical state with per-field provenance --
        ws = WorldState.from_env(env, basis="environment_realized")

        # -- COUNTERFACTUALS + SANDBOX: simulate before committing --
        # the previous executed step's temporal consistency feeds the
        # sandbox as a soft OOD feature: an implausible last transition
        # raises this decision's uncertainty rather than hard-gating it
        skw = dict(sandbox_kw or {})
        if (self.temporal_predictor is not None
                and getattr(self, "_last_temporal", None) is not None
                and "ood_score" not in skw):
            skw["ood_score"] = self._last_temporal
        cert = sandbox_decide(self.model, obs, candidates, **skw)

        # -- AGENT MODELS: who else is in this world? --
        rival_forecast = None
        if self.agents is not None:
            obs_list = [{"price": c["firm"].price, "quality": c["firm"].quality,
                         "share": c["firm"].share, "leader_price": env.state.price,
                         "cash": c["firm"].cash, "regime": env.regime}
                        for c in env.competitors]
            rival_forecast = self.agents.forecast(obs_list)

        # -- ACT (only if the certificate cleared every gate) --
        realized_report = None
        if commit_execute and cert.commit:
            action, params = cert.action_idx, list(cert.params)
            if env._gated(action, params):
                action, params = 10, [0.0] * 4
            probe = wm_predict_ensemble(self.model, obs, action, params,
                                        device=obs.device)
            pred_rec = self.errors.register_prediction(month, action,
                                                       probe["probs"])
            # execute the GATED action, not the raw certificate — if the
            # survival gate fired we must not bypass it through the cert
            env.step(action, params)
            new_obs = env.obs_tokens()
            if env.trace[-1]["action"] != action:
                raise RuntimeError("executed action differed from predicted action")
            # feed the rivals' REALIZED actions back into the bounded
            # ToM models -- without this the posteriors never update
            # and rival_forecast stays at the uniform prior forever
            if self.agents is not None:
                pairs = [(c.get("last_obs"), c.get("last_action"))
                         for c in env.competitors]
                if all(o is not None and a is not None
                       for o, a in pairs):
                    self.agents.observe_all([o for o, _ in pairs],
                                            [a for _, a in pairs])
            # -- COMPARE: prediction vs reality, typed errors --
            realized_report = self.errors.observe_realized(pred_rec, new_obs)
            realized_report.update(basis="environment_realized",
                                   ground_truth=False,
                                   substrate="synthetic_economy")
            if self.temporal_predictor is not None:
                from .jepa import temporal_consistency
                self._last_temporal = temporal_consistency(
                    self.model, self.temporal_predictor, obs,
                    action, params, new_obs, device=obs.device)
                realized_report["temporal_consistency"] = \
                    self._last_temporal
            if not realized_report.get("unmeasurable_prediction"):
                self.beliefs.update(
                    "world_model_cash_accuracy",
                    1.0 - min(
                        1.0, realized_report["field_errors"]["cash"] / 8),
                    confidence=0.5, month=month,
                    basis="environment_realized",
                    evidence=f"observed {realized_report['worst_field']} err")

        report = {
            "month": month, "basis": "mixed",
            "substrate": "synthetic_economy", "ground_truth": False,
            "world_state": ws, "certificate": cert,
            "epistemic": cert.epistemic, "aleatoric": cert.aleatoric,
            "channel_consistency": cert.channel_consistency,
            "rival_forecast": rival_forecast,
            "realized_error_report": realized_report,
            "unstable_beliefs": self.beliefs.unstable(),
            "unknown_unknowns": self.errors.unknown_unknowns(),
        }
        self.history.append(report)
        return report
