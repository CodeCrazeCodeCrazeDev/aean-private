"""nanbeige4_1 pretrained backbone — registration + honesty gates.

Weights are never auto-downloaded and are absent on this box; every
test here runs without them.
"""

import json
import os

import pytest
import torch

from aean.config import AEANConfig, nanbeige4_1
from aean.model import AEANModel, build_model
from aean import nanbeige as nb


def test_config_factory_pins_real_dims():
    cfg = nanbeige4_1()
    assert cfg.backbone_architecture == "nanbeige4_1"
    assert cfg.d_model == 2560 and cfg.n_layers == 32
    assert cfg.n_heads == 20 and cfg.n_kv_heads == 4
    assert cfg.ffn_hidden == 10496 and cfg.vocab_size == 166144
    assert cfg.hf_model_id == "Nanbeige/Nanbeige4.1-3B"
    assert cfg.untied_lm_head is True
    spec = nb.backbone_spec(cfg)
    assert spec["architecture"] == "nanbeige4_1"


def test_backbone_spec_rejects_wrong_arch_and_bad_dims():
    with pytest.raises(ValueError):
        nb.backbone_spec(AEANConfig())  # k3 cfg -> reject
    cfg = nanbeige4_1()
    cfg.n_kv_heads = 0
    with pytest.raises(ValueError):
        nb.backbone_spec(cfg)


def test_verify_config_file_detects_drift(tmp_path):
    good = dict(nb.EXPECTED_CONFIG)
    p = tmp_path / "config.json"
    p.write_text(json.dumps(good), encoding="utf-8")
    assert nb.verify_config_file(str(p)) == []
    bad = dict(good, hidden_size=1024)
    p.write_text(json.dumps(bad), encoding="utf-8")
    assert any("hidden_size" in e for e in nb.verify_config_file(str(p)))


def test_weights_status_fail_closed(tmp_path):
    cfg = nanbeige4_1()
    cfg.hf_local_dir = str(tmp_path / "absent")
    assert nb.weights_status(cfg)["status"] == "missing"
    d = tmp_path / "snap"
    d.mkdir()
    (d / "config.json").write_text(json.dumps(nb.EXPECTED_CONFIG))
    (d / "model-00001-of-00002.safetensors").write_bytes(b"x" * 64)
    cfg.hf_local_dir = str(d)
    st = nb.weights_status(cfg)
    assert st["status"] == "present" and st["weights_bytes"] == 64


def test_load_and_tokenizer_fail_closed(tmp_path):
    cfg = nanbeige4_1()
    cfg.hf_local_dir = str(tmp_path)
    model = nb.AEANHFModel(cfg)
    with pytest.raises(FileNotFoundError):
        model.load_pretrained()
    with pytest.raises(FileNotFoundError):
        nb.load_tokenizer(cfg)
    with pytest.raises(RuntimeError):
        model.forward(torch.zeros(1, 4, dtype=torch.long))


def test_build_model_dispatch():
    assert isinstance(build_model(AEANConfig(vocab_size=100, d_model=64,
                                           n_layers=1, n_heads=1,
                                           head_dim=8, mla_period=1,
                                           kv_latent_dim=8,
                                           attn_res_dim=4,
                                           latent_moe_dim=8, n_experts=1,
                                           top_k=1, expert_hidden=4,
                                           dense_ffn_hidden=8)),
                    AEANModel)
    hf = build_model(nanbeige4_1())
    assert isinstance(hf, nb.AEANHFModel)
    bad = AEANConfig(backbone_architecture="nope")
    with pytest.raises(ValueError):
        build_model(bad)


def test_hf_model_head_surface_matches_k3():
    """Same head names/shapes as AEANModel — downstream consumers
    keep working at d_model=2560."""
    cfg = nanbeige4_1()
    m = nb.AEANHFModel(cfg)
    for name in ("belief_head", "action_head", "action_param_head",
                 "value_head", "regret_head", "calibration_head",
                 "death_head", "wm_head", "reward_head"):
        assert getattr(m, name).in_features == 2560
    assert len(m.wm_ensemble_heads) == cfg.n_wm_heads - 1


def test_hf_checkpoint_state_dict_heads_only(tmp_path):
    cfg = nanbeige4_1()
    cfg.hf_local_dir = str(tmp_path)  # no backbone weights needed
    m = nb.AEANHFModel(cfg)
    sd = m.state_dict()
    assert sd and not any(k.startswith("backbone_net.") for k in sd)
    m.load_state_dict(sd)  # heads round-trip without the backbone


