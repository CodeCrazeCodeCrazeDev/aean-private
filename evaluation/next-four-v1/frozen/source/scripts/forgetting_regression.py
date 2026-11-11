"""Forgetting regression suite (`forgetting-suite-v1`).

Precondition 2 for weight-level continual learning (see
docs/SLEEP_FRAMEWORK_TRANSFER.md): before any weight update can be
reviewed for promotion, it must show no degradation on a frozen task
suite the baseline checkpoint passed. This is the suite.

Design mirrors eval_track's freeze/run split:

  freeze --ckpt <baseline.pt>   Run the battery, record metrics + the
                                checkpoint's sha256 into
                                data/forgetting_suite.json. Refuses to
                                overwrite without --refreeze: the
                                baseline is a fixture, not a moving
                                target.
  run    --ckpt <candidate.pt>  Re-run the identical battery on the
                                candidate; per-task verdict pass/regress
                                plus an overall flag. Does not promote
                                anything -- this is a gate input, not a
                                promotion.
  verify --ckpt <pt>            Check a checkpoint is byte-identical to
                                the frozen baseline (integrity, not
                                capability).

Battery (fixed seeds, fixed env configs, CPU-cheap):
  - forecast_mean_miss.<cfg>    1-step argmax bin miss over a frozen
                                transition corpus per economy config
                                (aggregate / tom / citizens). Lower is
                                better; tolerance --tol-mean.
  - forecast_field_max.<cfg>    worst per-field miss DELTA vs baseline:
                                localized forgetting hides inside a flat
                                mean. Tolerance --tol-field.
  - gap_vs_persist.<cfg>        neural mean miss minus persistence miss
                                on identical pairs. The current neural
                                checkpoint is already worse than
                                persistence `[MEASURED]` -- so the gate
                                is that the gap must not WIDEN beyond
                                the frozen gap + --tol-mean, not that it
                                must close.
  - logit_drift (informational) max |delta wm_logits| on a fixed probe
                                batch. Not gated: a legitimately better
                                model SHOULD move its logits. Records
                                "did anything change".

Corpus is deterministic: collect_pairs(seed=SEED_BASE+i) is seeded
end-to-end, so every run sees identical histories. All outputs carry
basis="simulated" -- this measures the model inside the synthetic
economy, never the world.
"""

import argparse
import hashlib
import json
import os
import sys
import time

import numpy as np
import torch

PROTOCOL = "forgetting-suite-v1"
DEFAULT_SUITE = os.path.join("data", "forgetting_suite.json")

# protocol constants -- do not tune against results; bump PROTOCOL for
# any variant
SEED_BASE = 9100
EPISODES_PER_CFG = 3
HORIZON = 10
TOL_MEAN = 0.05
TOL_FIELD = 0.15


def _configs():
    from env.economy import EconomyConfig
    return {"aggregate": EconomyConfig(),
            "tom": EconomyConfig(tom_competitors=2),
            "citizens": EconomyConfig(citizen_population=64)}


def _sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _battery(model, episodes: int, horizon: int) -> dict:
    """Neural + persistence 1-step miss on identical frozen corpora."""
    from env.economy import with_action
    from training.wm_pretrain import collect_pairs
    out = {"configs": {}, "probe_logits": None}
    for i, (name, cfg) in enumerate(_configs().items()):
        pairs = collect_pairs(episodes, seed=SEED_BASE + i,
                              horizon=horizon, cfg=cfg)
        cur, nxt, pred = [], [], []
        with torch.no_grad():
            for j in range(0, len(pairs), 64):
                ch = pairs[j:j + 64]
                inp = torch.cat([with_action(c[0], c[1], c[2])
                                 for c in ch])
                logits = model(inp)["wm_logits"]
                if out["probe_logits"] is None:
                    out["probe_logits"] = logits[0].numpy().tolist()
                pred.append(logits.argmax(-1).numpy())
        pred = np.concatenate(pred)
        for _, _, _, _, _, n in pairs:
            nxt.append(n[0].numpy())
        for c, _, _, _, _, _ in pairs:
            cur.append(c[0].numpy())
        nxt = np.stack(nxt)
        cur = np.stack(cur)
        # de-offset bins: field f occupies [f*B, (f+1)*B)
        from env.economy import BINS_PER_FIELD, N_STATE_FIELDS
        offs = np.arange(N_STATE_FIELDS) * BINS_PER_FIELD
        nxt_bins = nxt - offs
        cur_bins = cur - offs
        # wm_logits argmax is already a LOCAL bin id per field
        pred_bins = pred[:, :N_STATE_FIELDS]
        neural_miss = (pred_bins != nxt_bins).mean(0)
        persist_miss = (cur_bins != nxt_bins).mean(0)
        out["configs"][name] = {
            "n_pairs": len(pairs),
            "neural_field_miss": neural_miss.tolist(),
            "neural_mean_miss": float(neural_miss.mean()),
            "persist_mean_miss": float(persist_miss.mean()),
            "gap_vs_persist": float(neural_miss.mean()
                                    - persist_miss.mean())}
    return out


