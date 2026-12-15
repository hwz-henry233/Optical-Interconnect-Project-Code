import json, sys
import pandas as pd, numpy as np
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle, FancyArrowPatch
import os
W = os.environ.get("WORK", "../../work") + "/experiments/"
OUT = os.environ.get("OUT", "../figures/")
plt.rcParams.update({"font.family": ["Arial", "Liberation Sans", "DejaVu Sans"], "pdf.fonttype": 42, "font.size": 13, "axes.spines.top": False,
    "axes.spines.right": False, "axes.edgecolor": "#888888", "axes.labelcolor": "#2D2D2D",
    "xtick.color": "#555555", "ytick.color": "#555555", "axes.titlesize": 13, "savefig.dpi": 220})
EL, FIX, ISO, PH, GR, GREY, INK = "#2378DF", "#00A884", "#D99A00", "#6A4FE0", "#F07230", "#8C8C8C", "#2D2D2D"
def save(fig, name):
    fig.savefig(OUT + name + ".pdf", bbox_inches="tight", pad_inches=0.03); plt.close(fig)

# ---------- motivation: exposed communication vs GPU speed
fig, ax = plt.subplots(figsize=(5.6, 3.6))
x = np.arange(3); w = 0.36
ec = pd.read_csv(W + "04_decision_map/results/exposed_communication.csv"); ec = ec[ec.m == 16].sort_values("s")
el = list(ec.electrical_exposed_pct_of_iteration); st = list(ec.static_optical_exposed_pct_of_iteration)
b1 = ax.bar(x - w/2 - .01, el, w, color=EL, label="Electrical 800G switch")
b2 = ax.bar(x + w/2 + .01, st, w, color=FIX, label="Fixed optical wiring (fixed fiber)")
for bars in (b1, b2):
    for r in bars: ax.text(r.get_x() + r.get_width()/2, r.get_height() + .4, f"{r.get_height():.1f}%", ha="center", va="bottom", fontsize=13, color=INK)
ax.set_xticks(x, ["A100-class\n(s = 1)", "H100-class\n(s = 3)", "B200-class\n(s = 8)"])
ax.set_ylabel("Exposed communication\n(% of iteration time)"); ax.set_ylim(0, 25)
ax.grid(axis="y", color="#eeeeee"); ax.set_axisbelow(True)
ax.legend(frameon=False, loc="upper left", fontsize=12)
save(fig, "motivation")

# ---------- main comparison: B200-class ring, PP=4
sw = pd.read_csv(W + "06_steady_state_controllers/results/steady_winners.csv")
d = sw[(sw.workload == "base") & (sw.algorithm == "ring") & (sw.s == 8)].sort_values("tau_us")
taus = d.tau_us.values; e = d.electrical_ms.values
fig, ax = plt.subplots(figsize=(6.0, 3.7))
xs = np.arange(len(taus))
bands = [(-.5, 1.5, GR, "Greedy sharing\nwins"), (1.5, 5.5, PH, "Phase-planned\nsharing wins"), (5.5, 6.5, FIX, "Fixed\nfiber")]
for a, b, c, t in bands:
    ax.axvspan(a, b, color=c, alpha=.09, lw=0)
    ax.text((a + b)/2, 21.3, t, ha="center", va="top", fontsize=11.5, color=c, fontweight="bold")
ax.axhline(0, color=EL, lw=2.2); ax.text(6.45, -.9, "Electrical 800G", color=EL, ha="right", va="top", fontsize=12)
for col, c, lab, ls, mk in [("isolation_ms", FIX, "Fixed fiber (isolated PP)", "--", "s"), ("phase_ms", PH, "Phase-planned sharing", "-", "D"), ("greedy_ms", GR, "Greedy sharing", "-", "o")]:
    y = (d[col].values / e - 1) * 100
    ax.plot(xs, y, color=c, lw=2.2, ls=ls, marker=mk, ms=6.5, mec="white", mew=1.2, label=lab)
ax.set_xticks(xs, ["10 µs", "100 µs", "1 ms", "3 ms", "10 ms", "30 ms", "100 ms"])
ax.set_xlim(-.5, 6.5); ax.set_ylim(-3, 22)
ax.set_xlabel("Optical switching time τ"); ax.set_ylabel("Steady-state slowdown\nvs electrical (%)")
ax.grid(axis="y", color="#eeeeee"); ax.set_axisbelow(True)
ax.legend(frameon=False, loc="upper center", bbox_to_anchor=(.5, -.22), ncol=3, fontsize=10.5, handlelength=1.6, columnspacing=1)
save(fig, "main_comparison")

