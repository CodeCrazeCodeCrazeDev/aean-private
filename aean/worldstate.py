"""Hierarchical world state -- the world is not one latent vector.

One of the design's non-negotiables: a single z = encoder(obs) is
insufficient. The world is heterogeneous -- entities, relations between
them, events, temporal context, causal state, and *per-field uncertainty
and provenance*. Learned latents live INSIDE this structure, not instead
of it.

This is the structured container the neural model reads/writes: it
encodes to the same token layout the backbone consumes, but keeps the
typing, uncertainty, and provenance the token stream loses.

Multi-timescale: every field carries a timescale tag -- cash moves
monthly, reputation quarterly-ish, regime slower. The world simulator
predicts fast fields every step and lets slow fields persist, which is
both cheaper and less error-compounding than re-predicting everything.
"""

import torch
from dataclasses import dataclass, field

from env.economy import N_STATE_FIELDS, BINS_PER_FIELD

# field index -> (group, name, timescale, scale)
#   timescale: "fast"=monthly, "meso"=few-month, "slow"=structural
FIELD_SCHEMA = [
    ("firm",    "cash",            "fast", 5.0),
    ("firm",    "product_quality", "meso", 1.0),
    ("firm",    "team",            "meso", 20.0),
    ("firm",    "team_quality",    "slow", 1.0),
    ("firm",    "reputation",      "slow", 1.0),
    ("firm",    "tech_debt",       "slow", 1.0),
    ("firm",    "revenue",         "fast", 5.0),
    ("firm",    "burn",            "fast", 2.0),
    ("market",  "churn",           "fast", 1.0),
    ("global",  "month",           "fast", 60.0),
    ("firm",    "price",           "fast", 3.0),
    ("firm",    "equity",          "slow", 1.0),
    ("market",  "customers",       "fast", 5.0),
    ("global",  "regime",          "slow", 2.0),
    ("market",  "competitor_price","meso", 3.0),
    ("market",  "share",           "meso", 1.0),
    # citizen-mode observables (zero under the aggregate market path)
    ("market",  "subscribed_frac", "fast", 1.0),
    ("market",  "subscriber_sat",  "meso", 1.0),
    ("market",  "at_risk_frac",    "fast", 1.0),
]

# hand-specified causal skeleton over fields (child <- parents).
# Toy-scale: this graph is DECLARED, not discovered. Causal discovery on
# real data is the research version; see error_engine for the detector
# that flags when predictions violate this structure.
CAUSAL_EDGES = [
    ("price",      "customers"),   # pricing drives acquisition
    ("price",      "revenue"),
    ("product_quality", "customers"),
    ("product_quality", "revenue"),
    ("reputation", "customers"),
    ("customers",  "revenue"),
    ("customers",  "share"),
    ("team",       "burn"),
    ("burn",       "cash"),
    ("revenue",    "cash"),
    ("cash",       "team"),        # runway constrains hiring
    ("tech_debt",  "product_quality"),
    ("regime",     "revenue"),     # macro -> demand
    ("regime",     "cash"),        # macro -> fundraising
    ("competitor_price", "share"),
    ("month",      "team"),        # tenure effects
    # citizen-mode chains (inert under the aggregate market path)
    ("product_quality", "subscriber_sat"),
    ("price",           "at_risk_frac"),
    ("subscriber_sat",  "at_risk_frac"),
    ("at_risk_frac",    "churn"),
    ("subscribed_frac", "customers"),
]

FIELD_BY_NAME = {name: i for i, (_, name, _, _) in enumerate(FIELD_SCHEMA)}


@dataclass
class EntityState:
    """One entity's belief: value + per-field uncertainty + provenance."""
    name: str
    fields: dict                    # field_name -> float value
    sigma: dict                     # field_name -> uncertainty (std)
    provenance: dict                # field_name -> "realized"|"believed"|"simulated"


