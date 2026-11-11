"""Representation-alignment metrics -- the Platonic Representation
Hypothesis (Huh et al., 2024) toolkit.

PRH: models trained on different data/objectives/architectures converge
toward a shared statistical model of the underlying reality. Operationally
that means *the similarity structure a model induces over the same inputs*
can be compared, and when two representations have converged a small linear
map stitches one into the other.

Where that is used in this repo:

  * world-model diagnosis -- does the backbone's decision state encode the
    same sample-similarity structure as the statistical (ridge/belief)
    features that currently out-forecast it? If yes, the gap is decoding;
    if no, the representation itself lacks the structure.
  * per-field audit -- which state fields' bin structure is present in the
    hidden state (CKA against each field's one-hot), so representation
    gaps can be named field-by-field instead of as one scalar loss.
  * layer convergence -- per-block CKA against the final representation
    picks the earliest sufficient depth (the early-exit finding measured
    layer 4 ~= full depth; this quantifies it).
  * ensemble independence audit -- the wm ensemble heads share one
    backbone, so "shared backbone != independent evidence" is a caveat
    until measured. CKA between head-induced output representations says
    how far the heads have actually converged toward the same function.
  * cross-channel check -- tokenized obs vs the typed state-encoder path:
    two encodings of the same underlying state should converge toward the
    same representation if both capture it.
  * stitching -- orthogonal Procrustes learns a rotation between aligned
    spaces; the residual says how much of the reference space is NOT
    expressible in the learned one (and vice versa).

Metrics are pure numpy so they run identically on tensors or arrays and
need no sklearn. All return numbers in [0, 1] where 1.0 is maximal
alignment, except `procrustes` which returns a residual (0 = perfect
stitch).
"""

import numpy as np


def _as_np(X) -> np.ndarray:
    """Accept numpy / torch tensors / lists -> float64 2-D array."""
    if hasattr(X, "detach"):
        X = X.detach().cpu().numpy()
    X = np.asarray(X, dtype=np.float64)
    if X.ndim == 1:
        X = X.reshape(-1, 1)
    if X.ndim != 2:
        raise ValueError(f"expected 2-D (samples x dims), got {X.shape}")
    return X


def _center(X: np.ndarray) -> np.ndarray:
    return X - X.mean(axis=0, keepdims=True)


def linear_cka(X, Y) -> float:
    """Centered Kernel Alignment with linear kernels (Kornblith 2019).

    CKA(X, Y) = ||Yc^T Xc||_F^2 / (||Xc^T Xc||_F * ||Yc^T Yc||_F)
    where c is column-centering over samples. Invariant to orthogonal
    rotation and isotropic scaling of either space -- exactly the
    invariances a representation-level comparison needs.
    """
    X, Y = _as_np(X), _as_np(Y)
    if X.shape[0] != Y.shape[0]:
        raise ValueError("sample counts differ")
    Xc, Yc = _center(X), _center(Y)
    cross = np.linalg.norm(Yc.T @ Xc, "fro") ** 2
    nx = np.linalg.norm(Xc.T @ Xc, "fro")
    ny = np.linalg.norm(Yc.T @ Yc, "fro")
    if nx < 1e-12 or ny < 1e-12:
        return 0.0                        # a constant representation
                                          # carries no structure to align
    return float(cross / (nx * ny))


def _knn_sets(X: np.ndarray, k: int) -> list:
    """k nearest-neighbour index sets (excluding self)."""
    d2 = ((X[:, None, :] - X[None, :, :]) ** 2).sum(-1)
    n = X.shape[0]
    np.fill_diagonal(d2, np.inf)
    order = np.argsort(d2, axis=1)
    return [set(order[i, :k].tolist()) for i in range(n)]


def mutual_knn(X, Y, k: int = 10) -> float:
    """PRH paper's alignment metric: mean fraction of a point's k-NN in
    representation X that are also k-NN in representation Y.

    Symmetric by construction (the overlap is mutual). Falls back to
    k = n-1 neighbours when fewer than k+1 samples exist.
    """
    X, Y = _as_np(X), _as_np(Y)
    n = X.shape[0]
    if n != Y.shape[0]:
        raise ValueError("sample counts differ")
    if n < 2:
        return 1.0
    k = max(1, min(k, n - 1))
    nx, ny = _knn_sets(X, k), _knn_sets(Y, k)
    overlap = sum(len(nx[i] & ny[i]) for i in range(n)) / (n * k)
    return float(overlap)


