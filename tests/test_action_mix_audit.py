from scripts.action_mix_audit import ACTION_NAMES


def test_action_names_match_economy_action_semantics():
    assert [ACTION_NAMES[i] for i in range(11)] == [
        "PRICE", "BUILD", "BUY", "HIRE", "FIRE", "RAISE",
        "SPEND", "PARTNER", "PIVOT", "KILL", "WAIT"]
