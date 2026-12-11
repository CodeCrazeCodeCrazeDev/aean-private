"""typed-decision-v1 / aean-model-v1-skeleton: malformed output is
unrepresentable by construction, the grammar constraint is structural,
and the epistemic channel is first-class. All machinery untrained."""
import dataclasses

import pytest
import torch

from aean.config import kimi_k3_compact
from aean.model_v1 import (
    AEANModelV1, PARAM_TARGET_MAX, aean_v1_tiny, head_param_count,
    procurement_schema,
)
from aean.typed_decision import (
    VERDICTS, DecisionSchema, ScalarField, TypedDecision, TypedDecisionHead,
)

torch.set_num_threads(1)


@pytest.fixture
def schema():
    return procurement_schema(("prod-a", "prod-b", "prod-c"))


@pytest.fixture
def head(schema):
    torch.manual_seed(0)
    return TypedDecisionHead(64, schema)


def test_schema_rejects_bad_construction():
    with pytest.raises(ValueError):
        DecisionSchema(candidate_ids=())
    with pytest.raises(ValueError):
        DecisionSchema(candidate_ids=("a", "a"))
    with pytest.raises(ValueError):
        ScalarField("x", 1)
    with pytest.raises(ValueError):
        DecisionSchema(candidate_ids=("a",),
                       fields=(ScalarField("f", 2), ScalarField("f", 2)))


def test_decode_is_schema_valid_for_random_hidden_states(head, schema):
    """The core property: fuzz the decision state — malformed output
    never appears because it is unrepresentable."""
    gen = torch.Generator().manual_seed(1234)
    for _ in range(50):
        hidden = torch.randn(8, 64, generator=gen) * 5.0
        for decision in head.decode(hidden):
            assert decision.verdict in VERDICTS
            assert schema.validate(decision) == []


def test_decode_validates_extreme_logits(head, schema):
    gen = torch.Generator().manual_seed(7)
    hidden = torch.randn(4, 64, generator=gen) * 1000.0
    for decision in head.decode(hidden):
        assert schema.validate(decision) == []


def _force_verdict(head, verdict):
    with torch.no_grad():
        head.verdict_head.weight.zero_()
        head.verdict_head.bias.zero_()
        head.verdict_head.bias[VERDICTS.index(verdict)] = 10.0


def test_abstain_and_defer_never_carry_candidates(head, schema):
    gen = torch.Generator().manual_seed(11)
    hidden = torch.randn(4, 64, generator=gen)
    for verdict in ("abstain", "defer"):
        _force_verdict(head, verdict)
        for decision in head.decode(hidden):
            assert decision.verdict == verdict
            assert decision.candidate_id is None
            assert schema.validate(decision) == []


def test_recommend_always_carries_catalog_candidate(head, schema):
    _force_verdict(head, "recommend")
    gen = torch.Generator().manual_seed(13)
    hidden = torch.randn(16, 64, generator=gen)
    candidates = set()
    for decision in head.decode(hidden):
        assert decision.candidate_id in schema.candidate_ids
        candidates.add(decision.candidate_id)
    # null candidate is not representable: the head has no null logit
    assert None not in candidates


def test_scalar_fields_stay_in_schema(head, schema):
    gen = torch.Generator().manual_seed(17)
    hidden = torch.randn(32, 64, generator=gen)
    specs = {f.name: f for f in schema.fields}
    for decision in head.decode(hidden):
        for name, value in decision.fields.items():
            assert 0 <= value < specs[name].n_bins


def test_epistemic_channel_first_class(head):
    hidden = torch.zeros(2, 64)
    for decision in head.decode(hidden):
        assert isinstance(decision.epistemic, float)
        assert decision.epistemic >= 0.0
    floor = 0.5
    floored = head.decode(hidden, epistemic_floor=floor)
    base = head.decode(hidden)
    for a, b in zip(floored, base):
        assert a.epistemic == pytest.approx(b.epistemic + floor)


def test_greedy_decode_deterministic(head):
    gen = torch.Generator().manual_seed(19)
    hidden = torch.randn(4, 64, generator=gen)
    first = head.decode(hidden)
    second = head.decode(hidden)
    assert [(d.verdict, d.candidate_id, sorted(d.fields.items()))
            for d in first] == \
           [(d.verdict, d.candidate_id, sorted(d.fields.items()))
            for d in second]


def test_validation_catches_constructed_malformation(schema):
    bad = TypedDecision(verdict="recommend", candidate_id=None,
                        fields={"evidence_strength": 1, "cost_tier": 1},
                        epistemic=0.1)
    assert schema.validate(bad) != []
    bad2 = TypedDecision(verdict="abstain", candidate_id="prod-a",
                         fields={"evidence_strength": 1, "cost_tier": 1},
                         epistemic=0.1)
    assert schema.validate(bad2) != []
    bad3 = TypedDecision(verdict="recommend", candidate_id="prod-a",
                         fields={"evidence_strength": 99, "cost_tier": 1},
                         epistemic=0.1)
    assert schema.validate(bad3) != []
    bad4 = TypedDecision(verdict="recommend", candidate_id="prod-a",
                         fields={"evidence_strength": 1, "cost_tier": 1},
                         epistemic=float("nan"))
    assert schema.validate(bad4) != []