def knn_preserve_curve(X, Y, ks=(1, 5, 10, 25, 50)) -> dict:
    """Mutual k-NN at several neighbourhood sizes -- local structure
    (small k) vs global structure (large k) can diverge; a model can keep
    the global manifold while scrambling local neighbourhoods."""
    return {int(k): mutual_knn(X, Y, k) for k in ks}


def orthogonal_procrustes(X, Y) -> tuple:
    """Best orthogonal map W taking X -> Y (paired samples).

    Returns (W, relative_residual) where
        residual = ||Xc W - Yc||_F / ||Yc||_F   in [0, inf), 0 = perfect.
    A near-zero residual means the two representations differ only by a
    rotation -- the strongest form of 'same platonic representation'.
    """
    X, Y = _as_np(X), _as_np(Y)
    if X.shape[0] != Y.shape[0]:
        raise ValueError("sample counts differ")
    Xc, Yc = _center(X), _center(Y)
    U, _, Vt = np.linalg.svd(Xc.T @ Yc, full_matrices=False)
    W = U @ Vt
    denom = np.linalg.norm(Yc, "fro")
    resid = float(np.linalg.norm(Xc @ W - Yc, "fro") / denom) \
        if denom > 1e-12 else 1.0
    return W, resid


def linear_stitch_residual(X, Y, lam: float = 1e-3) -> float:
    """Unconstrained ridge map X -> Y residual (allows non-orthogonal
    maps, so <= the Procrustes residual). The gap between the two says
    whether alignment is rotational only or needs scaling/shear."""
    X, Y = _as_np(X), _as_np(Y)
    if X.shape[0] != Y.shape[0]:
        raise ValueError("sample counts differ")
    Xc, Yc = _center(X), _center(Y)
    A = Xc.T @ Xc + lam * np.eye(Xc.shape[1])
    W = np.linalg.solve(A, Xc.T @ Yc)
    denom = np.linalg.norm(Yc, "fro")
    return float(np.linalg.norm(Xc @ W - Yc, "fro") / denom) \
        if denom > 1e-12 else 1.0


def linear_cka_torch(X, Y):
    """Differentiable linear CKA (torch). Same formula as `linear_cka`;
    used as an alignment auxiliary loss (loss = 1 - cka)."""
    import torch
    X = X - X.mean(0, keepdim=True)
    Y = Y - Y.mean(0, keepdim=True)
    cross = (Y.T @ X).pow(2).sum()
    nx = (X.T @ X).pow(2).sum().clamp_min(1e-24).sqrt()
    ny = (Y.T @ Y).pow(2).sum().clamp_min(1e-24).sqrt()
    return cross / (nx * ny)


def probe_predict(X_train, Y_train, X_test, lam: float = 1.0):
    """Closed-form ridge readout: X -> per-field argmax bin predictions.
    Returns (n_test, n_fields) predicted bin ids."""
    Xtr, Xte = _as_np(X_train), _as_np(X_test)
    Ytr = np.asarray(Y_train, dtype=np.int64)
    if Ytr.ndim == 1:
        Ytr = Ytr[:, None]
    if Xtr.shape[0] != Ytr.shape[0]:
        raise ValueError("train sample counts differ")
    n_bins = int(Ytr.max()) + 1
    Xb = np.hstack([Xtr, np.ones((len(Xtr), 1))])
    Xtb = np.hstack([Xte, np.ones((len(Xte), 1))])
    A = Xb.T @ Xb + lam * np.eye(Xb.shape[1])
    pinv = np.linalg.solve(A, Xb.T)
    preds = np.empty((len(Xte), Ytr.shape[1]), dtype=np.int64)
    for f in range(Ytr.shape[1]):
        W = pinv @ np.eye(n_bins)[Ytr[:, f]]
        preds[:, f] = (Xtb @ W).argmax(1)
    return preds


