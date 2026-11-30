"""Evidence-gated causal claims — separates observational association from
identified intervention effects (IBR document §9).

AEAN may learn that a business intervention was followed by increased
revenue; that does not establish the intervention caused the increase.
The gate exists so that no code path can promote a correlation into a
causal claim silently: every causal claim carries an explicit level, and
the level is computed from the *kind of evidence*, not the strength of
the correlation.

Levels (most to least supported):

  identified_intervention   -- effect estimated under controlled
                               intervention (randomized assignment or a
                               declared exogenous mechanism), finite
                               estimate and declared uncertainty and
                               confounder review. The only level allowed
                               to carry a numeric effect claim forward.
  mechanistic_hypothesis    -- a falsifiable mechanism is stated and at
                               least associational evidence exists, but
                               identification has not been established.
  observational_association -- temporal or correlational link only.
  unidentified              -- insufficient basis for any causal reading.

Rules are deliberately asymmetric: observational evidence can never
produce `identified_intervention`, no matter how many rows it has or how
clean the correlation is. Identification requires a controlled
assignment mechanism; that is the entire point of the gate.
"""
from __future__ import annotations

import math

LEVELS = ("unidentified", "observational_association",
          "mechanistic_hypothesis", "identified_intervention")

IDENTIFYING_EVIDENCE = frozenset(
    ("controlled_intervention", "preregistered_experiment",
     "exogenous_variation"))
ASSOCIATIONAL_EVIDENCE = frozenset(
    ("observational_stream", "temporal_precedence", "correlational"))


def _finite(v) -> bool:
    return type(v) in (int, float) and not isinstance(v, bool) \
        and math.isfinite(v)


def _text(v) -> bool:
    return isinstance(v, str) and bool(v.strip())


def validate_claim(claim: dict) -> dict:
    """Validate the typed claim boundary. Returns a normalized claim.

    Required structure:
      claim             -- nonempty text naming the asserted effect
      subject           -- nonempty text: what is asserted to act
      outcome           -- nonempty text: what is asserted to respond
      evidence          -- nonempty list of {kind, source_id, basis};
                           kind in IDENTIFYING | ASSOCIATIONAL
      Optional:
      effect_estimate   -- finite number (required for identified)
      uncertainty       -- finite >= 0 (required for identified)
      confounders       -- list of nonempty strings (required for
                           identified — declaring "none known" must be
                           explicit, e.g. ["none identified after review"])
      mechanism         -- nonempty falsifiable mechanism text (required
                           for mechanistic_hypothesis)
    """
    if not isinstance(claim, dict):
        raise ValueError("causal claim must be a dict")
    for key in ("claim", "subject", "outcome"):
        if not _text(claim.get(key)):
            raise ValueError(f"{key} must be nonempty text")
    ev = claim.get("evidence")
    if not isinstance(ev, list) or not ev:
        raise ValueError("evidence must be a nonempty list")
    known = IDENTIFYING_EVIDENCE | ASSOCIATIONAL_EVIDENCE
    for entry in ev:
        if (not isinstance(entry, dict)
                or entry.get("kind") not in known
                or not _text(entry.get("source_id"))
                or not _text(entry.get("basis"))):
            raise ValueError(
                "each evidence entry needs kind in "
                f"{sorted(known)}, source_id and basis")
    if "effect_estimate" in claim and not _finite(claim["effect_estimate"]):
        raise ValueError("effect_estimate must be finite when supplied")
    if "uncertainty" in claim and (
            not _finite(claim["uncertainty"]) or claim["uncertainty"] < 0):
        raise ValueError("uncertainty must be finite and nonnegative")
    if "confounders" in claim and (
            not isinstance(claim["confounders"], list)
            or not all(_text(c) for c in claim["confounders"])):
        raise ValueError("confounders must be nonempty text entries")
    return dict(claim)


def classify(claim: dict) -> str:
    """Return the highest defensible causal level for a validated claim.

    The order of checks is the order of epistemic strength — a claim is
    classified at the strongest level its evidence honestly supports.
    """
    claim = validate_claim(claim)
    kinds = {e["kind"] for e in claim["evidence"]}

    if kinds & IDENTIFYING_EVIDENCE:
        if (_finite(claim.get("effect_estimate"))
                and _finite(claim.get("uncertainty"))
                and isinstance(claim.get("confounders"), list)
                and claim["confounders"]):
            return "identified_intervention"
        # controlled evidence without a complete effect record still
        # supports at most the mechanistic level: the mechanism ran but
        # the estimate was not honestly declared
        if _text(claim.get("mechanism")):
            return "mechanistic_hypothesis"
        return "observational_association"

    if kinds & ASSOCIATIONAL_EVIDENCE:
        if _text(claim.get("mechanism")):
            return "mechanistic_hypothesis"
        return "observational_association"

    return "unidentified"


def permits_effect_claim(claim: dict) -> bool:
    """Only identified claims may carry the numeric effect forward into
    decisions. Everything weaker must travel as an untyped association,
    never as 'the intervention causes X'."""
    return classify(claim) == "identified_intervention"


def gate(claim: dict) -> dict:
    """Full gate record: level, decision permission, missing requirements
    for the next level up. The missing list is actionable — it tells the
    researcher exactly what evidence the claim lacks."""
    claim = validate_claim(claim)
    level = classify(claim)
    missing = []
    kinds = {e["kind"] for e in claim["evidence"]}
    if level != "identified_intervention":
        if not kinds & IDENTIFYING_EVIDENCE:
            missing.append("controlled_assignment_evidence")
        for field, req in (("effect_estimate", "finite effect estimate"),
                           ("uncertainty", "declared uncertainty"),
                           ("confounders", "explicit confounder review")):
            ok = (_finite(claim.get(field)) if field != "confounders"
                  else isinstance(claim.get(field), list)
                  and bool(claim.get(field)))
            if not ok:
                missing.append(req)
    if level == "observational_association" \
            and not _text(claim.get("mechanism")):
        missing.append("falsifiable mechanism statement")
    return {"level": level,
            "permits_effect_claim": level == "identified_intervention",
            "missing_for_identification": missing,
            "evidence_kinds": sorted(kinds),
            "claim": claim["claim"], "subject": claim["subject"],
            "outcome": claim["outcome"]}
