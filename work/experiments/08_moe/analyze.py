"""MoE analysis (experiment 08): expert-parallel all-to-all on the optical fabric vs the electrical switch.

Reads results/moe_all.jsonl; writes results/moe_summary.csv and figures/fig13_moe.png.
Energy uses the same rule as experiment 06 (whole node + network, DGX max / 8 per GPU).
"""
import csv, json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = Path(__file__).resolve().parent
RES, FIG = HERE / "results", HERE / "figures"; FIG.mkdir(exist_ok=True)
R = [json.loads(l) for l in (RES / "moe_all.jsonl").read_text().splitlines() if l.strip()]
assert all(r["checks"] == "pass" and r["sent"] == r["received"] for r in R)
IDX = {(r["design"], r["s"], r["tau_us"]): r for r in R}
NODE = {1: 6500 / 8, 3: 10200 / 8, 8: 14300 / 8}
NET = {"electrical": 1572 / 32, "static_k1": 512 / 32, "phase_q1": 715.3 / 32,            # W per GPU, experiment 05 ledger
       "shared_k0_preempt": 617.8 / 32, "isolated_k1": 591 / 32}                          # SiPh for the fast designs
LABEL = {"electrical": "Electrical 800G switch", "static_k1": "Fixed hypercube wiring (relay), no switch",
         "phase_q1": "Phase-planned sharing, 10 ms MEMS (relay)", "isolated_k1": "Isolated PP + on-demand lanes, 10 µs",
         "shared_k0_preempt": "Shared on-demand lanes (greedy)"}
rows = []
for s in sorted({r["s"] for r in R}):
    ideal, el = IDX.get(("ideal", s, 0)), IDX.get(("electrical", s, 0))
    if not (ideal and el): continue
    for (d, ss, tau), r in sorted(IDX.items()):
        if ss != s or d == "ideal": continue
        e = r["steady_ns"] * (NODE[s] + NET[d]) / (el["steady_ns"] * (NODE[s] + NET["electrical"]))
        rows.append(dict(s=s, design=d, tau_us=tau, routing=r["routing"], steady_ms=round(r["steady_ns"] / 1e6, 1),
                         ideal_ms=round(ideal["steady_ns"] / 1e6, 1),
                         network_share_pct=round(100 * (1 - ideal["steady_ns"] / r["steady_ns"]), 1),
                         slowdown_vs_electrical_pct=round(100 * (r["steady_ns"] / el["steady_ns"] - 1), 1),
                         energy_vs_electrical_pct=round(100 * (e - 1), 1), reconfigs=r["reconfigs"],
                         a2a_mean_us=round(r["a2a_mean_us"], 1)))
with (RES / "moe_summary.csv").open("w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)

plt.rcParams.update({"font.size": 9.5, "axes.spines.top": False, "axes.spines.right": False})
order = [("electrical", 0), ("shared_k0_preempt", 1), ("shared_k0_preempt", 10), ("shared_k0_preempt", 100),
         ("isolated_k1", 10), ("phase_q1", 10000), ("static_k1", 0)]
COL = {"electrical": "#257de0", "shared_k0_preempt": "#f47230", "isolated_k1": "#f2a600", "phase_q1": "#6a4ce2", "static_k1": "#00b894"}
ss = sorted({r["s"] for r in rows}, reverse=True)
fig, axes = plt.subplots(1, len(ss), figsize=(5.6 * len(ss), 4.4), sharey=True, squeeze=False)
for ax, s in zip(axes[0], ss):
    sel = {(r["design"], r["tau_us"]): r for r in rows if r["s"] == s}
    ideal_ms = next(r["ideal_ms"] for r in rows if r["s"] == s)
    names, vals, cols = [], [], []
    for d, tau in order:
        r = sel.get((d, tau))
        if r is None: continue
        lab = LABEL[d] + (f", τ = {tau} µs" if d == "shared_k0_preempt" else "")
        names.append(lab); vals.append(100 * (r["steady_ms"] / ideal_ms - 1)); cols.append(COL[d])
    y = range(len(names))
    ax.barh(list(y), vals, color=cols, height=0.62)
    for yi, v in zip(y, vals): ax.text(v + 1, yi, f"+{v:.0f}%", va="center", fontsize=8.5, color="#191919")
    ax.set_yticks(list(y)); ax.set_yticklabels(names, fontsize=8.5)
    if ax is axes[0][0]: ax.invert_yaxis()   # shared y: invert once
    ax.set_xlabel("Network-induced time (% over a zero-cost network)")
    ax.set_title({1: "A100-class", 3: "H100-class", 8: "B200-class"}[s] + f" (ideal {ideal_ms/1e3:.2f} s)", loc="left", fontsize=10)
    ax.grid(axis="x", color="#eeeeee")
fig.suptitle("MoE (8 experts, top-2, EP = DP = 8): expert all-to-all every layer favours the packet switch",
             x=0.01, ha="left", fontsize=10.5)
fig.tight_layout(rect=(0, 0, 1, 0.93))
for ext in ("png", "pdf"): fig.savefig(FIG / f"fig13_moe.{ext}", dpi=180)
print(len(rows), "rows")
