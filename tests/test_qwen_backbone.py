"""qwen3_5_2b pretrained backbone — registration + honesty gates.

Weights are never auto-downloaded and are absent on this box (the
~4.6GB snapshot exceeds free disk); every test here runs without them.
The tokenizer/config files ARE on disk under data/qwen3_5_2b/.
"""

import json
import os

import pytest
import torch

from aean.config import AEANConfig, qwen3_5_2b
from aean.model import AEANModel, build_model
from aean import qwen as qw


def test_config_factory_pins_real_dims():
    cfg = qwen3_5_2b()
    assert cfg.backbone_architecture == "qwen3_5_2b"
    assert cfg.d_model == 2048 and cfg.n_layers == 24
    assert cfg.n_heads == 8 and cfg.n_kv_heads == 2
    assert cfg.head_dim == 256
    assert cfg.ffn_hidden == 6144 and cfg.vocab_size == 248320
    assert cfg.hf_model_id == "Qwen/Qwen3.5-2B"
    assert cfg.untied_lm_head is False  # tied word embeddings
    spec = qw.backbone_spec(cfg)
    assert spec["architecture"] == "qwen3_5_2b"


def test_backbone_spec_rejects_wrong_arch_and_bad_dims():
    with pytest.raises(ValueError):
        qw.backbone_spec(AEANConfig())  # k3 cfg -> reject
    from aean.config import nanbeige4_1
    with pytest.raises(ValueError):
        qw.backbone_spec(nanbeige4_1())  # other HF route -> reject
    cfg = qwen3_5_2b()
    cfg.n_kv_heads = 0
    with pytest.raises(ValueError):
        qw.backbone_spec(cfg)


def test_verify_config_file_detects_drift(tmp_path):
    good = dict(qw.EXPECTED_CONFIG)
    p = tmp_path / "config.json"
    p.write_text(json.dumps(good), encoding="utf-8")
    assert qw.verify_config_file(str(p)) == []
    bad = dict(good, text_config=dict(good["text_config"],
                                    hidden_size=1024))
    p.write_text(json.dumps(bad), encoding="utf-8")
    errs = qw.verify_config_file(str(p))
    assert any("text_config.hidden_size" in e for e in errs)


def test_verify_config_file_real_snapshot(tmp_path):
    """The real fetched config.json must pass the pinned check —
    this is the file load() will gate on."""
    real = os.path.join(qwen3_5_2b().hf_local_dir, "config.json")
    if not os.path.isfile(real):
        pytest.skip("data/qwen3_5_2b/config.json not fetched")
    assert qw.verify_config_file(real) == []


def test_weights_status_fail_closed(tmp_path):
    cfg = qwen3_5_2b()
    cfg.hf_local_dir = str(tmp_path / "absent")
    assert qw.weights_status(cfg)["status"] == "missing"
    d = tmp_path / "snap"
    d.mkdir()
    (d / "config.json").write_text(json.dumps(qw.EXPECTED_CONFIG))
    (d / "model.safetensors-00001-of-00001.safetensors").write_bytes(
        b"x" * 64)
    cfg.hf_local_dir = str(d)
    st = qw.weights_status(cfg)
    assert st["status"] == "present" and st["weights_bytes"] == 64


def test_load_and_tokenizer_fail_closed(tmp_path):
    cfg = qwen3_5_2b()
    cfg.hf_local_dir = str(tmp_path)
    model = qw.AEANHFModel(cfg)
    with pytest.raises(FileNotFoundError):
        model.load_pretrained()
    with pytest.raises(FileNotFoundError):
        qw.load_tokenizer(cfg)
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
    hf = build_model(qwen3_5_2b())
    assert isinstance(hf, qw.AEANHFModel)
    bad = AEANConfig(backbone_architecture="nope")
    with pytest.raises(ValueError):
        build_model(bad)


def test_hf_model_head_surface_matches_k3():
    """Same head names/shapes as AEANModel — downstream consumers
    keep working at d_model=2048."""
    cfg = qwen3_5_2b()
    m = qw.AEANHFModel(cfg)
    for name in ("belief_head", "action_head", "action_param_head",
                 "value_head", "regret_head", "calibration_head",
                 "death_head", "wm_head", "reward_head"):
        assert getattr(m, name).in_features == 2048
    assert len(m.wm_ensemble_heads) == cfg.n_wm_heads - 1


