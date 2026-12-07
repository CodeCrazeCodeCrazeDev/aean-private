"""Tests for scripts/substrate_upgrade_v5.py protocol identity."""

import eval.substrate_upgrade_v4 as su4
import scripts.substrate_upgrade_v5 as su5


def test_protocol_constants_pinned():
    assert su5.PROTOCOL_ID == 'substrate-upgrade-v5-carve-replication'
    assert su5.SEEDS == (101, 103, 107)
    assert su5.ARMS == ('control', 'carve')
    assert su5.OUT == 'data/substrate_upgrade_v5_carve_replication.json'


def test_replication_seeds_are_independent_of_search_panel():
    assert not set(su5.SEEDS) & set(su4.SEEDS)


def test_replication_arm_set_is_minimal():
    assert set(su5.ARMS) == {'control', 'carve'}
    assert 'dca' not in su5.ARMS
    assert 'combined' not in su5.ARMS