def probe_field_accuracy(X_train, Y_train, X_test, Y_test,
                         lam: float = 1.0) -> np.ndarray:
    """Closed-form ridge probe, per target field.

    The complementary test to CKA: CKA compares geometry; a probe asks
    whether the target information is *linearly decodable* at all. Fits
    one ridge readout per field (X -> one-hot of the target bin, argmax)
    and returns per-field test accuracy, shape (n_fields,). Low CKA +
    high probe accuracy = same information, different geometry; low CKA
    + low probe accuracy = the information is genuinely absent.
    """
    Xtr, Xte = _as_np(X_train), _as_np(X_test)
    Ytr = np.asarray(Y_train, dtype=np.int64)
    Yte = np.asarray(Y_test, dtype=np.int64)
    if Ytr.ndim == 1:
        Ytr = Ytr[:, None]
    if Yte.ndim == 1:
        Yte = Yte[:, None]
    if Xtr.shape[0] != Ytr.shape[0] or Xte.shape[0] != Yte.shape[0] \
            or Ytr.shape[1] != Yte.shape[1]:
        raise ValueError("train/test sample or field counts differ")
    n_bins = int(max(Ytr.max(), Yte.max())) + 1
    Xb = np.hstack([Xtr, np.ones((len(Xtr), 1))])
    Xtb = np.hstack([Xte, np.ones((len(Xte), 1))])
    A = Xb.T @ Xb + lam * np.eye(Xb.shape[1])
    pinv = np.linalg.solve(A, Xb.T)
    accs = np.empty(Ytr.shape[1])
    for f in range(Ytr.shape[1]):
        W = pinv @ np.eye(n_bins)[Ytr[:, f]]
        accs[f] = ((Xtb @ W).argmax(1) == Yte[:, f]).mean()
    return accs


def _eigbasis(Xc: np.ndarray, keep: int):
    """Top-`keep` principal eigenvectors of the sample covariance,
    descending eigenvalue order."""
    evals, evecs = np.linalg.eigh(Xc.T @ Xc)
    idx = np.argsort(evals)[::-1][:keep]
    return evecs[:, idx], evals[idx]


def pair_free_procrustes(X, Y):
    """Estimate an orthogonal map X -> Y WITHOUT paired samples --
    the PRH/JEPA 'alignment needs no pairs' result, applied.

    If Y = X Q for an orthogonal Q, then cov(Y) = Q^T cov(X) Q and the
    sorted eigenbases match up to per-axis sign. So: eigendecompose
    both covariances, pair eigenvectors by eigenvalue order, and
    resolve each axis's sign via third moments (skewness) of the
    projected data -- all distribution-level quantities, no sample
    correspondence needed.

    Identifiability caveats (returned in `info`):
      * repeated eigenvalues leave a free rotation inside that
        eigenspace -- unrecoverable from moments alone
      * near-zero skew makes sign unrecoverable (Gaussian data)
      * `spectral_mismatch` = mean |lambda_x - lambda_y| / mean lambda_x
        on the matched components: large means the two spaces' spectra
        disagree and any recovered map is unreliable

    Returns ((Ux, D_sign, Uy), info). Apply as Xc @ Ux @ D_sign @ Uy.T.
    """
    X, Y = _as_np(X), _as_np(Y)
    Xc, Yc = _center(X), _center(Y)
    m = min(X.shape[1], Y.shape[1])
    Ux, ex = _eigbasis(Xc, m)
    Uy, ey = _eigbasis(Yc, m)
    px, py = Xc @ Ux, Yc @ Uy
    sx = (px ** 3).mean(0)
    sy = (py ** 3).mean(0)
    s = np.sign(sx * sy)
    s[s == 0] = 1.0
    D = np.diag(s)
    info = {
        "spectral_mismatch": float(
            np.abs(ex - ey).mean() / (np.abs(ex).mean() + 1e-9)),
        "min_eigengap_frac": float(
            (np.diff(-ex) / (ex[:-1] + 1e-9)).min())
            if len(ex) > 1 else 1.0,
        "skew_product": float(np.abs(sx * sy).mean()),
    }
    return (Ux, D, Uy), info


def pair_free_stitch_residual(X, Y, seed: int = 0, **kw) -> float:
    """Evaluate pair_free_procrustes on TRUE pairs (when they exist):
    relative residual of the recovered map applied to centered X."""
    X, Y = _as_np(X), _as_np(Y)
    if X.shape[0] != Y.shape[0]:
        raise ValueError("true-pair evaluation needs equal sample counts")
    (Ux, D, Uy), _ = pair_free_procrustes(X, Y)
    Xc, Yc = _center(X), _center(Y)
    mapped = Xc @ Ux @ D @ Uy.T
    denom = np.linalg.norm(Yc, "fro")
    return float(np.linalg.norm(mapped - Yc, "fro") / denom) \
        if denom > 1e-12 else 1.0
