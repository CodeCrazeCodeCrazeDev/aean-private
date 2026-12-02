"""Forecast synthetic invoice-driven cash shortfalls using as-of-day-zero data."""

import argparse
import json
import resource
import time
from pathlib import Path

import numpy as np
import torch
from torch import nn

HORIZONS = np.array([7, 14, 28])
SEEDS = (71, 72, 73)


def generate(seed, n, pattern):
    rng = np.random.default_rng(seed)
    payer = np.tile(np.repeat(np.arange(4), 3), (n, 1))
    distress = rng.random((n, 4)) < (0.48 if pattern == 3 else 0.23)
    historic_due = rng.integers(-80, -21, size=(n, 4, 8))
    historic_pay = historic_due + rng.poisson(4, size=historic_due.shape) + 16 * distress[..., None]
    historic_lag = historic_pay - historic_due
    observed = historic_pay <= 0
    paid_on_time = observed & (historic_lag <= 7)
    late_rate = 1.0 - paid_on_time.mean(axis=2)

    due = rng.integers(-20, 24, size=(n, 12))
    amount = rng.lognormal(2.2, 0.55, size=due.shape)
    lag = rng.poisson(5, size=due.shape) + 16 * np.take_along_axis(distress, payer, axis=1)
    if pattern == 1:
        lag += rng.integers(0, 6, size=due.shape)
    if pattern == 2:
        lag += 21 * (rng.random((n, 1)) < 0.38)
    if pattern == 3:
        lag += 13 * np.take_along_axis(distress, payer, axis=1)
    pay = np.maximum(1, due + lag)
    cash = rng.uniform(3, 45, size=n)
    obligations = rng.uniform(12, 36, size=(n, 3)).cumsum(1)
    receives = (amount[..., None] * (pay[..., None] <= HORIZONS)).sum(1)
    targets = ((cash[:, None] + receives - obligations) < 0).any(1)
    return {
        "due": due, "amount": amount, "payer": payer, "cash": cash, "obligations": obligations,
        "historic_due": historic_due, "historic_pay_asof": np.where(observed, historic_pay, 0),
        "observed": observed, "late_rate": late_rate, "targets": targets, "pay": pay,
    }


def buckets(data):
    due_bin = np.digitize(data["due"], [-12, -5, 2, 9, 16])
    late = np.take_along_axis(data["late_rate"], data["payer"], axis=1)
    return due_bin * 4 + np.minimum((late * 4).astype(int), 3)


def fit_tracker(data):
    first_due_bucket = buckets(data)
    pay_class = np.digitize(data["pay"], HORIZONS, right=True)
    counts = np.full((24, 4), 1.0)
    np.add.at(counts, (first_due_bucket.ravel(), pay_class.ravel()), 1)
    return counts / counts.sum(1, keepdims=True)


def features(data, distribution, seed):
    probabilities = distribution[buckets(data)]
    rng = np.random.default_rng(seed)
    cash = data["cash"][:, None] - data["obligations"]
    expected = cash + (data["amount"][..., None] * probabilities.cumsum(-1)[..., :3]).sum(1)
    uniforms = rng.random((len(cash), 64, 12, 1))
    arrives = uniforms < probabilities.cumsum(-1)[:, None, :, :3]
    predicted = data["amount"][:, None, :, None] * arrives
    flow_risk = (cash[:, None, :] + predicted.sum(2) < 0).any(2).mean(1)
    obs = data["observed"].astype(float)
    history = np.stack((data["historic_due"], data["historic_pay_asof"], obs), axis=-1)
    common = np.column_stack((data["cash"], data["obligations"], data["amount"], data["due"],
                              history.reshape(len(cash), -1), data["late_rate"],
                              expected, flow_risk))
    return torch.from_numpy(common).float(), torch.from_numpy(flow_risk).float()


def combat_features(x):
    # Pair products on shared state summaries, including tracker margin and risk.
    summary = torch.cat((x[:, :4], x[:, -8:]), dim=1)
    i, j = torch.triu_indices(summary.shape[1], summary.shape[1])
    return torch.cat((x, summary[:, i] * summary[:, j]), dim=1)


def fitted_ridge(x, y):
    z = combat_features(x)
    z = torch.cat((z, torch.ones(len(z), 1)), dim=1)
    penalty = torch.eye(z.shape[1]) * 10
    penalty[-1, -1] = 0
    w = torch.linalg.solve(z.T @ z + penalty, z.T @ y)
    return lambda a: combat_features(a) @ w[:-1] + w[-1]


def calibrate(raw, outcome, target):
    center = raw.mean()
    spread = raw.std().clamp_min(1e-6)
    x = (raw - center) / spread
    params = torch.zeros(2, requires_grad=True)
    solver = torch.optim.LBFGS([params], max_iter=30, line_search_fn="strong_wolfe")

    def closure():
        solver.zero_grad()
        loss = nn.functional.binary_cross_entropy_with_logits(params[0] * x + params[1], outcome)
        loss = loss + 0.001 * params.square().sum()
        loss.backward()
        return loss

    solver.step(closure)
    return [(params.detach()[0] * (v - center) / spread + params.detach()[1]).sigmoid() for v in target]