@dataclass
class WorldState:
    """The hierarchical world representation.

    global_state  -- regime, month
    entities      -- firm, competitors[], market segments
    relations     -- (a, rel, b) tuples, e.g. firm -competes_with- comp0
    events        -- recent trace events
    timescale     -- per-field tag from FIELD_SCHEMA
    """
    global_state: dict
    entities: dict                  # name -> EntityState
    relations: list                 # (src, rel, dst)
    events: list
    timescale: dict                 # field_name -> "fast"|"meso"|"slow"
    basis: str = "realized"         # whole-state provenance

    @classmethod
    def from_env(cls, env, basis: str = "realized") -> "WorldState":
        """Ground the structured state from the realized environment.
        Uncertainty is zero on observed fields and HIGH on hidden ones --
        hidden truths are marked 'believed', not 'realized'."""
        s = env.state
        comp_price = (sum(c["firm"].price for c in env.competitors)
                      / max(1, len(env.competitors)))
        firm = EntityState(
            "firm",
            fields={"cash": s.cash, "product_quality": s.product_quality,
                    "team": s.team, "team_quality": s.team_quality,
                    "reputation": s.reputation, "tech_debt": s.tech_debt,
                    "revenue": s.revenue, "burn": s.burn,
                    "price": s.price, "equity": s.equity},
            sigma={k: 0.0 for k in
                   ["cash", "product_quality", "team", "team_quality",
                    "reputation", "tech_debt", "revenue", "burn",
                    "price", "equity"]},
            provenance={k: basis for k in
                        ["cash", "product_quality", "team", "team_quality",
                         "reputation", "tech_debt", "revenue", "burn",
                         "price", "equity"]})
        sub_rate, sat, at_risk = env._citizen_summary()
        market = EntityState(
            "market",
            fields={"customers": sum(env.customers),
                    "share": env._share(), "competitor_price": comp_price,
                    "churn": s.churn,
                    "subscribed_frac": sub_rate,
                    "subscriber_sat": sat,
                    "at_risk_frac": at_risk},
            sigma={"customers": 0.0, "share": 0.0, "competitor_price": 0.0,
                   "churn": 0.0, "subscribed_frac": 0.0,
                   "subscriber_sat": 0.0, "at_risk_frac": 0.0},
            provenance={k: basis for k in
                        ["customers", "share", "competitor_price", "churn",
                         "subscribed_frac", "subscriber_sat",
                         "at_risk_frac"]})
        competitors = {}
        for i, c in enumerate(env.competitors):
            f = c["firm"]
            competitors[f"comp{i}"] = EntityState(
                f"comp{i}",
                fields={"price": f.price, "quality": f.quality,
                        "share": f.share, "cash": f.cash},
                sigma={"price": 0.0, "quality": 0.3, "share": 0.0,
                       "cash": 0.5},      # comp internals partially hidden
                provenance={"price": basis, "quality": "believed",
                            "share": basis, "cash": "believed"})
        relations = [("firm", "competes_with", n) for n in competitors] + \
                    [("firm", "serves", "market"),
                     ("market", "segment_of", "global")]
        return cls(
            global_state={"month": s.month, "regime": env.regime},
            entities={"firm": firm, "market": market, **competitors},
            relations=relations,
            events=list(getattr(env, "_citizen_events", [])),
            timescale={n: ts for _, n, ts, _ in FIELD_SCHEMA},
            basis=basis)

    def to_tokens(self) -> torch.Tensor:
        """Project back to the field-quantized token layout the backbone
        consumes. Same encoding as EconomyEnv.obs_tokens."""
        firm, market = self.entities["firm"], self.entities["market"]
        g = self.global_state
        feats = [
            firm.fields["cash"] / 5, firm.fields["product_quality"],
            firm.fields["team"] / 20, firm.fields["team_quality"],
            firm.fields["reputation"], firm.fields["tech_debt"],
            firm.fields["revenue"] / 5, firm.fields["burn"] / 2,
            market.fields["churn"], g["month"] / 60.0,
            firm.fields["price"] / 3, firm.fields["equity"],
            market.fields["customers"] / 5, g["regime"] / 2,
            market.fields["competitor_price"] / 3, market.fields["share"],
            market.fields["subscribed_frac"], market.fields["subscriber_sat"],
            market.fields["at_risk_frac"],
        ]
        ids = [f * BINS_PER_FIELD +
               min(BINS_PER_FIELD - 1, max(0, int(v * BINS_PER_FIELD)))
               for f, v in enumerate(feats)]
        return torch.tensor([ids], dtype=torch.long)

    def intervene(self, field_name: str, value: float) -> "WorldState":
        """do(field_name = value): Pearl-style intervention -- set the
        field, break its incoming causal edges by overwriting provenance
        to 'intervened'. Returns a NEW state; the original is untouched.
        This is what distinguishes 'what if X were forced' from 'what
        usually happens when X is observed'."""
        import copy
        ws = copy.deepcopy(self)
        for ent in ws.entities.values():
            if field_name in ent.fields:
                ent.fields[field_name] = value
                ent.provenance[field_name] = "intervened"
                ent.sigma[field_name] = 0.0     # set facts are certain
        if field_name in ws.global_state:
            ws.global_state[field_name] = value
        ws.basis = "counterfactual"
        return ws


class UnmeasurableFutures(RuntimeError):
    """The world model emitted non-finite logits — no plausible next
    state exists to imagine. The honest result is "futures
    unmeasurable" (upstream gates refuse/escalate), never a fabricated
    state from argmax-over-NaN or a bare multinomial crash."""
