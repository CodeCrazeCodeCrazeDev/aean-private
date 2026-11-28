import numpy as np
import pytest
import torch

from aean.repr_align import (knn_preserve_curve, linear_cka,
                             linear_cka_torch, linear_stitch_residual,
                             mutual_knn, orthogonal_procrustes,
                             pair_free_stitch_residual,
                             probe_field_accuracy)


def test_cka_identity_rotation_and_scramble():
    rng = np.random.default_rng(0)
    X = rng.normal(size=(80, 32))
    assert linear_cka(X, X) == pytest.approx(1.0, abs=1e-9)
    # rotation invariance: CKA must not penalize an orthogonal map
    Q, _ = np.linalg.qr(rng.normal(size=(32, 32)))
    assert linear_cka(X, X @ Q) == pytest.approx(1.0, abs=1e-9)
    # isotropic scaling invariance
    assert linear_cka(X, X * 37.5) == pytest.approx(1.0, abs=1e-9)
    # independent space: far below the aligned value (~1), though finite-n
    # chance CKA is well above 0 -- use a relative bound
    Y = rng.normal(size=(80, 32))
    assert linear_cka(X, Y) < 0.5
    near = X + rng.normal(scale=0.05, size=X.shape)
    assert linear_cka(X, Y) < 0.5 * linear_cka(X, near)
    # row-scrambled same columns destroy sample correspondence
    assert linear_cka(X, X[rng.permutation(80)]) < 0.5
    # symmetric
    a, b = rng.normal(size=(60, 16)), rng.normal(size=(60, 24))
    assert linear_cka(a, b) == pytest.approx(linear_cka(b, a))


def test_mutual_knn_identity_noise_and_chance():
    rng = np.random.default_rng(1)
    X = rng.normal(size=(60, 16))
    assert mutual_knn(X, X, k=5) == pytest.approx(1.0)
    # small noise keeps most neighbours
    assert mutual_knn(X, X + rng.normal(scale=0.01, size=X.shape),
                      k=5) > 0.5
    # independent spaces sit near chance overlap k/(n-1)
    Y = rng.normal(size=(60, 16))
    assert mutual_knn(X, Y, k=5) < 0.25
    # symmetric and tolerant of different dims
    a, b = rng.normal(size=(60, 16)), rng.normal(size=(60, 40))
    assert mutual_knn(a, b, 5) == pytest.approx(mutual_knn(b, a, 5))


def test_knn_fallback_when_few_samples():
    X = np.arange(12, dtype=float).reshape(4, 3)
    # k larger than n-1 is clamped, not an error
    assert mutual_knn(X, X, k=50) == pytest.approx(1.0)


def test_knn_preserve_curve_keys_and_bounds():
    rng = np.random.default_rng(2)
    X = rng.normal(size=(60, 12))
    Y = X + rng.normal(scale=0.5, size=X.shape)
    curve = knn_preserve_curve(X, Y, ks=(1, 5, 10))
    assert set(curve) == {1, 5, 10}
    assert all(0.0 <= v <= 1.0 for v in curve.values())


def test_procrustes_recovers_rotation_and_flags_unrelated():
    rng = np.random.default_rng(3)
    X = rng.normal(size=(100, 24))
    Q, _ = np.linalg.qr(rng.normal(size=(24, 24)))
    W, resid = orthogonal_procrustes(X, X @ Q)
    assert resid == pytest.approx(0.0, abs=1e-8)
    # the learned map is orthogonal and maps X onto the rotated space
    assert np.allclose(W @ W.T, np.eye(24), atol=1e-8)
    assert np.allclose(X @ W, X @ Q, atol=1e-8)
    # unrelated spaces cannot be stitched
    _, resid_bad = orthogonal_procrustes(X, rng.normal(size=(100, 24)))
    assert resid_bad > 0.9
    # ridge stitch can only do better (it allows shear/scale)
    assert linear_stitch_residual(X, rng.normal(size=(100, 24))) <= \
        resid_bad + 1e-9