def test_head_param_count_exact(schema):
    d_model = 64
    head = TypedDecisionHead(d_model, schema)
    exact = sum(p.numel() for p in head.parameters())
    assert exact == head_param_count(schema, d_model)


def test_v1_tiny_skeleton_forward_and_decode():
    torch.manual_seed(0)
    model = aean_v1_tiny()
    ids = torch.randint(0, model.cfg.vocab_size, (1, 8))
    out = model(ids)
    assert "typed_decision" in out
    assert out["typed_decision"]["verdict_logits"].shape == (1, 3)
    decisions = model.decode_decision(ids)
    assert len(decisions) == 1
    assert model.decision_schema.validate(decisions[0]) == []
    assert decisions[0].basis == "model_output_untrained"


def test_v1_tiny_shares_substrate_with_efm_heads():
    torch.manual_seed(0)
    model = aean_v1_tiny()
    ids = torch.randint(0, model.cfg.vocab_size, (1, 8))
    out = model(ids)
    # one decision state feeds both EFM heads and the decision surface
    assert out["last_hidden"].shape[-1] == model.cfg.d_model
    assert out["action_logits"].shape[0] == 1
    assert "uncertainty" in out


def test_surface_config_fits_doc87_size_target():
    """Mid-scale trunk + domain vocabulary: exact constructed count is
    far inside the <=200M target (seed-scale is measured ~895.7M even
    at vocab 4096 — over target — so v1 does not start there)."""
    from aean.model_v1 import aean_v1_surface_cfg
    schema = procurement_schema(tuple(f"prod-{i}" for i in range(8)))
    torch.manual_seed(0)
    model = AEANModelV1(aean_v1_surface_cfg(), schema)
    total = sum(p.numel() for p in model.parameters())
    assert total <= PARAM_TARGET_MAX, (
        f"v1 surface at mid/domain-vocab is {total/1e6:.1f}M — "
        "over the doc-87 target")


def test_seed_preset_would_not_fit_target():
    """Pin the measured sizing fact on meta device so a silent config
    change cannot pretend the seed trunk fits the surface target."""
    schema = procurement_schema(("prod-a",))
    cfg = dataclasses.replace(kimi_k3_compact("seed"), vocab_size=4096)
    with torch.device("meta"):
        model = AEANModelV1(cfg, schema)
    total = sum(p.numel() for p in model.parameters())
    assert total > PARAM_TARGET_MAX


def test_no_network_or_download_surface():
    import inspect

    import aean.model_v1
    import aean.typed_decision
    for module in (aean.model_v1, aean.typed_decision):
        source = inspect.getsource(module).lower()
        for banned in ("urllib", "requests.", "http://", "https://",
                       "from_pretrained", "snapshot_download"):
            assert banned not in source


def test_nonfinite_hidden_decodes_abstain_not_recommend(head, schema):
    """A NaN/inf backbone state carries no measurable signal. The
    construction guarantee must hold for ARBITRARY hidden states:
    argmax over NaN logits silently picks index 0, so without handling
    a broken state would emit an arbitrary 'recommend'. The honest
    decode is abstain at declared maximum uncertainty — the measured
    abstain-on-empty win pattern — and the decision still validates."""
    for fill in (float("nan"), float("inf"), float("-inf")):
        bad = torch.full((2, 64), fill)
        decisions = head.decode(bad)
        for d in decisions:
            assert d.verdict == "abstain"
            assert d.candidate_id is None
            assert schema.validate(d) == []
            assert d.epistemic > 0 and d.epistemic == d.epistemic
            assert d.basis == "nonfinite_channel_state"


def test_nonfinite_row_isolated_per_batch(head, schema):
    """One broken row must not taint a healthy sibling in the batch."""
    good = torch.randn(1, 64)
    bad = torch.full((1, 64), float("nan"))
    decisions = head.decode(torch.cat([good, bad]))
    assert decisions[0].basis == "model_output_untrained"
    assert decisions[1].verdict == "abstain"
    assert decisions[1].basis == "nonfinite_channel_state"


def test_nonfinite_channel_logits_taint_row(head, schema):
    """A finite hidden that produces a non-finite channel (e.g. inf
    weight overflow) is equally unmeasurable — check the outputs, not
    just the input."""
    hidden = torch.randn(1, 64)
    with torch.no_grad():
        head.epistemic_head.weight.fill_(float("inf"))
    d = head.decode(hidden)[0]
    assert d.verdict == "abstain"
    assert d.basis == "nonfinite_channel_state"
    assert schema.validate(d) == []


def test_epistemic_floor_must_be_finite_nonnegative(head):
    """A negative or non-finite floor could push epistemic below the
    schema's [0, inf) domain — rejected at the boundary."""
    import pytest as _pytest
    hidden = torch.randn(1, 64)
    for floor in (-1.0, float("nan"), float("inf")):
        with _pytest.raises(ValueError):
            head.decode(hidden, epistemic_floor=floor)
