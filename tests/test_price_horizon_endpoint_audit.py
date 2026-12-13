from scripts.price_horizon_endpoint_audit import classify, POLICIES


def _cell(ret=0.0, surv=1.0, share=0.2):
    return {"mean_return": ret, "survival": surv, "mean_end_share": share}


def test_classify_structural_exploit_when_persistent_everywhere():
    results = {}
    for table in ("in_distribution", "shifted_tom"):
        results[table] = {"24": {}, "72": {}}
        for h in ("24", "72"):
            results[table][h]["wait_hold"] = _cell(ret=0.0, share=0.2)
            results[table][h]["price_mod_p06"] = _cell(ret=2.0, share=0.18)
            results[table][h]["price_max_p10"] = _cell(ret=4.0, share=0.17)
    assert classify(results) == "PRICE_ENDPOINT_STRUCTURALLY_EXPLOITABLE"


def test_classify_myopia_when_gain_reverses():
    results = {}
    for table in ("in_distribution", "shifted_tom"):
        results[table] = {"24": {}, "72": {}}
        results[table]["24"]["wait_hold"] = _cell(ret=0.0)
        results[table]["24"]["price_mod_p06"] = _cell(ret=2.0)
        results[table]["24"]["price_max_p10"] = _cell(ret=4.0)
        results[table]["72"]["wait_hold"] = _cell(ret=0.0, share=0.2)
        results[table]["72"]["price_mod_p06"] = _cell(ret=-1.0, share=0.05)
        results[table]["72"]["price_max_p10"] = _cell(ret=-2.0, share=0.03)
    assert classify(results) == "SHORT_HORIZON_PRICE_MYOPIA_SUPPORTED"


def test_policy_set_fixed_before_results():
    assert set(POLICIES) == {"wait_hold", "price_cut_p02", "price_mod_p06",
                             "price_max_p10", "rules"}
