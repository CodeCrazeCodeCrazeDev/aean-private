"""Hypothesis-generation eval: the generator's candidate space must
contain the confounding mechanism, carry falsifiers, and produce
discriminating predictions."""
import json
import os

import pytest

from scripts.hypothesis_generation_eval import generate_hypotheses


def test_generator_emits_confounded_mechanism():
    hyps = generate_hypotheses(0.047)
    mechs = {h["mechanism"] for h in hyps}
    assert "confounded_assignment" in mechs
    assert "direct_causal_effect" in mechs


def test_every_hypothesis_carries_falsifier_and_prediction():
    for h in generate_hypotheses(0.05):
        assert h["falsifier"].strip()
        assert isinstance(h["predict_randomized"], (int, float))


def test_predictions_discriminate():
    hyps = generate_hypotheses(0.05)
    assert len({h["predict_randomized"] for h in hyps}) > 1


@pytest.mark.skipif(
    not os.path.exists("data/hypothesis_generation_eval_v1.json"),
    reason="eval artifact not generated")
def test_artifact_resolves_confounded():
    d = json.load(open("data/hypothesis_generation_eval_v1.json"))
    assert d["all_passed"]
    assert d["resolved_mechanism"] == "confounded_assignment"
    assert d["observational_effect"] > d["randomized_effect"]