def test_snapshot_status_command_reports_missing(capsys):
    from scripts.nanbeige_snapshot import main
    assert main(["status"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["status"] in ("missing", "present", "incomplete")
    assert out["tokenizer_present"] is True
    assert out["disk_required_bytes"] > out["weights_bytes"]


def test_fetch_preflight_fails_closed_on_disk(tmp_path, capsys):
    from scripts import nanbeige_snapshot as ns
    orig = ns.REQUIRED_FREE_BYTES
    try:
        ns.REQUIRED_FREE_BYTES = 1 << 62  # impossible -> refuse
        assert ns.main(["fetch"]) == 1
    finally:
        ns.REQUIRED_FREE_BYTES = orig
    out = json.loads(capsys.readouterr().out)
    assert "insufficient disk space" in out["error"]


def test_hf_act_and_generate_fail_closed(tmp_path):
    """act/generate share the backbone: unloaded -> clear error."""
    cfg = nanbeige4_1()
    cfg.hf_local_dir = str(tmp_path)
    m = nb.AEANHFModel(cfg)
    ids = torch.zeros(1, 4, dtype=torch.long)
    with pytest.raises(RuntimeError):
        m.generate(ids)
    with pytest.raises(RuntimeError):
        m.act(ids)
    # eval-track probe parity: the hidden-state forecast probe calls
    # model.backbone(inp) — must exist and fail closed without weights
    with pytest.raises(RuntimeError):
        m.backbone(ids)
    assert callable(getattr(m, "backbone", None))


def test_pipeline_ckpt_roundtrip_hf(tmp_path):
    """save_ckpt + load_any_checkpoint carry a nanbeige4_1 model:
    heads-only state + arch dispatch + hf_tokenizer_id marker."""
    from training.pipeline import save_ckpt, load_any_checkpoint, \
        tokenizer_from_meta
    cfg = nanbeige4_1()
    cfg.hf_local_dir = str(tmp_path)  # weights absent — heads still save
    model = nb.AEANHFModel(cfg)
    p = tmp_path / "m.pt"
    save_ckpt(model, cfg, str(p), hf_tokenizer_id="nanbeige4_1")
    loaded, meta = load_any_checkpoint(str(p))
    assert isinstance(loaded, nb.AEANHFModel)
    assert loaded.cfg.backbone_architecture == "nanbeige4_1"
    for k, v in model.state_dict().items():
        assert torch.equal(loaded.state_dict()[k], v)
    assert meta.get("hf_tokenizer_id") == "nanbeige4_1"
    # tokenizer reference resolves to the ByteBPE-compatible adapter
    tok = tokenizer_from_meta(meta)
    assert isinstance(tok, nb.HFTokenizerAdapter)
    assert tok.vocab_size == 166144  # model embedding size, not raw count


def test_save_ckpt_adapter_writes_hf_tokenizer_id(tmp_path):
    """run_stage threads the adapter through save_ckpt(tokenizer=...) —
    it must land as the hf_tokenizer_id marker, not crash on to_dict()."""
    from training.pipeline import save_ckpt, tokenizer_from_meta
    cfg = nanbeige4_1()
    model = nb.AEANHFModel(cfg)
    adapter = nb.load_pipeline_tokenizer(cfg)
    p = tmp_path / "s.pt"
    save_ckpt(model, cfg, str(p), tokenizer=adapter)
    import torch as _t
    meta = _t.load(str(p), weights_only=True)["meta"]
    assert meta.get("hf_tokenizer_id") == "nanbeige4_1"
    assert "tokenizer" not in meta
    assert isinstance(tokenizer_from_meta(meta), nb.HFTokenizerAdapter)


def test_hf_tokenizer_adapter_bytebpe_surface():
    """The pipeline's tokenizer contract over the real HF tokenizer."""
    from aean.tokenizer import N_ACTION_TOKENS
    cfg = nanbeige4_1()
    tok = nb.load_pipeline_tokenizer(cfg)
    text = "AEAN prices a callback package at $29."
    ids = tok.encode(text)
    assert ids and all(0 <= i < 166144 for i in ids)
    assert tok.action_token_start == 166144
    assert tok.belief_token_start == 166144 + N_ACTION_TOKENS
    # reserved ids are interface parity ONLY — out of range for the
    # 166144-row pretrained embedding (max_input_id is the honest bound)
    assert tok.max_input_id == 166143
    assert tok.action_token_start > tok.max_input_id
    # decode is lossy under a different tokenizer — must be a string, no raise
    assert isinstance(tok.decode(ids), str)
    assert tok.fingerprint() == "nanbeige4_1"


def test_adapter_encodes_real_venture_corpus(tmp_path):
    """Retokenization proof: the real venture ledger + docs tokenize
    inside the 166144 range — the pipeline's corpus path is arch-ready."""
    import glob
    tok = nb.load_pipeline_tokenizer(nanbeige4_1())
    files = (glob.glob("data/ventures/*.jsonl")[:2]
             + glob.glob("docs/*.md")[:3])
    assert files, "fixture expects repo corpus files"
    for f in files:
        head = open(f, encoding="utf-8", errors="replace").read(2000)
        ids = tok.encode(head)
        assert ids and max(ids) < 166144


class _StubHFBackbone(torch.nn.Module):
    """Minimal forward-only model exposing a nanbeige4_1 cfg — exercises
    the arch-branched pipeline paths without HF weights."""

    def __init__(self, cfg):
        super().__init__()
        self.cfg = cfg
        self.embed = torch.nn.Embedding(cfg.vocab_size, 4)
        self.head = torch.nn.Linear(4, cfg.vocab_size)

    def forward(self, ids, **kw):
        return {"logits": self.head(self.embed(ids))}


def test_stage3_nanbeige_state_prefix_conditioning():
    """The nanbeige stage3 branch must (a) never call the K3-only
    new_cache/state= prefill and (b) feed each report its own state
    as a text prefix — verified by decoding the actual model input."""
    import tempfile
    from pathlib import Path
    from test_training_controls import reviewed_records, record
    from training.pipeline import stage3_advisor
    cfg = nanbeige4_1()
    m = _StubHFBackbone(cfg)
    tok = nb.load_pipeline_tokenizer(cfg)
    examples = [dict(record('alpha'), state=[0.]*19, report='alpha report'),
                dict(record('beta'), state=[1.]*19, report='beta report')]
    manifest, _ = reviewed_records(Path(tempfile.mkdtemp()), examples,
                                   'advisor')
    s1 = torch.zeros(1, 1, 19)
    s2 = torch.ones(1, 1, 19)
    seen = []
    orig = m.forward
    def spy(ids, *a, **k):
        seen.append(ids.clone())
        return orig(ids, *a, **k)
    m.forward = spy
    try:
        r = stage3_advisor(m, pairs=[(s1, "alpha report"),
                                     (s2, "beta report")],
                           tokenizer=tok, corpus_manifest=manifest)
    finally:
        m.forward = orig
    assert r["decisions_distilled"] == 2
    assert seen  # the model actually saw inputs
    prefixes = [tok.decode(s[0][:4].tolist()) for s in seen]
    assert all(p.startswith("[obs]") or p.lstrip().startswith("[obs]")
               for p in prefixes)
    # s1 (zeros) vs s2 (ones) produce different conditioning text
    first, second = seen[0][0].tolist(), seen[1][0].tolist()
    assert first != second
    assert tok.decode(first) != tok.decode(second)


def test_eval_track_loads_pipeline_layout_ckpt(tmp_path):
    """eval_track._load_aen must dispatch pipeline-layout checkpoints —
    that's the path a nanbeige heads-only arm takes as a voi candidate."""
    from eval.track import _load_aen
    from training.pipeline import save_ckpt
    cfg = nanbeige4_1()
    cfg.hf_local_dir = str(tmp_path)
    p = tmp_path / "nb.pt"
    save_ckpt(nb.AEANHFModel(cfg), cfg, str(p),
              hf_tokenizer_id="nanbeige4_1")
    model, meta = _load_aen(str(p))
    assert isinstance(model, nb.AEANHFModel)
    assert model.cfg.backbone_architecture == "nanbeige4_1"


def test_eval_track_voi_arm_builds_from_pipeline_ckpt(tmp_path):
    """candidate --ckpt <nb.pt> --policy voi reaches build_arm: the arm
    constructs (backbone lazy — the policy callable only needs weights
    when it actually picks)."""
    from eval.track import build_arm
    from training.pipeline import save_ckpt
    cfg = nanbeige4_1()
    cfg.hf_local_dir = str(tmp_path)
    p = tmp_path / "nb.pt"
    save_ckpt(nb.AEANHFModel(cfg), cfg, str(p),
              hf_tokenizer_id="nanbeige4_1")
    pick, meta = build_arm("cand", {"kind": "voi", "ckpt": str(p)})
    assert callable(pick)


def test_backbone_info_nanbeige_arch(capsys):
    from scripts.backbone_info import main as bi_main
    import sys as _s
    old = _s.argv
    try:
        _s.argv = ["backbone_info.py", "--arch", "nanbeige4_1", "--smoke"]
        bi_main()
    finally:
        _s.argv = old
    doc = json.loads(capsys.readouterr().out)
    assert doc["architecture"] == "nanbeige4_1"
    assert doc["d_model"] == 2560
    if doc["weights_status"]["status"] != "present":
        assert doc["smoke_skipped"] == "weights not on disk"
