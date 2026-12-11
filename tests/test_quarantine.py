"""quarantine-v1: design-target presets refuse REAL weight allocation.

Meta-device spec/param accounting stays allowed — that is how
scripts/smoke_test.py and the doc-87 sizing tests report numbers
without touching memory. AEAN_ALLOW_UNBUILDABLE=1 is the declared
override for hardware that can actually allocate the weights."""
import dataclasses

import pytest
import torch


def test_k3_quarantined_presets_named():
    from aean.config import (AEANConfig, aean_3b, aean_scale, aean_seed,
                             kimi_k3_compact, quarantined_preset)
    assert quarantined_preset(aean_seed()) == "aean_seed"
    assert quarantined_preset(aean_3b()) == "aean_3b/growth"
    assert quarantined_preset(aean_scale()) == "aean_scale"
    assert quarantined_preset(kimi_k3_compact("seed")) == \
        "kimi_k3_compact:seed"
    assert quarantined_preset(kimi_k3_compact("growth")) == \
        "kimi_k3_compact:growth"
    assert quarantined_preset(kimi_k3_compact("scale")) == \
        "kimi_k3_compact:scale"
    # the bare default IS the ~3B growth configuration
    assert quarantined_preset(AEANConfig()) == "aean_3b/growth"


def test_k3_runnable_presets_not_quarantined():
    from aean.config import (aean_mid, aean_tiny, kimi_k3_compact,
                             quarantined_preset)
    for cfg in (aean_tiny(), aean_mid(), kimi_k3_compact("tiny"),
                kimi_k3_compact("mid")):
        assert quarantined_preset(cfg) is None
        # field-patched variants are different configs, not presets
        assert quarantined_preset(
            dataclasses.replace(cfg, vocab_size=4096)) is None


def test_k3_construction_refused_off_meta():
    from aean import AEANModel
    from aean.config import aean_scale, kimi_k3_compact
    with pytest.raises(RuntimeError, match="design target"):
        AEANModel(aean_scale())
    with pytest.raises(RuntimeError, match="kimi_k3_compact:seed"):
        AEANModel(kimi_k3_compact("seed"))


def test_k3_meta_device_still_constructs():
    """scripts/smoke_test.py's 3B param accounting relies on this."""
    from aean import AEANModel
    from aean.config import aean_3b
    with torch.device("meta"):
        m = AEANModel(aean_3b())
    assert sum(p.numel() for p in m.parameters()) > 1e9


def test_env_override_gate(monkeypatch):
    from aean.config import aean_scale, assert_instantiable
    with pytest.raises(RuntimeError, match="AEAN_ALLOW_UNBUILDABLE"):
        assert_instantiable(aean_scale())
    monkeypatch.setenv("AEAN_ALLOW_UNBUILDABLE", "1")
    assert_instantiable(aean_scale())  # exempt, returns quietly


def test_looptf_quarantine():
    from aean.loop_transformer import (LoopTFConfig, LoopTransformer,
                                       assert_looptf_instantiable,
                                       loop_tf_10b, loop_tf_tiny,
                                       quarantined_looptf_preset)
    assert quarantined_looptf_preset(loop_tf_10b()) == "loop_tf_10b"
    assert quarantined_looptf_preset(LoopTFConfig()) is not None
    assert quarantined_looptf_preset(loop_tf_tiny()) is None
    with pytest.raises(RuntimeError, match="design target"):
        LoopTransformer(loop_tf_10b())
    with pytest.raises(RuntimeError, match="design target"):
        LoopTransformer(LoopTFConfig())
    with torch.device("meta"):
        assert_looptf_instantiable(loop_tf_10b())  # spec exempt


def test_non_config_objects_pass():
    from aean.config import quarantined_preset
    assert quarantined_preset(None) is None
    assert quarantined_preset({"d_model": 1}) is None
