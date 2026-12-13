from scripts.ranker_tom_response_ablation import classify, mean_ci


def _summary(legacy, no_response, undercut):
    out = {}
    for mode, val in (("legacy", legacy), ("no_price_response", no_response),
                      ("price_aware_undercut", undercut)):
        out[mode] = {"survival_delta": {"mean": val}}
    return out


def test_classify_response_artifact():
    s = _summary(0.4, 0.02, -0.1)
    assert classify(s) == "RANKER_TOM_EDGE_RESPONSE_ARTIFACT"


def test_classify_robust_response():
    s = _summary(0.4, 0.2, 0.16)
    assert classify(s) == "RANKER_TOM_EDGE_ROBUST_TO_RESPONSE"


def test_classify_unreplicated_or_mixed():
    assert classify(_summary(0.1, 0.0, 0.0)) == "RANKER_TOM_EDGE_MIXED_OR_UNREPLICATED"
    assert classify(_summary(0.4, 0.2, 0.0)) == "RANKER_TOM_EDGE_MIXED_OR_UNREPLICATED"


def test_mean_ci_shape():
    x = mean_ci([0.0, 1.0])
    assert x["n"] == 2 and x["mean"] == 0.5 and len(x["ci95"]) == 2