# ---------- decision map PP=4 1F1B
base = sw[sw.workload == "base"]
rows = [("ring", 8), ("ring", 3), ("ring", 1), ("halving_doubling", 8), ("halving_doubling", 3), ("halving_doubling", 1)]
gname = {8: "B200", 3: "H100", 1: "A100"}; aname = {"ring": "ring", "halving_doubling": "HD"}
tl = [10, 100, 1000, 3000, 10000, 30000, 100000]
cmap = {"greedy": GR, "phase": PH, "isolation": FIX}
fig, ax = plt.subplots(figsize=(6.2, 3.6))
for i, (alg, s) in enumerate(rows):
    for j, t in enumerate(tl):
        r = base[(base.algorithm == alg) & (base.s == s) & (base.tau_us == t)].iloc[0]
        ax.add_patch(Rectangle((j, i), 1, 1, color=cmap[r.winner], ec="white", lw=1.5))
        v = r.best_optical_slowdown_pct
        ax.text(j + .5, i + .5, f"{'+' if v > 0.5 else ''}{max(v,0):.0f}%", ha="center", va="center", fontsize=11.5, color="white" if r.winner != "isolation" else INK)
ax.set_xlim(0, 7); ax.set_ylim(6, 0)
ax.set_xticks(np.arange(7) + .5, ["10µs", "100µs", "1ms", "3ms", "10ms", "30ms", "100ms"], fontsize=11.5)
ax.set_yticks(np.arange(6) + .5, [f"{gname[s]}-class, {aname[a]}" for a, s in rows], fontsize=11.5)
ax.tick_params(length=0); [sp.set_visible(False) for sp in ax.spines.values()]
ax.set_xlabel("Optical switching time τ")
h = [Rectangle((0, 0), 1, 1, color=c) for c in (GR, PH, FIX)]
ax.legend(h, ["Greedy sharing", "Phase-planned sharing", "Fixed fiber (isolated PP)"], ncol=3, frameon=False, loc="upper center", bbox_to_anchor=(.42, -.2), fontsize=11, handlelength=1, columnspacing=1)
save(fig, "decision_map")

# ---------- window model scatter
pw = pd.read_csv(W + "06_steady_state_controllers/results/phase_window_model.csv")
fig, ax = plt.subplots(figsize=(4.8, 3.7))
for s, c, n in [(8, EL, "B200-class"), (3, GR, "H100-class"), (1, FIX, "A100-class")]:
    q = pw[pw.s == s]; ax.scatter(q.predicted_penalty_ms, q.simulated_penalty_ms, s=28, color=c, ec="white", lw=.6, label=n, zorder=3)
ax.plot([0, 150], [0, 150], ls="--", color=GREY, lw=1.2)
ax.set_xlabel("Predicted penalty (ms)\nmax(0, τ−W_up) + max(0, τ−W_down)"); ax.set_ylabel("Simulated penalty (ms)")
ax.set_xlim(-3, 150); ax.set_ylim(-3, 150); ax.grid(color="#eeeeee"); ax.set_axisbelow(True)
ax.legend(frameon=False, loc="upper left", fontsize=11.5)
agree = (pw.predicted_phase_beats_isolation == pw.simulated_phase_beats_isolation).sum()
ax.text(148, 8, f"Winner predicted\nin {agree}/{len(pw)} cases", ha="right", fontsize=12, color=INK, fontweight="bold")
save(fig, "window_scatter")

# ---------- energy break-even
fig, ax = plt.subplots(figsize=(5.9, 3.7))
xx = np.linspace(0, 20, 50); pn = 1787.5
be = pd.read_csv(W + "06_steady_state_controllers/results/energy_breakeven_by_fabric.csv")
assert abs(be.iloc[4].p_net_el_w-49.1)<1e-6 and abs(be.iloc[4].p_net_opt_w-19.3)<1e-6 and abs(be.iloc[2].p_net_el_w-258.4)<1e-6
for pel, popt, lab, c in [(49.1, 19.3, "vs 1-tier switch (49 W/GPU), our 32-GPU pod", FIX), (115.4, 18.5, "vs 2-tier rail Clos (115 W/GPU), 1–2k GPUs", ISO), (258.4, 16.8, "vs 3-tier rail fabric (258 W/GPU), Opus", EL)]:
    y = ((1 + xx/100) * (pn + popt) / (pn + pel) - 1) * 100
    ax.plot(xx, y, color=c, lw=2.2, label=lab)
    xs_ = (pel - popt) / (pn + popt) * 100
    ax.plot([xs_], [0], "o", color=c, ms=8, mec="white", mew=1.5, zorder=4)
    ax.annotate(f"x* = {xs_:.1f}%", (xs_, 0), xytext=(.25, 4.6) if xs_ < 2 else (xs_ + .3, -2.9), ha="left", fontsize=11.5, color=c, fontweight="bold")
