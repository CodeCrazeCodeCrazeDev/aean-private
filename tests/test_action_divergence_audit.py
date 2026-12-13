import json

from scripts.action_divergence_audit import audit, is_price_aggression


def _row(table="t", ep=1, month=0, a_rk=0, p0=0.6, a_ru=10,
         rp0=0.0, diverged=True, delta=0.1):
    return {
        "table": table, "ep_seed": ep, "month": month,
        "a_rk": a_rk, "p_rk": [p0, 0, 0, 0],
        "a_ru": a_ru, "p_ru": [rp0, 0, 0, 0],
        "diverged": diverged, "delta": delta,
    }


def test_price_aggression_detection():
    assert is_price_aggression(_row()) is True
    assert is_price_aggression(_row(a_rk=1)) is False
    assert is_price_aggression(_row(a_ru=0, rp0=0.6)) is False


def test_audit_sparse_price_concentration(tmp_path):
    rows = [
        _row(ep=1, month=0, delta=0.8),
        _row(ep=1, month=1, diverged=False, delta=None),
        _row(ep=1, month=2, diverged=False, delta=None),
        _row(ep=2, month=0, a_rk=1, p0=0.1, delta=0.1),
        _row(ep=2, month=1, diverged=False, delta=None),
        _row(ep=2, month=2, diverged=False, delta=None),
    ]
    path = tmp_path / "steps.jsonl"
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    out = audit(str(path))
    assert out["rows"] == 6
    t = out["tables"]["t"]
    assert t["episodes"] == 2
    assert t["divergent_steps"] == 2
    assert abs(t["divergence_rate"] - (2 / 6)) < 1e-9
    assert t["top_positive_pair_share"] >= 0.5
    assert t["sparse_support_rule"]["classification"] == "SPARSE_EFFECT_SUPPORT"
    assert out["classification"] == "SPARSE_EFFECT_SUPPORT"
    assert t["price_aggressive_divergence"]["positive_mass_share"] > 0.5
