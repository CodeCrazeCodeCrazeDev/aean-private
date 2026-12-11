"""GRU transition baseline — the memory-capable 'implicit construction'
competitor for awi-mech-v2.

A single recurrent net over the (obs-feat, action, params) sequence
predicting next-step obs features. Unlike RidgeTransition it carries a
hidden state across months, so a lag mechanism like settlement delay is
*expressible* in its input/output signature — the honest test of whether
explicit construction is needed, or the mechanism can be learned
implicitly from the same evidence budget.

Interface matches the awi arms: next_bins(obs, a, p, ctx) where ctx
carries mutable 'feat_seq' / 'act_seq' histories (extended in place so
_predict_cash_path can chain). Predictions are continuous feats ->
binned per field.
"""
import numpy as np
import torch
import torch.nn as nn

from env.economy import N_STATE_FIELDS, BINS_PER_FIELD

F, B = N_STATE_FIELDS, BINS_PER_FIELD
N_ACT = 11
_IN = F + N_ACT + 4          # feats + action one-hot + params


class _GRU(nn.Module):
    def __init__(self, hid=64):
        super().__init__()
        self.rnn = nn.GRU(_IN, hid, batch_first=True)
        self.head = nn.Linear(hid, F)

    def forward(self, x, lengths=None):
        if lengths is None:
            h, _ = self.rnn(x)
            return self.head(h[:, -1])
        packed = nn.utils.rnn.pack_padded_sequence(
            x, lengths.cpu(), batch_first=True, enforce_sorted=False)
        h, _ = self.rnn(packed)
        out, _ = nn.utils.rnn.pad_packed_sequence(h, batch_first=True)
        idx = (lengths - 1).view(-1, 1, 1).expand(-1, 1, out.size(-1))
        return self.head(out.gather(1, idx).squeeze(1))


def _xs(feat_seq, act_seq):
    """Sequence rows [feat(19) | action onehot(11) | params(4)]."""
    rows = np.zeros((len(feat_seq), _IN), dtype=np.float32)
    for k, (f, (a, p)) in enumerate(zip(feat_seq, act_seq)):
        rows[k, :F] = f
        rows[k, F + a] = 1.0
        rows[k, F + N_ACT:] = np.asarray(p, dtype=float)[:4]
    return rows


class GRUTransition:
    """GRU fit on record sequences; predicts all F fields -> bins."""

    def __init__(self, net):
        self.net = net.eval()

    @classmethod
    def fit(cls, records, hid=64, steps=300, lr=3e-3, batch=32,
            seed=0):
        torch.manual_seed(seed)
        rng = np.random.default_rng(seed)
        net = _GRU(hid)
        opt = torch.optim.Adam(net.parameters(), lr=lr)
        # each record is a sample: input seq months 0..t, target = next
        # feats. Re-derive next feats from rec['next'] is binned — use
        # feat-level target from the FOLLOWING record's feat when the
        # episode continues, else drop the terminal sample.
        xs_list, ys = [], []
        for i, r in enumerate(records):
            if r["done"]:
                continue
            nxt = records[i + 1]
            xs_list.append(_xs(r["feat_seq"], r["act_seq"]))
            ys.append(nxt["feat"])
        if not xs_list:
            return cls(net)
        Y = torch.tensor(np.array(ys), dtype=torch.float32)
        net.train()
        for _ in range(steps):
            idx = rng.integers(0, len(xs_list), size=min(batch,
                                                       len(xs_list)))
            # batched variable-length forward (right-zero-pad + pack);
            # same mean-MSE objective as a per-sample loop, ~30x faster
            lens = torch.tensor([len(xs_list[j]) for j in idx])
            x = torch.zeros(len(idx), int(lens.max()), _IN)
            for k, j in enumerate(idx):
                x[k, :lens[k]] = torch.from_numpy(xs_list[j])
            loss = ((net(x, lens) - Y[torch.from_numpy(idx)]) ** 2).mean()
            opt.zero_grad()
            loss.backward()
            opt.step()
        return cls(net)

    def n_params(self):
        return sum(p.numel() for p in self.net.parameters())

    def predict_feats(self, ctx: dict, a: int, p: list) -> np.ndarray:
        """Predicted next-step feature vector; extends ctx in place so
        chained callers (_predict_cash_path) keep a coherent history.

        ctx invariant: feat_seq has months 0..t (len t+1, last is the
        current obs), act_seq has REALIZED actions for months 0..t-1
        (len t). The evaluated (a, p) pairs with the current feat."""
        fs, asq = ctx["feat_seq"], ctx["act_seq"]
        x = torch.from_numpy(_xs(fs, asq + [(a, p)])).unsqueeze(0)
        with torch.no_grad():
            pf = self.net(x)[0].numpy()
        fs.append(pf.tolist())
        asq.append((a, list(p)))
        return pf

    def next_bins(self, obs, a, p, ctx: dict | None = None):
        if ctx is None or "feat_seq" not in ctx:
            return (obs[0].numpy() - np.arange(F) * B)
        pf = np.clip(self.predict_feats(ctx, a, p), 0.0, 1.0)
        return np.minimum(B - 1, (pf * B).astype(int))