ax.axhline(0, color=GREY, lw=1)
ax.set_xlabel("Iteration slowdown of the optical fabric (%)"); ax.set_ylabel("Energy per iteration\nvs electrical (%)")
ax.set_xlim(0, 20); ax.set_ylim(-14, 18); ax.grid(axis="y", color="#eeeeee"); ax.set_axisbelow(True)
ax.legend(frameon=False, loc="upper center", bbox_to_anchor=(.42, -.2), fontsize=10.5)
save(fig, "energy_breakeven")

# ---------- radix requirement
fig, ax = plt.subplots(figsize=(5.6, 3.7))
N = np.array([256, 512, 1024, 2048, 4096, 8192])
ax.plot(N, N/8, color=GR, lw=2.4, marker="o", mec="white", label="Shared lanes: whole rail, N/8")
ax.plot(N, N/64, color=ISO, lw=2.4, marker="o", mec="white", label="Isolated PP, GPT-3 175B: DP group, N/64")
ax.plot(N, N/256, color=ISO, lw=2.0, ls=":", marker="o", mec="white", label="Isolated PP, Megatron-1T: N/256")
for r, lab in [(32, "SiPh 32 ports, 10 µs"), (136, "MEMS 136 ports, 10 ms"), (384, "MEMS 384 ports, 50 ms")]:
    ax.axhline(r, color=GREY, lw=1, ls="--")
    if r == 32: ax.text(370, r * .88, lab, fontsize=11, color="#555555", va="top")
    else: ax.text(262, r * 1.1, lab, fontsize=11, color="#555555")
ax.set_xscale("log", base=2); ax.set_yscale("log", base=2)
ax.set_xticks(N, [f"{n:,}" for n in N]); ax.set_yticks([1, 4, 16, 64, 256, 1024], ["1", "4", "16", "64", "256", "1024"])
ax.set_xlabel("GPUs in the cluster (N)"); ax.set_ylabel("Ports needed per\nswitch plane")
ax.legend(frameon=False, loc="upper center", bbox_to_anchor=(.45, -.22), ncol=1, fontsize=10.5)
ax.set_ylim(.8, 1500)
save(fig, "radix")

# ---------- scale slowdown, H100-class
sc = pd.read_csv(W + "07_scale_and_models/results/scale_feasible_best.csv")
q = sc[(sc.model.str.startswith("gpt3")) & (sc.algorithm == "halving_doubling") & (sc.s == 3) & (sc.feasible)]
fig, ax = plt.subplots(figsize=(6.0, 3.7))
spec = [("electrical at optical power", GREY, ":", "x", "Electrical at the optical power (~18.5 W/GPU)"),
        ("fixed fibre", FIX, "--", "s", "Fixed fiber"), ("shared, phase-planned", PH, "-", "D", "Shared, phase-planned"),
        ("isolated PP + switched DP", ISO, "-", "o", "Isolated PP + switched DP")]
for fam, c, ls, mk, lab in spec:
    r = q[q.family == fam].sort_values("N")
    ax.plot(r.N, r.slowdown_vs_electrical_pct, color=c, ls=ls, marker=mk, lw=2.4 if fam.startswith("iso") else 1.8, ms=7, mec="white", label=lab)
iso = q[q.family == "isolated PP + switched DP"].sort_values("N")
lo, hi = iso[iso.N.isin([1024, 2048])].slowdown_vs_electrical_pct.agg(["min", "max"])
ax.annotate(f"+{lo:.1f} to +{hi:.1f}% at 1,024–2,048\non 32-port 10 µs SiPh", (2048, hi), xytext=(1400, -1.6), ha="center", va="top", fontsize=10.5, color="#8a6300", arrowprops=dict(arrowstyle="-", color="#8a6300", lw=.8))
ax.annotate("DP group > 32:\n10 ms MEMS", (4096, 4.95), xytext=(5800, 2.0), ha="center", va="top", fontsize=10.5, color="#8a6300", arrowprops=dict(arrowstyle="-", color="#8a6300", lw=.8))
ax.axhline(0, color=EL, lw=2); ax.text(262, -.35, "Electrical 800G rail Clos", color=EL, ha="left", va="top", fontsize=11)
ax.set_xscale("log", base=2); ax.set_xticks(N, [f"{n:,}" for n in N]); ax.minorticks_off()
ax.set_ylim(-4.5, 14.5); ax.set_xlabel("GPUs (GPT-3 175B, H100-class, strong scaling)"); ax.set_ylabel("Slowdown vs electrical (%)")
ax.grid(axis="y", color="#eeeeee"); ax.set_axisbelow(True)
ax.legend(frameon=False, loc="upper center", bbox_to_anchor=(.45, -.2), ncol=2, fontsize=10, columnspacing=1)
save(fig, "scale")

