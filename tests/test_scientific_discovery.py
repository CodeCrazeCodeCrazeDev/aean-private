"""Executable checks for scientific-discovery-v1 (upgrade 03)."""
import pytest

from ops.scientific_discovery import analyze, design_experiment, \
    generate_hypotheses

CLAIM = {"strategy": "annual_prepay_discount", "metric": "trial_to_paid",
         "min_effect": 0.10}


def design(max_units=10_000):
    h = generate_hypotheses(CLAIM)[0]
    return design_experiment(h, baseline_rate=0.2, min_effect=0.10,
                             max_units=max_units, locked_at=100.0)


def result(d, c=(400, 80), t=(400, 130), **kw):
    r = {"design_hash": d["design_hash"], "metric": "trial_to_paid",
         "provenance": "observed", "recorded_at": 200.0,
         "control": {"n": c[0], "conversions": c[1]},
         "treatment": {"n": t[0], "conversions": t[1]}}
    r.update(kw)
    return r


def test_competing_hypotheses_always_generated():
    ids = [h["id"] for h in generate_hypotheses(CLAIM)]
    assert ids[0] == "H1_strategy_effect" and "H0_null" in ids
    assert "H2_measurement_artifact" in ids and len(ids) == 4
    with pytest.raises(ValueError):
        generate_hypotheses({**CLAIM, "min_effect": 0})


def test_power_sized_design_and_unaffordable_reported():
    d = design()
    assert d["required_n_per_arm"] > 100 and d["feasible"]
    assert not design(max_units=50)["feasible"]


def test_supported_rejected_inconclusive():
    d = design()
    n = d["required_n_per_arm"]
    sup = analyze(d, result(d, (n, int(0.2 * n)), (n, int(0.35 * n))))
    assert sup["verdict"] == "supported" and sup["strategy_admissible"]
    rej = analyze(d, result(d, (n, int(0.2 * n)), (n, int(0.21 * n))))
    assert rej["verdict"] == "rejected" and not rej["strategy_admissible"]
    inc = analyze(d, result(d, (20, 4), (20, 9)))
    assert inc["verdict"] == "inconclusive"


@pytest.mark.parametrize("tamper", [
    lambda d, r: d.update(min_effect=0.01),
    lambda d, r: r.update(design_hash="0" * 64),
    lambda d, r: r.update(metric="signups"),
    lambda d, r: r.update(provenance="simulated"),
    lambda d, r: r.update(recorded_at=50.0),
    lambda d, r: r["treatment"].update(conversions=10_000),
    lambda d, r: r["control"].update(n=10),
])
def test_invalid_results_detected(tamper):
    d = design()
    n = d["required_n_per_arm"]
    r = result(d, (n, int(0.2 * n)), (n, int(0.35 * n)))
    tamper(d, r)
    out = analyze(d, r)
    assert out["verdict"] == "invalid" and not out["strategy_admissible"]


def test_design_binds_strategy_and_honours_alpha_power():
    a = generate_hypotheses(CLAIM)[0]
    b = generate_hypotheses({**CLAIM, "strategy": "other pricing"})[0]
    kw = dict(baseline_rate=0.2, min_effect=0.1, max_units=10_000,
              locked_at=100.0)
    assert design_experiment(a, **kw)["design_hash"] != \
        design_experiment(b, **kw)["design_hash"]
    base = design_experiment(a, **kw)["required_n_per_arm"]
    assert design_experiment(a, alpha=0.01, **kw)["required_n_per_arm"] > base
    assert design_experiment(a, power=0.95, **kw)["required_n_per_arm"] > base
    with pytest.raises(ValueError):
        design_experiment(a, alpha=1.5, **kw)


def test_effect_exactly_at_threshold_is_supported():
    d = design()
    assert analyze(d, result(d, c=(1000, 200), t=(1000, 300)))["verdict"] \
        == "supported"


def test_zero_min_effect_rejected():
    with pytest.raises(ValueError, match="positive"):
        design_experiment(generate_hypotheses(CLAIM)[0], baseline_rate=0.2,
                          min_effect=0, max_units=10_000, locked_at=100.0)