def _freeze(args) -> dict:
    if os.path.exists(args.suite) and not args.refreeze:
        raise SystemExit(
            f"{args.suite} exists -- the frozen baseline is a fixture. "
            "Pass --refreeze only when intentionally replacing it.")
    model, meta = _load(args.ckpt)
    ep = 1 if args.smoke else EPISODES_PER_CFG
    hz = 3 if args.smoke else HORIZON
    b = _battery(model, ep, hz)
    tasks, fields = {}, {}
    for name, c in b["configs"].items():
        tasks[f"forecast_mean_miss.{name}"] = {
            "metric": round(c["neural_mean_miss"], 6),
            "direction": "lower", "tol": args.tol_mean}
        tasks[f"gap_vs_persist.{name}"] = {
            "metric": round(c["gap_vs_persist"], 6),
            "direction": "lower", "tol": args.tol_mean}
        fields[name] = [round(x, 6) for x in c["neural_field_miss"]]
    suite = {
        "protocol": PROTOCOL, "frozen_at": time.time(),
        "ckpt": args.ckpt, "ckpt_sha256": _sha256(args.ckpt),
        "battery": {"episodes_per_cfg": ep, "horizon": hz,
                    "seed_base": SEED_BASE,
                    "configs": list(_configs())},
        "tasks": tasks,
        "field_miss": fields,
        "probe_logits": b["probe_logits"],
        "basis": "simulated", "ground_truth": False,
        "note": "synthetic-economy metrics -- a forgetting gate, not "
                "a measure of real-world capability"}
    os.makedirs(os.path.dirname(os.path.abspath(args.suite)),
                exist_ok=True)
    with open(args.suite, "x" if not args.refreeze else "w",
              encoding="utf-8") as f:
        json.dump(suite, f, indent=2)
    return suite


def _load(ckpt: str):
    from training.pipeline import load_any_checkpoint
    model, meta = load_any_checkpoint(ckpt)
    model.eval()
    return model, meta


def _run(args) -> dict:
    with open(args.suite, encoding="utf-8") as f:
        suite = json.load(f)
    if suite.get("protocol") != PROTOCOL:
        raise SystemExit(f"suite protocol {suite.get('protocol')} "
                         f"!= {PROTOCOL} -- refreeze or match versions")
    model, _ = _load(args.ckpt)
    b = _battery(model, suite["battery"]["episodes_per_cfg"],
                 suite["battery"]["horizon"])
    verdicts, regress = {}, []
    for name, c in b["configs"].items():
        for task, cand in (
                (f"forecast_mean_miss.{name}", c["neural_mean_miss"]),
                (f"gap_vs_persist.{name}", c["gap_vs_persist"])):
            base = suite["tasks"][task]
            delta = cand - base["metric"]
            ok = delta <= base["tol"]
            verdicts[task] = {"baseline": base["metric"],
                              "candidate": round(cand, 6),
                              "delta": round(delta, 6),
                              "tol": base["tol"], "ok": ok}
            if not ok:
                regress.append(task)
        base_fields = suite["field_miss"][name]
        cand_fields = c["neural_field_miss"]
        deltas = [cf - bf for cf, bf in zip(cand_fields, base_fields)]
        worst = max(deltas)
        task = f"forecast_field_max.{name}"
        verdicts[task] = {"baseline_max_field": round(max(base_fields), 6),
                          "worst_field_delta": round(worst, 6),
                          "tol": args.tol_field,
                          "ok": worst <= args.tol_field}
        if worst > args.tol_field:
            regress.append(task)
    probe_d = None
    if suite.get("probe_logits") is not None and b["probe_logits"]:
        probe_d = float(np.abs(np.array(suite["probe_logits"])
                               - np.array(b["probe_logits"])).max())
    ident = (_sha256(args.ckpt) == suite["ckpt_sha256"])
    return {"protocol": PROTOCOL, "candidate": args.ckpt,
            "candidate_sha256": _sha256(args.ckpt),
            "identical_to_baseline": ident,
            "verdicts": verdicts,
            "regressions": regress,
            "logit_drift_max": None if probe_d is None
            else round(probe_d, 6),
            "regression": bool(regress),
            "verdict": "regress" if regress else "pass",
            "basis": "simulated", "ground_truth": False,
            "note": "gate input only -- a pass does not promote, a "
                    "regress blocks promotion review"}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--suite", default=DEFAULT_SUITE)
    ap.add_argument("--smoke", action="store_true",
                    help="plumbing probe (1 episode, horizon 3)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("freeze")
    p.add_argument("--ckpt", required=True)
    p.add_argument("--refreeze", action="store_true")
    p.add_argument("--tol-mean", type=float, default=TOL_MEAN)
    p = sub.add_parser("run")
    p.add_argument("--ckpt", required=True)
    p.add_argument("--tol-field", type=float, default=TOL_FIELD)
    p = sub.add_parser("verify")
    p.add_argument("--ckpt", required=True)
    args = ap.parse_args(argv)

    if args.cmd == "freeze":
        suite = _freeze(args)
        print(json.dumps({"protocol": PROTOCOL, "frozen": args.suite,
                          "tasks": list(suite["tasks"]),
                          "ckpt_sha256": suite["ckpt_sha256"]}, indent=2))
    elif args.cmd == "verify":
        with open(args.suite, encoding="utf-8") as f:
            suite = json.load(f)
        same = _sha256(args.ckpt) == suite["ckpt_sha256"]
        print(json.dumps({"matches_frozen_baseline": same,
                          "ckpt_sha256": _sha256(args.ckpt),
                          "frozen_sha256": suite["ckpt_sha256"]},
                         indent=2))
        return 0 if same else 1
    else:
        print(json.dumps(_run(args), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
