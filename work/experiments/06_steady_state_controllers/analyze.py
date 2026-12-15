"""Analysis of the steady-state controller sweep (results/steady_all.jsonl).

Families of optical designs (each takes its best member per case):
  isolation   static_k1 / static_k2   PP on fixed fibre, DP circuits fixed: no switch at all
  phase       phase_q1 / phase_q2     Opus-style: switch only at PP<->DP phase boundaries, issued early
  greedy      shared_k0_preempt / shared2_k0_preempt   demand-aware lane stealing with PP priority

Window model for the phase design (non-interleaved 1F1B). A planned switch is hidden if it fits in
the idle window before the lanes are needed:
  W_up   = optimizer step + forward of the first microbatch on stage 0 (DP -> PP, before the next iteration)
  W_down = (pp - 1) backward passes of a microbatch on stage 0 (PP -> DP, during the 1F1B drain)
  predicted penalty(tau) = max(0, tau - W_up) + max(0, tau - W_down)
  phase beats isolation  iff  G = T(static_kq) - T(phase_q, small tau) > penalty(tau)
"""
import csv, json, math
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap
import sys as _sys; from pathlib import Path as _Path
SIM = _Path(__file__).resolve().parents[2] / "sim"; _sys.path.insert(0, str(SIM))  # shared simulator: work/sim

ROOT = Path(__file__).resolve().parent
R = [json.loads(l) for l in (ROOT / "results/steady_all.jsonl").read_text().splitlines()]
STATS = json.loads((SIM / "inputs" / "calculon_gpt3_13b_800G.json").read_text())
T = {(r["workload"], r["algorithm"], r["s"], r["design"], r.get("tau_us")): r["steady_ns"] / 1e6 for r in R}
FIRST = {(r["workload"], r["algorithm"], r["s"], r["design"], r.get("tau_us")): r["first_ns"] / 1e6 for r in R}
TAUS = [10, 100, 1000, 3000, 10000, 30000, 100000]
WLS = ["base", "pp8", "interleaved"]; ALGS = ["ring", "halving_doubling"]; SS = [8, 3, 1]
FAM = {"isolation": ["static_k1", "static_k2"], "phase": ["phase_q1", "phase_q2"],
       "greedy": ["shared_k0_preempt", "shared2_k0_preempt"]}
# Same colour per design as figs 1-6 (decision map, power study): electrical blue, greedy/shared
# orange, static fibre aqua (dashed); phase-planned sharing is new and gets violet (slot 7).
COL = {"isolation": "#00b894", "phase": "#6a4ce2", "greedy": "#f47230", "electrical": "#257de0"}
LS = {"isolation": "--", "phase": "-", "greedy": "-"}
NAME = {"isolation": "Isolated PP (fixed fibre, no switch)", "phase": "Phase-planned sharing (Opus-style)",
        "greedy": "Greedy demand-aware sharing", "electrical": "Electrical 800G switch"}
GPU = {1: "A100-class", 3: "H100-class", 8: "B200-class"}


def fam_best(wl, alg, s, fam, tau):
    vals = [(T[(wl, alg, s, d, None if fam == "isolation" else tau)], d) for d in FAM[fam]]
    return min(vals)


rows = []
for wl in WLS:
    for alg in ALGS:
        for s in SS:
            ideal = T[(wl, alg, s, "ideal", None)]; el = T[(wl, alg, s, "electrical", None)]
            for tau in TAUS:
                best = {f: fam_best(wl, alg, s, f, tau) for f in FAM}
                win = min(best, key=lambda f: best[f][0])
                ranked = sorted(best.values())
                rows.append(dict(workload=wl, algorithm=alg, s=s, gpu=GPU[s], tau_us=tau,
                                 ideal_ms=round(ideal, 2), electrical_ms=round(el, 2),
                                 **{f"{f}_ms": round(best[f][0], 2) for f in FAM},
                                 **{f"{f}_design": best[f][1] for f in FAM},
                                 winner=win, winner_margin_ms=round(ranked[1][0] - ranked[0][0], 2),
                                 best_optical_slowdown_pct=round(100 * (best[win][0] / el - 1), 2),
                                 greedy_first_iteration_ms=round(min(FIRST[(wl, alg, s, d, tau)] for d in FAM["greedy"]), 2)))
