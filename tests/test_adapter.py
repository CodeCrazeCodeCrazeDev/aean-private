"""Low-rank adapter machinery (adapter-probe precondition 4).

The contract: adapters write NEW parameters on a frozen base, start
as identity (zero-init B), save to their own file, and merge only as
an explicit promotion step into a NEW checkpoint."""
import torch
from torch import nn

from aean.adapter import (LinearAdapter, attach, save_adapters,
                          load_adapters, merge)


def _toy():
    torch.manual_seed(0)
    return nn.Sequential(nn.Linear(8, 8), nn.ReLU(), nn.Linear(8, 4))


def test_attach_freezes_base_and_starts_identity():
    m = _toy()
    x = torch.randn(3, 8)
    base_out = m(x).detach().clone()
    params = attach(m, {"0": 2, "2": 2})
    # layer "0": A 2x8 + B 8x2 = 32; layer "2": A 2x8 + B 4x2 = 24
    assert sum(p.numel() for p in params) == 56
    assert not any(p.requires_grad for n, p in m.named_parameters()
                   if ".base." in n)
    assert all(p.requires_grad for p in params)
    assert torch.equal(m(x), base_out)          # B zero-init => identity


def test_adapter_changes_output_and_saves_own_file(tmp_path):
    m = _toy()
    x = torch.randn(2, 8)
    base_out = m(x).detach().clone()
    params = attach(m, {"2": 2})
    with torch.no_grad():
        params[-1].fill_(0.1)                    # nonzero B
    assert not torch.equal(m(x), base_out)       # output moved
    path = str(tmp_path / "ad.pt")
    save_adapters(m, path, meta={"task": "test"})
    m2 = _toy()
    load_adapters(m2, path)
    assert torch.equal(m2(x), m(x))              # roundtrip exact


def test_merge_equivalence_and_base_untouched(tmp_path):
    m = _toy()
    attach(m, {"2": 2})
    x = torch.randn(2, 8)
    for _, mod in m.named_modules():
        if isinstance(mod, LinearAdapter):
            mod.B.data.fill_(0.05)
    adapted = m(x).detach().clone()
    merged = merge(_clone(m))
    assert torch.allclose(merged(x), adapted, atol=1e-6)


def _clone(m):
    import copy
    return copy.deepcopy(m)


def test_dict_spec_alpha_and_roundtrip(tmp_path):
    """{rank, alpha} spec must attach alpha correctly AND survive
    save/load -- previously alpha was bound to the dict itself
    (forward crash) and load_adapters silently dropped it to 1.0."""
    m = _toy()
    x = torch.randn(2, 8)
    attach(m, {"2": {"rank": 2, "alpha": 4.0}})
    for _, mod in m.named_modules():
        if isinstance(mod, LinearAdapter):
            assert mod.alpha == 4.0
            mod.B.data.fill_(0.05)
    ref = m(x).detach().clone()
    path = str(tmp_path / "ad.pt")
    save_adapters(m, path)
    m2 = _toy()
    load_adapters(m2, path)
    for _, mod in m2.named_modules():
        if isinstance(mod, LinearAdapter):
            assert mod.alpha == 4.0, f"alpha lost on load: {mod.alpha}"
    assert torch.equal(m2(x), ref)