def test_metrics_accept_torch_tensors_and_reject_mismatch():
    X = torch.randn(30, 8)
    Y = torch.randn(30, 8)
    assert 0.0 <= mutual_knn(X, Y, 4) <= 1.0
    assert 0.0 <= linear_cka(X, Y) <= 1.0
    with pytest.raises(ValueError):
        linear_cka(X, torch.randn(31, 8))
    with pytest.raises(ValueError):
        mutual_knn(X, torch.randn(31, 8), 4)
    with pytest.raises(ValueError):
        orthogonal_procrustes(X, torch.randn(31, 8))


def test_constant_representation_yields_zero_alignment():
    rng = np.random.default_rng(4)
    X = rng.normal(size=(50, 10))
    const = np.ones((50, 10))
    assert linear_cka(X, const) == 0.0
    _, resid = orthogonal_procrustes(X, const)
    assert resid == pytest.approx(1.0)


def test_linear_cka_torch_matches_numpy_and_flows_grad():
    rng = np.random.default_rng(5)
    X = rng.normal(size=(40, 16))
    Y = rng.normal(size=(40, 20))
    xt = torch.tensor(X, requires_grad=True)
    yt = torch.tensor(Y)
    c = linear_cka_torch(xt, yt)
    assert c.item() == pytest.approx(linear_cka(X, Y), abs=1e-6)
    (1.0 - c).backward()
    assert xt.grad is not None and torch.isfinite(xt.grad).all()
    assert float(xt.grad.abs().sum()) > 0


def test_probe_field_accuracy_learnable_vs_unlearnable():
    rng = np.random.default_rng(6)
    n = 120
    # field 0 perfectly encoded in column 0 sign; field 1 pure noise
    y0 = (rng.random(n) > 0.5).astype(int)
    X = np.hstack([y0[:, None] * 2 - 1, rng.normal(size=(n, 7))])
    y1 = rng.integers(0, 4, n)
    Y = np.stack([y0, y1], 1)
    acc = probe_field_accuracy(X[:80], Y[:80], X[80:], Y[80:])
    assert acc[0] > 0.9
    assert acc[1] < 0.6
    with pytest.raises(ValueError):
        probe_field_accuracy(X[:80], Y[:80], X[81:], Y[80:])


def test_model_output_includes_last_hidden():
    from aean import AEANModel, aean_tiny
    torch.manual_seed(0)
    model = AEANModel(aean_tiny()).eval()
    out = model(torch.randint(0, 512, (2, 24)))
    assert out["last_hidden"].shape == (2, model.cfg.d_model)


def test_jepa_predictor_and_loss():
    from aean.jepa import JEPAPredictor, jepa_loss
    torch.manual_seed(0)
    pred = JEPAPredictor(16)
    z, t = torch.randn(8, 16), torch.randn(8, 16)
    assert pred(z).shape == (8, 16)
    assert jepa_loss(pred(z), t).item() > 0
    assert jepa_loss(t, t).item() == pytest.approx(0.0)
    loss = jepa_loss(pred(z), t)
    loss.backward()
    assert any(p.grad is not None and p.grad.abs().sum() > 0
               for p in pred.parameters())


def test_sigreg_prefers_gaussian_over_collapsed():
    from aean.jepa import SIGReg
    sr = SIGReg(32, n_dirs=64, seed=0)
    g = torch.Generator().manual_seed(1)
    good = sr(torch.randn(512, 32, generator=g)).item()
    bad = sr(torch.zeros(512, 32)).item()          # collapsed
    wide = sr(torch.randn(512, 32, generator=g) * 4).item()  # sigma != 1
    assert bad > 0.0 and wide > good
    assert good < 0.2 * bad


def test_sigreg_is_nonnegative_on_gaussian_input():
    """The Epps-Pulley statistic is a squared MODULUS distance -- the
    complex square x^2-y^2 (the previous bug) dropped imaginary-part
    error and scored NEGATIVE (-2e-4 measured) on the N(0,1) target
    itself, pushing training away from isotropy."""
    from aean.jepa import SIGReg
    sr = SIGReg(32, n_dirs=64, seed=0)
    g = torch.Generator().manual_seed(1)
    for _ in range(8):
        v = sr(torch.randn(256, 32, generator=g)).item()
        assert v >= 0.0, f"SIGReg must be >= 0, got {v}"