def measurements(probs, truth):
    alert = probs >= 0.5
    misses = (~alert & truth.bool()).sum().item()
    alarms = (alert & ~truth.bool()).sum().item()
    positives = int(truth.sum())
    ece = 0.0
    ids = (probs * 10).long().clamp(max=9)
    for i in range(10):
        selected = ids == i
        if selected.any():
            ece += selected.float().mean().item() * abs((probs[selected] - truth[selected]).mean().item())
    return {"worlds": len(truth), "positive": positives, "missed_shortfalls": misses,
            "false_alarms": alarms, "miss_rate": misses / positives,
            "false_alarm_rate": alarms / (len(truth) - positives), "ece": ece,
            "brier": (probs - truth).square().mean().item(),
            "log_loss": nn.functional.binary_cross_entropy(probs.clamp(1e-6, 1 - 1e-6), truth).item()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    torch.set_num_threads(1)
    start = time.perf_counter()
    datasets = [(20261, 4096, 0), (20262, 1024, 0), (20263, 768, 0),
                (20264, 768, 2), (20265, 768, 3)]
    generated = []
    for i, (seed, n, pattern) in enumerate(datasets):
        data = generate(seed, n, pattern)
        if i < 2:
            first = generate(seed + 100, n // 2, 1)
            data = {name: np.concatenate((values[:n // 2], first[name]))
                    for name, values in data.items()}
        generated.append(data)

    tracker = fit_tracker(generated[0])
    # The feature builder receives no future-payment or outcome fields.
    observed = [{k: v for k, v in group.items() if k not in ("pay", "targets")}
                for group in generated]
    prepared = [features(group, tracker, 800 + i) for i, group in enumerate(observed)]
    y = [torch.from_numpy(group["targets"]).float() for group in generated]
    x, flow = zip(*prepared)
    normalized = [(item - x[0].mean(0)) / x[0].std(0).clamp_min(1.0) for item in x]
    ridge = fitted_ridge(normalized[0], y[0])
    arms = {"tracker": tuple(s.logit(eps=0.01) for s in flow[1:]),
            "interaction_ridge": tuple(ridge(a) for a in normalized[1:])}
    for seed in SEEDS:
        torch.manual_seed(seed)
        model = nn.Sequential(nn.Linear(x[0].shape[1], 32), nn.SiLU(),
                              nn.Linear(32, 32), nn.SiLU(), nn.Linear(32, 1))
        optimizer = torch.optim.AdamW(model.parameters(), lr=0.002)
        for _ in range(25):
            for ids in torch.randperm(len(x[0])).split(128):
                loss = nn.functional.binary_cross_entropy_with_logits(
                    model(normalized[0][ids]).flatten(), y[0][ids])
                if not loss.isfinite():
                    raise ValueError("nonfinite loss")
                optimizer.zero_grad()
                loss.backward()
                optimizer.step()
        with torch.inference_mode():
            arms[f"neural_{seed}"] = tuple(model(a).flatten() for a in normalized[1:])
        del model, optimizer

    probabilities = {name: calibrate(values[0], y[1], values[1:]) for name, values in arms.items()}
    probes = ("ordinary", "correlated_shock", "persistent_distress")
    metrics = {name: {regime: measurements(p, t) for regime, p, t in zip(probes, values, y[2:], strict=True)}
               for name, values in probabilities.items()}
    draws = torch.randint(768, (3, 5000, 768), generator=torch.Generator().manual_seed(71))
    comparisons = {}
    for seed in SEEDS:
        name = f"neural_{seed}"
        comparisons[name] = {}
        for control in ("tracker", "interaction_ridge"):
            differences = torch.stack([(c - t).square() - (n - t).square()
                                       for c, n, t in zip(probabilities[control], probabilities[name], y[2:])])
            lower = torch.gather(differences[:, None].expand(-1, 5000, -1), 2, draws).mean(
                dim=(0, 2)).quantile(0.05 / 6).item()
            protected = all(metrics[name][r][k] <= metrics[control][r][k] + 0.025
                            for r in probes for k in ("miss_rate", "false_alarm_rate", "ece"))
            comparisons[name][control] = {"brier_improvement": differences.mean().item(),
                                           "lower_bound": lower, "protected": protected,
                                           "pass": lower > 0.005 and protected}
    result = {"metrics": metrics, "comparisons": comparisons, "dataset": datasets,
              "neural_parameters": x[0].shape[1] * 32 + 32 + 32 * 32 + 32 + 33,
              "advances": all(v["pass"] for group in comparisons.values() for v in group.values()),
              "wall_seconds": time.perf_counter() - start,
              "peak_rss_kib_linux": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
              "torch": torch.__version__}
    args.output.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
