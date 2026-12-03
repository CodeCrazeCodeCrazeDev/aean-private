"""DCA-01 margin-calibration analysis (Tasks 3-6). Diagnostic only."""
import sys, json
sys.path.insert(0, ".")
import math

def ranks(xs):
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    r = [0.0] * len(xs)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        for k in range(i, j + 1):
            r[order[k]] = (i + j) / 2.0
        i = j + 1
    return r

def spearman(x, y):
    if len(x) < 4: return float("nan")
    rx, ry = ranks(x), ranks(y)
    mx, my = sum(rx) / len(rx), sum(ry) / len(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = math.sqrt(sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry))
    return num / den if den else float("nan")

def mean(xs): return sum(xs) / len(xs) if xs else float("nan")
def ci(xs):
    if len(xs) < 2: return (float("nan"), float("nan"))
    m = mean(xs); sd = math.sqrt(sum((v - m) ** 2 for v in xs) / (len(xs) - 1))
    return (round(m - 1.96 * sd / math.sqrt(len(xs)), 3), round(m + 1.96 * sd / math.sqrt(len(xs)), 3))

def main():
    d = json.load(open("data/dca01_margin_calibration.json"))
    rows = []
    for st in d["states"]:
        o = st["outcomes"]
        if not o.get("rules") or not o.get("neural32") or not o.get("neural16") or not o.get("ridge"):
            continue
        r = {"regime": st["regime"], "seed": st["seed"], "cash": st["cash"]}
        for ns in (16, 32):
            k = f"ns{ns}"
            r[f"m{ns}"] = st[k]["margin"]; r[f"vm{ns}"] = st[k]["visit_margin"]
            r[f"v{ns}"] = st[k]["value"]; r[f"u{ns}"] = st[k]["uncertainty"]
            r[f"cov{ns}"] = st[k]["coverage"]; r[f"st{ns}"] = st[k]["status"]
            r[f"lat{ns}"] = st[k]["lat"]
            r[f"d{ns}_rules"] = round(o[f"neural{ns}"]["return"] - o["rules"]["return"], 4)
            r[f"d{ns}_ridge"] = round(o[f"neural{ns}"]["return"] - o["ridge"]["return"], 4)
            r[f"ds{ns}_rules"] = int(o[f"neural{ns}"]["survived"]) - int(o["rules"]["survived"])
        r["ret_rules"] = o["rules"]["return"]; r["ret_ridge"] = o["ridge"]["return"]
        r["ret_n32"] = o["neural32"]["return"]
        rows.append(r)
    cal = [r for r in rows if r["seed"] % 2 == 0]
    ho = [r for r in rows if r["seed"] % 2 == 1]
    out = {"n_states": len(rows), "n_cal": len(cal), "n_ho": len(ho)}

    # --- Task 3: predictor correlations with realized delta (ns32 vs rules)
    preds = [("margin32", "m32"), ("visit_margin32", "vm32"), ("value32", "v32"),
             ("uncertainty32", "u32"), ("coverage32", "cov32")]
    out["correlations_vs_rules"] = {}
    for name, k in preds:
        out["correlations_vs_rules"][name] = {
            "cal": round(spearman([r[k] for r in cal], [r["d32_rules"] for r in cal]), 3),
            "heldout": round(spearman([r[k] for r in ho], [r["d32_rules"] for r in ho]), 3)}
    # vs ridge
    out["correlations_vs_ridge"] = {}
    for name, k in preds:
        out["correlations_vs_ridge"][name] = {
            "cal": round(spearman([r[k] for r in cal], [r["d32_ridge"] for r in cal]), 3),
            "heldout": round(spearman([r[k] for r in ho], [r["d32_ridge"] for r in ho]), 3)}

    # --- Task 4: unconditional fallback-relative advantage
    for ns in (16, 32):
        dd = [r[f"d{ns}_rules"] for r in rows]
        dr = [r[f"d{ns}_ridge"] for r in rows]
        out[f"unconditional_ns{ns}"] = {
            "mean_delta_vs_rules": round(mean(dd), 4), "ci_vs_rules": ci(dd),
            "mean_delta_vs_ridge": round(mean(dr), 4), "ci_vs_ridge": ci(dr),
            "harmful_rate_vs_rules": round(mean([1 if x < -0.5 else 0 for x in dd]), 3),
            "beneficial_rate_vs_rules": round(mean([1 if x > 0.5 else 0 for x in dd]), 3),
            "mean_latency": round(mean([r[f"lat{ns}"] for r in rows]), 3)}

    # --- Task 5: gate comparison at ns32, delta vs rules
    def eval_gate(rows_sel, accept):
        acc = [r for r in rows_sel if accept(r)]
        dd = [r["d32_rules"] for r in acc]
        dr = [r["d32_ridge"] for r in acc]
        return {"n": len(acc), "rate": round(len(acc) / max(1, len(rows_sel)), 3),
                "mean_d_rules": round(mean(dd), 4), "ci_rules": ci(dd),
                "mean_d_ridge": round(mean(dr), 4),
                "harmful": round(mean([1 if x < -0.5 else 0 for x in dd]), 3) if dd else None,
                "beneficial": round(mean([1 if x > 0.5 else 0 for x in dd]), 3) if dd else None}
    gates = {
        "A_contract": lambda r: r["st32"] == "qualified",
        "B_margin_only": lambda r: r["m32"] > 0.02,
        "accept_all": lambda r: True,
    }
    out["gate_comparison_cal"] = {g: eval_gate(cal, f) for g, f in gates.items()}
    out["gate_comparison_heldout"] = {g: eval_gate(ho, f) for g, f in gates.items()}

    # --- calibrated threshold: pick on cal, apply on heldout
    best_t, best_v = 0.0, -1e18
    for t in [x * 0.005 for x in range(0, 21)]:
        acc = [r for r in cal if r["m32"] > t]
        if len(acc) >= 4:
            v = mean([r["d32_rules"] for r in acc])
            if v > best_v: best_v, best_t = v, t
    out["calibrated_threshold"] = {"t": best_t, "cal_mean_delta": round(best_v, 4),
        "heldout": eval_gate(ho, lambda r: r["m32"] > best_t),
        "cal": eval_gate(cal, lambda r: r["m32"] > best_t)}

    # --- stratum breakdown (crisis = low cash)
    for label, sel in (("lowcash", lambda r: r["cash"] < 3.0),
                       ("shifted", lambda r: r["regime"] == "shifted"),
                       ("inD", lambda r: r["regime"] == "inD")):
        sub = [r for r in rows if sel(r)]
        if sub:
            dd = [r["d32_rules"] for r in sub]
            out[f"stratum_{label}"] = {"n": len(sub), "mean_d32_rules": round(mean(dd), 4), "ci": ci(dd)}

    # status distribution
    out["status_dist"] = {}
    for ns in (16, 32):
        from collections import Counter
        out["status_dist"][f"ns{ns}"] = dict(Counter(r[f"st{ns}"] for r in rows))

    json.dump(out, open("data/dca01_margin_analysis.json", "w"), indent=1)
    print(json.dumps(out, indent=1)[:3000])
    print("DONE analysis")

if __name__ == "__main__":
    main()