def test_pair_free_recovers_rotation_without_pairs():
    rng = np.random.default_rng(7)
    # skewed + anisotropic data: rotation is identifiable from
    # distribution moments alone (isotropic data is not, by symmetry)
    Z = rng.gamma(2.0, size=(400, 12)) - 2.0
    X = Z @ (rng.normal(size=(12, 12)) / np.sqrt(12))
    Q, _ = np.linalg.qr(rng.normal(size=(12, 12)))
    Y = X @ Q
    Ysh = Y[rng.permutation(len(Y))]              # no correspondence
    paired = orthogonal_procrustes(X, Y)[1]
    free = pair_free_stitch_residual(X, Y)
    # evaluated on TRUE pairs: pair-free should approach the paired fit
    assert free < 0.5
    assert free < paired + 0.5
    # the fit itself ignores ordering: map recovered from shuffled Y
    # must still stitch the true pairs
    from aean.repr_align import pair_free_procrustes
    (Ux, D, Uy), _ = pair_free_procrustes(X, Ysh)
    Xc, Yc = X - X.mean(0), Y - Y.mean(0)
    resid_sh = np.linalg.norm(Xc @ Ux @ D @ Uy.T - Yc, "fro") \
        / np.linalg.norm(Yc, "fro")
    assert resid_sh < 0.5
    # unrelated spaces cannot be stitched by any recovered map
    bad = pair_free_stitch_residual(
        X, rng.gamma(2.0, size=(400, 12)) - 2.0)
    assert bad > free + 0.3


def test_channel_consistency_scores_finite():
    from aean import AEANModel, aean_tiny
    from aean.jepa import JEPAPredictor, channel_consistency
    torch.manual_seed(0)
    model = AEANModel(aean_tiny()).eval()
    pred = JEPAPredictor(model.cfg.d_model).eval()
    obs = torch.randint(0, 16, (1, 19)) \
        + torch.arange(19).unsqueeze(0) * 16
    s = channel_consistency(model, pred, obs, 0, [0.1] * 4)
    assert -1.0 <= s <= 1.0


def test_sandbox_certificate_carries_channel_consistency():
    from unittest.mock import patch
    from aean import AEANModel, aean_tiny
    from aean.jepa import JEPAPredictor
    from aean.sandbox import sandbox_decide, render_certificate
    torch.manual_seed(0)
    model = AEANModel(aean_tiny()).eval()
    pred = JEPAPredictor(model.cfg.d_model).eval()
    obs = torch.randint(0, 16, (1, 19)) \
        + torch.arange(19).unsqueeze(0) * 16
    result = {"mean_value": 1.0, "std_value": 0.0, "p_death": 0.0,
              "spread": 0.0, "futures": []}
    with patch("aean.sandbox.simulate_futures", return_value=result):
        cert = sandbox_decide(
            model, obs, [(0, [0.1] * 4), (1, [0.2] * 4)],
            n_futures=1, steps=1, channel_predictor=pred,
            uncertainty_ceiling=100.0)
    assert cert.channel_consistency is not None
    assert -1.0 <= cert.channel_consistency <= 1.0
    assert "channel consistency" in render_certificate(cert)
    with patch("aean.sandbox.simulate_futures", return_value=result):
        cert2 = sandbox_decide(
            model, obs, [(0, [0.1] * 4), (1, [0.2] * 4)],
            n_futures=1, steps=1, uncertainty_ceiling=100.0)
    assert cert2.channel_consistency is None
    assert "channel consistency" not in render_certificate(cert2)