OUT = ROOT / "results"; FIG = ROOT / "figures"; FIG.mkdir(exist_ok=True)
with (OUT / "steady_winners.csv").open("w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)

# ---------------------------------------------------------------- window model check (phase design)
def windows(wl, s):
    pp = 8 if wl == "pp8" else 4
    blocks = 40 // pp
    fwd = STATS["block_fw_time"] * 1e3 / s
    bwd = (STATS["block_re_time"] + STATS["block_agrad_time"] + STATS["block_wgrad_time"]) * 1e3 / s
    opt = blocks * STATS["block_optim_time"] * 1e3 / s
    return opt + blocks * fwd, (pp - 1) * blocks * bwd


model = []
for wl in ("base", "pp8"):
    for alg in ALGS:
        for s in SS:
            w_up, w_down = windows(wl, s)
            for q in (1, 2):
                base_t = T[(wl, alg, s, f"phase_q{q}", 10)]
                iso = T[(wl, alg, s, f"static_k{q}", None)]
                for tau in TAUS:
                    t = tau / 1e3
                    pred = max(0, t - w_up) + max(0, t - w_down)
                    sim = T[(wl, alg, s, f"phase_q{q}", tau)] - base_t
                    model.append(dict(workload=wl, algorithm=alg, s=s, q=q, tau_ms=t, w_up_ms=round(w_up, 2),
                                      w_down_ms=round(w_down, 2), predicted_penalty_ms=round(pred, 2),
                                      simulated_penalty_ms=round(sim, 2), gain_vs_isolation_ms=round(iso - base_t, 2),
                                      predicted_phase_beats_isolation=pred < iso - base_t,
                                      simulated_phase_beats_isolation=T[(wl, alg, s, f"phase_q{q}", tau)] < iso))
with (OUT / "phase_window_model.csv").open("w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(model[0])); w.writeheader(); w.writerows(model)
agree = sum(m["predicted_phase_beats_isolation"] == m["simulated_phase_beats_isolation"] for m in model)
big = [m for m in model if m["predicted_penalty_ms"] > 5 or m["simulated_penalty_ms"] > 5]
err = [abs(m["predicted_penalty_ms"] - m["simulated_penalty_ms"]) / max(m["simulated_penalty_ms"], 1e-9) for m in big]
hidden = [m for m in model if m["predicted_penalty_ms"] == 0]
summary = dict(cases=len(rows), winner_counts={f: sum(r["winner"] == f for r in rows) for f in FAM},
               window_model=dict(cases=len(model), verdict_agreement=agree,
                                 hidden_cases=len(hidden),
                                 hidden_max_sim_penalty_ms=max(m["simulated_penalty_ms"] for m in hidden),
                                 exposed_cases=len(big), median_rel_error=sorted(err)[len(err) // 2] if err else None,
                                 max_rel_error=max(err) if err else None))

# where greedy is worse than plain fibre, and how much the one-iteration view hid
worse = [r for r in rows if r["greedy_ms"] > r["isolation_ms"]]
summary["greedy_worse_than_isolation"] = dict(cases=len(worse), taus=sorted({r["tau_us"] for r in worse}),
                                              max_excess_ms=max(r["greedy_ms"] - r["isolation_ms"] for r in worse))
hid = [r["greedy_ms"] - r["greedy_first_iteration_ms"] for r in rows]
summary["steady_minus_first_iteration_greedy_ms"] = dict(max=max(hid), min=min(hid))
(OUT / "steady_summary.json").write_text(json.dumps(summary, indent=1))
print(json.dumps(summary, indent=1))

# ---------------------------------------------------------------- fig 8: exposed communication vs tau
plt.rcParams.update({"font.size": 9.5, "axes.spines.top": False, "axes.spines.right": False})
for wl in WLS:
    fig, axes = plt.subplots(2, 3, figsize=(11.5, 6.4), sharex=True)
    for i, alg in enumerate(ALGS):
        for j, s in enumerate(SS):
            ax = axes[i][j]; ideal = T[(wl, alg, s, "ideal", None)]
            ax.axhline(T[(wl, alg, s, "electrical", None)] - ideal, color=COL["electrical"], lw=2,
                       label=NAME["electrical"])
            for f in FAM:
                ax.plot(TAUS, [fam_best(wl, alg, s, f, t)[0] - ideal for t in TAUS], color=COL[f], lw=2, ls=LS[f],
                        marker={"isolation": "s", "phase": "D", "greedy": "o"}[f], ms=3.5, label=NAME[f])
            ax.set_xscale("log"); ax.grid(axis="y", color="#eeeeee")
            ax.set_xticks(TAUS); ax.set_xticklabels(["10µs", "100µs", "1ms", "3ms", "10ms", "30ms", "100ms"], fontsize=7.5)
            ax.set_title(f"{GPU[s]}, {'ring' if alg == 'ring' else 'HD'}", fontsize=9.5, loc="left")
            keep = max([fam_best(wl, alg, s, f, t)[0] - ideal for f in ("isolation", "phase") for t in TAUS] +
                       [T[(wl, alg, s, "electrical", None)] - ideal])
            ax.set_ylim(0, keep * 1.15)
            gmax = max(fam_best(wl, alg, s, "greedy", t)[0] - ideal for t in TAUS)
            if gmax > keep * 1.15:
                ax.text(1.0, 1.01, f"greedy off scale (peak {gmax:.0f} ms)", transform=ax.transAxes, ha="right",
                        va="bottom", fontsize=7.5, color=COL["greedy"])
            if j == 0: ax.set_ylabel("Exposed communication\nper iteration (ms)")
            if i == 1: ax.set_xlabel("Optical switching time τ")
    h, l = axes[0][0].get_legend_handles_labels()
    fig.legend(h, l, loc="lower center", ncol=4, frameon=False, fontsize=8.5,
               title="HD = halving-doubling all-reduce", title_fontsize=7.5)
    label = {"base": "PP=4 1F1B", "pp8": "PP=8 1F1B", "interleaved": "PP=4 interleaved 1F1B"}[wl]
    fig.suptitle(f"Steady-state exposed communication, {label} (32 GPUs, best design per family)", x=0.01, ha="left", fontsize=11)
    fig.tight_layout(rect=(0, 0.06, 1, 0.96))
    for ext in ("png", "pdf"): fig.savefig(FIG / f"fig8_steady_vs_tau_{wl}.{ext}", dpi=180)
    plt.close(fig)

# ---------------------------------------------------------------- fig 9: steady-state decision map
order = list(FAM); cmap = ListedColormap([COL[f] for f in order])
fig, axes = plt.subplots(1, 3, figsize=(12.5, 4.4), sharey=True)
ylabels = [f"{GPU[s]}, {'ring' if a == 'ring' else 'HD'}" for a in ALGS for s in SS]
for k, wl in enumerate(WLS):
    ax = axes[k]
    grid = [[order.index(next(r["winner"] for r in rows if r["workload"] == wl and r["algorithm"] == a and r["s"] == s
                              and r["tau_us"] == t)) for t in TAUS] for a in ALGS for s in SS]
    ax.imshow(grid, cmap=cmap, vmin=-0.5, vmax=len(order) - 0.5, aspect="auto")
    for yi, (a, s) in enumerate([(a, s) for a in ALGS for s in SS]):
        for xi, t in enumerate(TAUS):
            r = next(r for r in rows if r["workload"] == wl and r["algorithm"] == a and r["s"] == s and r["tau_us"] == t)
            ax.text(xi, yi, (lambda v: "0%" if abs(v) < 0.5 else f"{v:+.0f}%")(r['best_optical_slowdown_pct']), ha="center", va="center", fontsize=7.5,
                    color="white" if r["winner"] == "phase" else "#191919")
    ax.set_xticks(range(len(TAUS))); ax.set_xticklabels(["10µs", "100µs", "1ms", "3ms", "10ms", "30ms", "100ms"], fontsize=7.5)
    ax.set_yticks(range(len(ylabels))); ax.set_yticklabels(ylabels, fontsize=8)
    ax.set_title({"base": "PP=4 1F1B", "pp8": "PP=8 1F1B", "interleaved": "PP=4 interleaved"}[wl], loc="left", fontsize=10)
    ax.set_xlabel("Switching time τ")
    for sp in ax.spines.values(): sp.set_visible(False)
handles = [plt.Rectangle((0, 0), 1, 1, color=COL[f]) for f in order]
fig.legend(handles, [NAME[f] for f in order], loc="lower center", ncol=3, frameon=False, fontsize=8.5)
fig.suptitle("Which optical design is fastest in steady state (cell text: its slowdown vs. electrical)",
             x=0.01, ha="left", fontsize=11)
fig.tight_layout(rect=(0, 0.08, 1, 0.95))
for ext in ("png", "pdf"): fig.savefig(FIG / f"fig9_steady_decision_map.{ext}", dpi=180)
plt.close(fig)

# ---------------------------------------------------------------- fig 10: window model vs simulation
fig, ax = plt.subplots(figsize=(5.2, 4.6))
for s, c in zip(SS, ["#257de0", "#f47230", "#00b894"]):
    pts = [m for m in model if m["s"] == s]
    ax.scatter([m["predicted_penalty_ms"] for m in pts], [m["simulated_penalty_ms"] for m in pts], s=18, color=c,
               edgecolor="white", linewidth=0.6, label=GPU[s], zorder=3)
lim = max(max(m["predicted_penalty_ms"], m["simulated_penalty_ms"]) for m in model) * 1.05
ax.plot([0, lim], [0, lim], color="#999999", lw=1, ls="--", zorder=1)
ax.set_xlim(-3, lim); ax.set_ylim(-3, lim)
ax.set_xlabel("Predicted penalty: max(0, τ−W_up) + max(0, τ−W_down)  (ms)")
ax.set_ylabel("Simulated penalty vs. τ = 10 µs (ms)")
ax.set_title("Phase-planned switching: idle-window model", loc="left", fontsize=10.5)
ax.legend(frameon=False, loc="upper left"); ax.grid(color="#f0f0f0")
fig.tight_layout()
for ext in ("png", "pdf"): fig.savefig(FIG / f"fig10_phase_window_model.{ext}", dpi=180)
plt.close(fig)