def test_hf_checkpoint_state_dict_heads_only(tmp_path):
    cfg = qwen3_5_2b()
    cfg.hf_local_dir = str(tmp_path)  # no backbone weights needed
    m = qw.AEANHFModel(cfg)
    sd = m.state_dict()
    assert sd and not any(k.startswith("backbone_net.") for k in sd)
    m.load_state_dict(sd)  # heads round-trip without the backbone


def test_snapshot_status_command_reports_missing(capsys):
    from scripts.qwen_snapshot import main
    assert main(["status"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["status"] in ("missing", "present", "incomplete")
    assert out["tokenizer_present"] is True
    assert out["disk_required_bytes"] > out["weights_bytes"]


def test_fetch_preflight_fails_closed_on_disk(tmp_path, capsys):
    from scripts import qwen_snapshot as qs
    orig = qs.REQUIRED_FREE_BYTES
    try:
        qs.REQUIRED_FREE_BYTES = 1 << 62  # impossible -> refuse
        assert qs.main(["fetch"]) == 1
    finally:
        qs.REQUIRED_FREE_BYTES = orig
    out = json.loads(capsys.readouterr().out)
    assert "insufficient disk space" in out["error"]


def test_hf_act_and_generate_fail_closed(tmp_path):
    """act/generate share the backbone: unloaded -> clear error."""
    cfg = qwen3_5_2b()
    cfg.hf_local_dir = str(tmp_path)
    m = qw.AEANHFModel(cfg)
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
    """save_ckpt + load_any_checkpoint carry a qwen3_5_2b model:
    heads-only state + arch dispatch + hf_tokenizer_id marker."""
    from training.pipeline import save_ckpt, load_any_checkpoint, \
        tokenizer_from_meta
    cfg = qwen3_5_2b()
    cfg.hf_local_dir = str(tmp_path)  # weights absent — heads still save
    model = qw.AEANHFModel(cfg)
    p = tmp_path / "m.pt"
    save_ckpt(model, cfg, str(p), hf_tokenizer_id="qwen3_5_2b")
    loaded, meta = load_any_checkpoint(str(p))
    assert isinstance(loaded, qw.AEANHFModel)
    assert loaded.cfg.backbone_architecture == "qwen3_5_2b"
    for k, v in model.state_dict().items():
        assert torch.equal(loaded.state_dict()[k], v)
    assert meta.get("hf_tokenizer_id") == "qwen3_5_2b"
    # tokenizer reference resolves to the ByteBPE-compatible adapter
    tok = tokenizer_from_meta(meta)
    assert isinstance(tok, qw.HFTokenizerAdapter)
    assert tok.vocab_size == 248320  # model embedding size, not raw count


def test_save_ckpt_adapter_writes_hf_tokenizer_id(tmp_path):
    """run_stage threads the adapter through save_ckpt(tokenizer=...) —
    it must land as the hf_tokenizer_id marker, not crash on to_dict()."""
    from training.pipeline import save_ckpt, tokenizer_from_meta
    cfg = qwen3_5_2b()
    model = qw.AEANHFModel(cfg)
    adapter = qw.load_pipeline_tokenizer(cfg)
    p = tmp_path / "s.pt"
    save_ckpt(model, cfg, str(p), tokenizer=adapter)
    import torch as _t
    meta = _t.load(str(p), weights_only=True)["meta"]
    assert meta.get("hf_tokenizer_id") == "qwen3_5_2b"
    assert "tokenizer" not in meta
    assert isinstance(tokenizer_from_meta(meta), qw.HFTokenizerAdapter)


def test_hf_tokenizer_adapter_bytebpe_surface():
    """The pipeline's tokenizer contract over the real HF tokenizer."""
    from aean.tokenizer import N_ACTION_TOKENS
    cfg = qwen3_5_2b()
    tok = qw.load_pipeline_tokenizer(cfg)
    text = "AEAN prices a callback package at $29."
    ids = tok.encode(text)
    assert ids and all(0 <= i < 248320 for i in ids)
    assert tok.action_token_start == 248320
    assert tok.belief_token_start == 248320 + N_ACTION_TOKENS
    # reserved ids are interface parity ONLY — out of range for the
    # 248320-row pretrained embedding (max_input_id is the honest bound)
    assert tok.max_input_id == 248319
    assert tok.action_token_start > tok.max_input_id
    # decode is lossy under a different tokenizer — must be a string, no raise
    assert isinstance(tok.decode(ids), str)
    assert tok.fingerprint() == "qwen3_5_2b"


def test_structured_token_marker_translation():
    """Reserved action/belief ids translate to marker TEXT, not raw ids
    > max_input_id: encode_structured emits only valid input ids and
    decode_structured inverts exactly."""
    cfg = qwen3_5_2b()
    tok = qw.load_pipeline_tokenizer(cfg)
    head = tok.encode("price set")
    tail = tok.encode(" done")
    mixed = (head + [tok.action_token_start + 3] + tail
             + [tok.belief_token_start + 5])
    enc = tok.encode_structured(mixed)
    assert enc and all(0 <= i <= tok.max_input_id for i in enc)
    # the marker survives BPE as verbatim text, not a special id
    assert tok.ACTION_MARKER.format(3) in tok.decode(enc)
    assert tok.BELIEF_MARKER.format(5) in tok.decode(enc)
    assert tok.decode_structured(enc) == mixed
    # plain-text ids pass through untouched
    assert tok.encode_structured(head) == head
    # anything that is neither a valid input id nor a reserved
    # structured id raises — never silently clipped
    with pytest.raises(ValueError):
        tok.encode_structured([head[0], -7])


def test_adapter_encodes_real_venture_corpus(tmp_path):
    """Retokenization proof: the real venture ledger + docs tokenize
    inside the 248320 range — the pipeline's corpus path is arch-ready."""
    import glob
    tok = qw.load_pipeline_tokenizer(qwen3_5_2b())
    files = (glob.glob("data/ventures/*.jsonl")[:2]
             + glob.glob("docs/*.md")[:3])
    assert files, "fixture expects repo corpus files"
    for f in files:
        head = open(f, encoding="utf-8", errors="replace").read(2000)
        ids = tok.encode(head)
        assert ids and max(ids) < 248320


class _StubHFBackbone(torch.nn.Module):
    """Minimal forward-only model exposing a qwen3_5_2b cfg — exercises
    the arch-branched pipeline paths without HF weights."""

    def __init__(self, cfg):
        super().__init__()
        self.cfg = cfg
        self.embed = torch.nn.Embedding(cfg.vocab_size, 4)
        self.head = torch.nn.Linear(4, cfg.vocab_size)

    def forward(self, ids, **kw):
        return {"logits": self.head(self.embed(ids))}


def test_stage3_qwen_state_prefix_conditioning():
    """The HF stage3 branch must (a) never call the K3-only
    new_cache/state= prefill and (b) feed each report its own state
    as a text prefix — verified by decoding the actual model input."""
    import tempfile
    from pathlib import Path
    from test_training_controls import reviewed_records, record
    from training.pipeline import stage3_advisor
    cfg = qwen3_5_2b()
    m = _StubHFBackbone(cfg)
    tok = qw.load_pipeline_tokenizer(cfg)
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
    decoded = [tok.decode(s[0].tolist()) for s in seen]
    assert all(d.startswith("[obs]") for d in decoded)
    # s1 (zeros) vs s2 (ones) produce different conditioning text
    first, second = seen[0][0].tolist(), seen[1][0].tolist()
    assert first != second
    assert tok.decode(first) != tok.decode(second)


def test_eval_track_loads_pipeline_layout_ckpt(tmp_path):
    """eval_track._load_aen must dispatch pipeline-layout checkpoints —
    that's the path a qwen heads-only arm takes as a voi candidate."""
    from eval.track import _load_aen
    from training.pipeline import save_ckpt
    cfg = qwen3_5_2b()
    cfg.hf_local_dir = str(tmp_path)
    p = tmp_path / "qw.pt"
    save_ckpt(qw.AEANHFModel(cfg), cfg, str(p),
              hf_tokenizer_id="qwen3_5_2b")
    model, meta = _load_aen(str(p))
    assert isinstance(model, qw.AEANHFModel)
    assert model.cfg.backbone_architecture == "qwen3_5_2b"


def test_eval_track_voi_arm_builds_from_pipeline_ckpt(tmp_path):
    """candidate --ckpt <qw.pt> --policy voi reaches build_arm: the arm
    constructs (backbone lazy — the policy callable only needs weights
    when it actually picks)."""
    from eval.track import build_arm
    from training.pipeline import save_ckpt
    cfg = qwen3_5_2b()
    cfg.hf_local_dir = str(tmp_path)
    p = tmp_path / "qw.pt"
    save_ckpt(qw.AEANHFModel(cfg), cfg, str(p),
              hf_tokenizer_id="qwen3_5_2b")
    pick, meta = build_arm("cand", {"kind": "voi", "ckpt": str(p)})
    assert callable(pick)


def test_backbone_info_qwen_arch(capsys):
    from scripts.backbone_info import main as bi_main
    from scripts import qwen_snapshot as qs
    if (qw.weights_status(qwen3_5_2b())["status"] == "present"
            and qs._avail_ram_bytes() < qs.SMOKE_REQUIRED_RAM_BYTES):
        pytest.skip("weights present but free RAM is below the smoke "
                    "gate — a real load would thrash/crash this box")
    import sys as _s
    old = _s.argv
    try:
        _s.argv = ["backbone_info.py", "--arch", "qwen3_5_2b", "--smoke"]
        bi_main()
    finally:
        _s.argv = old
    doc = json.loads(capsys.readouterr().out)
    assert doc["architecture"] == "qwen3_5_2b"
    assert doc["d_model"] == 2048
    if doc["weights_status"]["status"] != "present":
        assert doc["smoke_skipped"] == "weights not on disk"


def _tiny_vlm(transformers):
    """Config-only shrunken Qwen3_5ForConditionalGeneration — real class,
    random init, no download. Vision tower: patch 2x2, temporal 2,
    in_channels 3 -> patch feature dim 24; merge 1 -> each image token
    consumes prod(grid_thw) patches."""
    text_cfg = dict(hidden_size=64, intermediate_size=32,
                    num_hidden_layers=4, num_attention_heads=4,
                    num_key_value_heads=2, head_dim=16, vocab_size=1024,
                    max_position_embeddings=512,
                    layer_types=["linear_attention"] * 3
                                + ["full_attention"],
                    full_attention_interval=4,
                    linear_key_head_dim=16, linear_value_head_dim=16,
                    linear_num_key_heads=4, linear_num_value_heads=4,
                    linear_conv_kernel_dim=4, eos_token_id=5,
                    tie_word_embeddings=True)
    vision_cfg = dict(hidden_size=32, depth=1, intermediate_size=32,
                      num_heads=2, num_position_embeddings=16,
                      patch_size=2, temporal_patch_size=2,
                      spatial_merge_size=1, out_hidden_size=64)
    hf_cfg = transformers.Qwen3_5Config(
        text_config=text_cfg, vision_config=vision_cfg,
        image_token_id=600, video_token_id=601,
        vision_start_token_id=602, vision_end_token_id=603)
    return transformers.Qwen3_5ForConditionalGeneration(hf_cfg).eval()


def _model_with_hf(model, hf):
    cfg = model.cfg
    model.backbone_net.hf = hf  # the same assignment load() performs
    return model


def test_forward_wiring_against_real_hf_class():
    """Weight-free smoke: a shrunken REAL Qwen3_5ForConditionalGeneration
    (config-only construction — no download) injected into the backbone
    verifies the wrapper's forward/act/generate/hidden-state contract —
    everything except the trained weights. Caught a real bug: VLM
    configs nest eos_token_id inside text_config, not at top level."""
    transformers = pytest.importorskip("transformers")
    cfg = qwen3_5_2b()
    cfg.d_model = 64  # match the tiny backbone's hidden size
    model = _model_with_hf(qw.AEANHFModel(cfg), _tiny_vlm(transformers))
    ids = torch.arange(6).unsqueeze(0) % 1024
    with torch.no_grad():
        out = model(ids)
    assert out["logits"].shape == (1, 6, 1024)
    assert out["last_hidden"].shape == (1, 64)
    for key in ("action_logits", "action_params", "value", "regret",
                "uncertainty", "death_logits", "wm_logits",
                "belief_mean", "reward_pred"):
        assert key in out and out[key] is not None
    a = model.act(ids)
    assert "action" in a and "value" in a
    gen = model.generate(ids, max_new_tokens=3, temperature=0.0)
    assert ids.shape[1] <= gen.shape[1] <= ids.shape[1] + 3


def test_pixel_passthrough_reaches_vision_tower():
    """Vision passthrough is wired, not decorative: pixel_values +
    image_grid_thw + mm_token_type_ids flow through AEANHFModel.forward
    to the real VLM's vision tower, whose features replace the image-
    placeholder embeddings — so hidden states must differ from the
    same ids without pixels. mm_token_type_ids is required by the VLM
    (M-RoPE) whenever image grids are passed; 0=text, 1=image."""
    transformers = pytest.importorskip("transformers")
    cfg = qwen3_5_2b()
    cfg.d_model = 64
    model = _model_with_hf(qw.AEANHFModel(cfg), _tiny_vlm(transformers))

    image_tok = 600  # hf_cfg.image_token_id
    ids = torch.tensor([[10, image_tok, image_tok, image_tok,
                         image_tok, 20]])
    mm = torch.tensor([[0, 1, 1, 1, 1, 0]])
    grid = torch.tensor([[1, 2, 2]])          # 4 patches, merge 1 -> 4 toks
    pixels = torch.randn(4, 3 * 2 * 2 * 2)    # C*t*p*p
    with torch.no_grad():
        out_img = model(ids, pixel_values=pixels,
                        image_grid_thw=grid, mm_token_type_ids=mm)
        out_txt = model(ids)
    assert out_img["logits"].shape == (1, 6, 1024)
    assert out_img["last_hidden"].shape == (1, 64)
    assert not torch.allclose(out_img["last_hidden"],
                              out_txt["last_hidden"])


def test_pixel_passthrough_requires_mm_ids():
    """The VLM fails loud, not silent: image grids without
    mm_token_type_ids raise (M-RoPE cannot be computed) — the wrapper
    must not swallow that contract."""
    transformers = pytest.importorskip("transformers")
    cfg = qwen3_5_2b()
    cfg.d_model = 64
    model = _model_with_hf(qw.AEANHFModel(cfg), _tiny_vlm(transformers))
    ids = torch.tensor([[10, 600, 600, 600, 600, 20]])
    with pytest.raises(ValueError, match="mm_token_type_ids"):
        model(ids, pixel_values=torch.randn(4, 24),
              image_grid_thw=torch.tensor([[1, 2, 2]]))


def test_load_pretrained_casts_heads_to_backbone_dtype():
    """Regression for the Colab-found bug: EFM heads are built fp32,
    so a bf16 backbone produced 'mat1/mat2 dtype' errors on every head
    in the first real forward. load_pretrained(dtype) must leave the
    whole model in that dtype."""
    model = qw.AEANHFModel(qwen3_5_2b())
    seen = {}
    model.backbone_net.load = (
        lambda torch_dtype=torch.float32: seen.setdefault(
            "dtype", torch_dtype))
    model.load_pretrained(torch_dtype=torch.bfloat16)
    assert seen["dtype"] == torch.bfloat16
    assert {p.dtype for p in model.parameters()} == {torch.bfloat16}


def test_verify_fails_closed_without_weights(capsys):
    """`verify` is the zero-RAM structural check; with no safetensors on
    disk it reports verified:false and exits nonzero."""
    from scripts.qwen_snapshot import main
    if qw.weights_status(qwen3_5_2b())["status"] == "present":
        pytest.skip("weights present — real verify is an operator run")
    assert main(["verify"]) == 1
    out = json.loads(capsys.readouterr().out)
    assert out["verified"] is False


def test_smoke_fails_closed_on_ram(capsys):
    """smoke refuses before loading when free RAM can't hold a bf16
    checkpoint — the same honesty contract as the disk gate."""
    from scripts import qwen_snapshot as qs
    if qs._avail_ram_bytes() >= qs.SMOKE_REQUIRED_RAM_BYTES:
        pytest.skip("enough RAM to attempt a real load")
    assert qs.main(["smoke"]) == 1
    out = json.loads(capsys.readouterr().out)
    assert "insufficient free RAM" in out["reason"]