def test_wm_head_warmstart_matches_probe():
    import numpy as np
    from aean import AEANModel, aean_tiny
    from aean.repr_align import probe_predict
    from env.economy import EconomyConfig, with_action
    from training.wm_pretrain import collect_pairs, wm_head_warmstart
    torch.manual_seed(0)
    model = AEANModel(aean_tiny()).eval()
    pairs = collect_pairs(2, seed=3, horizon=8,
                          cfg=EconomyConfig())
    info = wm_head_warmstart(model, pairs)
    assert info["n_pairs"] == len(pairs)
    # after warm-start the head's argmax IS the probe's prediction
    from belief import featurize
    H = []
    with torch.no_grad():
        for c in pairs:
            H.append(model.backbone(
                with_action(c[0], c[1], c[2]))[:, -1].numpy())
    H = np.concatenate(H)
    _, _, Y = featurize(pairs)
    probe_pred = probe_predict(H, Y, H)
    with torch.no_grad():
        head_pred = torch.cat([
            model(with_action(c[0], c[1], c[2]))["wm_logits"]
            .argmax(-1) for c in pairs]).numpy()
    assert (head_pred == probe_pred).mean() > 0.99


def test_ood_score_soft_feature_raises_uncertainty():
    from unittest.mock import patch
    from aean import AEANModel, aean_tiny
    from aean.sandbox import sandbox_decide
    torch.manual_seed(0)
    model = AEANModel(aean_tiny()).eval()
    obs = torch.randint(0, 16, (1, 19)) \
        + torch.arange(19).unsqueeze(0) * 16
    result = {"mean_value": 1.0, "std_value": 0.0, "p_death": 0.0,
              "spread": 0.0, "futures": []}
    with patch("aean.sandbox.simulate_futures", return_value=result):
        plain = sandbox_decide(model, obs, [(0, [0.1] * 4),
                                          (1, [0.2] * 4)],
                               n_futures=1, steps=1,
                               uncertainty_ceiling=100.0)
        ood = sandbox_decide(model, obs, [(0, [0.1] * 4),
                                        (1, [0.2] * 4)],
                             n_futures=1, steps=1, ood_score=0.1,
                             ood_weight=0.5,
                             uncertainty_ceiling=100.0)
    assert ood.uncertainty == plain.uncertainty + 0.5 * (1 - 0.1)
    assert ood.ood_score == 0.1 and plain.ood_score is None
    assert "ood_score" in ood.reason


def test_temporal_consistency_finite_and_wired():
    from unittest.mock import patch
    from aean import AEANModel, aean_tiny
    from aean.jepa import JEPAPredictor, temporal_consistency
    from aean.sandbox import DecisionCertificate
    from aean.worldsystem import WorldSystem
    from env.economy import EconomyConfig, EconomyEnv
    torch.manual_seed(0)
    model = AEANModel(aean_tiny()).eval()
    pred = JEPAPredictor(model.cfg.d_model).eval()
    obs = torch.randint(0, 16, (1, 19)) \
        + torch.arange(19).unsqueeze(0) * 16
    nxt = torch.randint(0, 16, (1, 19)) \
        + torch.arange(19).unsqueeze(0) * 16
    s = temporal_consistency(model, pred, obs, 0, [0.1] * 4, nxt)
    assert -1.0 <= s <= 1.0

    env = EconomyEnv(EconomyConfig(seed=4))
    env.reset()
    system = WorldSystem(model, temporal_predictor=pred)
    cert = DecisionCertificate(10, [0.0] * 4, True, "clears gates", 1.0,
                               0.0, 1.0, 0.0, 2, 1)
    probs = torch.full((16, 16), 1 / 16)
    with patch("aean.worldsystem.sandbox_decide", return_value=cert), \
         patch("aean.worldsystem.wm_predict_ensemble",
               return_value={"probs": probs}):
        rep = system.step(env, [(10, [0.0] * 4)], commit_execute=True)
    tc = rep["realized_error_report"]["temporal_consistency"]
    assert -1.0 <= tc <= 1.0


def test_state_channel_embedding_shape():
    from aean import AEANModel, aean_tiny
    from aean.jepa import state_channel_embedding
    from env.economy import BINS_PER_FIELD, N_STATE_FIELDS
    torch.manual_seed(0)
    model = AEANModel(aean_tiny()).eval()
    offs = torch.arange(N_STATE_FIELDS) * BINS_PER_FIELD
    obs = torch.randint(0, N_STATE_FIELDS * BINS_PER_FIELD, (4, 1, 19))
    emb = state_channel_embedding(model, obs, offs, BINS_PER_FIELD)
    assert emb.shape == (4, model.cfg.d_model)
    assert torch.isfinite(emb).all()
