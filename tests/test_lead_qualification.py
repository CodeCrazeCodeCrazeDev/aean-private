from ops.lead_qualification import score


def test_score_bant_and_meddic():
    sigs = [
        {"dimension": "budget", "strength": "strong",
         "confidence": "high", "source_id": "news-1"},
        {"dimension": "need", "strength": "strong",
         "confidence": "medium", "source_id": "blog-2"},
        {"dimension": "identify_pain", "strength": "moderate",
         "confidence": "high", "source_id": "review-3"},
    ]
    out = score(sigs)
    assert out["bant_total"] == 42.5  # budget 25*1.0 + need 25*0.7
    assert out["bant"]["authority"]["score"] == 0.0
    assert out["meddic"]["identify_pain"]["score"] == 2.0
    assert out["bant_grade"] == "C"  # 42.5 -> C
    assert out["mutates"] is False


def test_unsourced_and_invalid_rejected():
    out = score([
        {"dimension": "budget", "strength": "strong",
         "confidence": "high"},                      # no source_id
        {"dimension": "bogus", "strength": "strong",
         "confidence": "high", "source_id": "x"},
        {"dimension": "need", "strength": "strong",
         "confidence": "high", "source_id": "s1"},
    ])
    assert len(out["unsourced_or_invalid_signals"]) == 2
    assert out["bant"]["need"]["score"] == 25.0
