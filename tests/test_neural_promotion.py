from ops.neural_promotion import evaluate

def _tables(pv, cv, bv, tv):
    """helper: pv=in-dist, cv=citizens, bv=both, tv=tom puct survival"""
    mk = lambda s: {"survival": s, "se": 0.05, "seeds": 2}
    base_rules = mk(0.4)
    return {t: {"rules": base_rules, "puct": mk(v)} for t, v in
            (("in_distribution", pv), ("shifted_citizens", cv),
             ("shifted_both", bv), ("shifted_tom", tv))}

def test_reject_noncompliant():
    assert evaluate({"protocol_compliant": False})["verdict"] == "reject"

def test_reject_missing_tables():
    r = evaluate({"protocol_compliant": True, "per_table": {},
                  "candidates": ["puct"]})
    assert r["verdict"] == "reject" and "missing tables" in r["reasons"][0]

def test_promote_scoped_tom_win_protected_intact():
    # puct wins tom by >0.1, citizens/both within 0.1 of rules
    r = evaluate({"protocol_compliant": True, "candidates": ["puct"],
                  "per_table": _tables(0.45, 0.38, 0.40, 0.75)})
    assert r["per_regime"]["puct"]["verdict"] == "promote_scoped"
    assert r["verdict"] == "promote_scoped"

def test_citizen_collapse_blocks_promotion():
    # puct wins tom but collapses citizens (0.05 vs rules 0.4)
    r = evaluate({"protocol_compliant": True, "candidates": ["puct"],
                  "per_table": _tables(0.45, 0.05, 0.40, 0.75)})
    assert r["per_regime"]["puct"]["verdict"] == "reject"

def test_no_win_no_promotion():
    r = evaluate({"protocol_compliant": True, "candidates": ["puct"],
                  "per_table": _tables(0.45, 0.40, 0.40, 0.45)})
    assert r["verdict"] == "reject"