# ---------- MoE
mo = pd.read_csv(W + "08_moe/results/moe_summary.csv")
order = [("shared_k0_preempt", 1, "Greedy circuits, τ = 1 µs", GR), ("shared_k0_preempt", 10, "Greedy circuits, τ = 10 µs", GR),
         ("isolated_k1", 10, "Isolated PP + on-demand, 10 µs", ISO), ("shared_k0_preempt", 100, "Greedy circuits, τ = 100 µs", GR),
         ("phase_q1", 10000, "Phase-planned, 10 ms MEMS (relay)", PH), ("static_k1", 0, "Fixed hypercube wiring (relay)", FIX)]
fig, ax = plt.subplots(figsize=(6.2, 3.7))
yy = np.arange(len(order))[::-1]
for k, (dsg, t, lab, c) in enumerate(order):
    for s, off, alpha in [(3, .19, .55), (8, -.19, 1)]:
        v = mo[(mo.s == s) & (mo.design == dsg) & (mo.tau_us == t)].slowdown_vs_electrical_pct.iloc[0]
        ax.barh(yy[k] + off, v, .36, color=c, alpha=alpha)
        ax.text(v + .8, yy[k] + off, f"+{v:.0f}%", va="center", fontsize=10.5, color=INK)
ax.set_yticks(yy, [o[2] for o in order], fontsize=11)
ax.set_xlabel("Slowdown vs electrical packet switch (%)"); ax.set_xlim(0, 70)
ax.grid(axis="x", color="#eeeeee"); ax.set_axisbelow(True)
from matplotlib.patches import Patch
ax.legend([Patch(color=GREY, alpha=.55), Patch(color=GREY)], ["H100-class (upper bar)", "B200-class (lower bar)"], frameon=False, loc="upper right", fontsize=10.5)
save(fig, "moe")
print("charts ok")

# ---------- full decision map: three pipeline schedules side by side (paper Fig., Section 4.3)
wl = [("base", "PP = 4, 1F1B"), ("pp8", "PP = 8, 1F1B"), ("interleaved", "PP = 4, interleaved 1F1B")]
fig, axs = plt.subplots(1, 3, figsize=(15.5, 3.9), sharey=True)
for ax, (w_, title) in zip(axs, wl):
    sub = sw[sw.workload == w_]
    for i, (alg, s) in enumerate(rows):
        for j, t in enumerate(tl):
            r = sub[(sub.algorithm == alg) & (sub.s == s) & (sub.tau_us == t)].iloc[0]
            ax.add_patch(Rectangle((j, i), 1, 1, color=cmap[r.winner], ec="white", lw=1.5))
            v = r.best_optical_slowdown_pct
            ax.text(j + .5, i + .5, f"{'+' if v > 0.5 else ''}{max(v,0):.0f}%", ha="center", va="center", fontsize=11.5, color="white" if r.winner != "isolation" else INK)
    ax.set_xlim(0, 7); ax.set_ylim(6, 0); ax.set_title(title, fontsize=13, color=INK)
    ax.set_xticks(np.arange(7) + .5, ["10µs", "100µs", "1ms", "3ms", "10ms", "30ms", "100ms"], fontsize=11)
    ax.tick_params(length=0); [sp.set_visible(False) for sp in ax.spines.values()]
axs[0].set_yticks(np.arange(6) + .5, [f"{gname[s]}-class, {aname[a]}" for a, s in rows], fontsize=11.5)
axs[1].set_xlabel("Optical switching time τ")
axs[1].legend(h, ["Greedy sharing", "Phase-planned sharing", "Fixed fiber (isolated PP)"], ncol=3, frameon=False, loc="upper center", bbox_to_anchor=(.5, -.2), fontsize=12, handlelength=1, columnspacing=1.2)
fig.subplots_adjust(wspace=0.06)
save(fig, "decision_map_all")
print("decision_map_all ok")
