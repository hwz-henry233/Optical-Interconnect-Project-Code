"""Tables and figures from results/sweep.jsonl. Plain Python + matplotlib; does not rerun simulations."""
import csv, json, math
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
import sys as _sys; from pathlib import Path as _Path
SIM = _Path(__file__).resolve().parents[2] / "sim"; _sys.path.insert(0, str(SIM))  # shared simulator: work/sim

ROOT = Path(__file__).resolve().parent
RES, FIG = ROOT / "results", ROOT / "figures"
FIG.mkdir(exist_ok=True)
R = [json.loads(l) for l in (RES / "sweep.jsonl").read_text().splitlines() if l.strip()]
assert all(r["checks"] == "pass" and r["sent"] == r["received"] for r in R)
IDX = {(r["design"], r["algorithm"], r["s"], r["m"], r.get("tau_us")): r for r in R}
ALGS = ("ring", "halving_doubling")
S_VALUES, M_VALUES = (1, 3, 8), (16, 4)
TAUS = lambda m: sorted({r["tau_us"] for r in R if r["m"] == m and r.get("tau_us")})


def ideal(s, m): return min(IDX[("ideal", a, s, m, None)]["iteration_ns"] for a in ALGS)
def it(design, s, m, tau=None, alg=None):
    """Iteration time; each design uses its better collective unless alg is given."""
    algs = (alg,) if alg else ALGS
    return min((IDX[(design, a, s, m, tau)]["iteration_ns"], a) for a in algs)
def exposed_ms(design, s, m, tau=None, alg=None):
    t, a = it(design, s, m, tau, alg); return (t - ideal(s, m)) / 1e6, a

# ---------------------------------------------------------------- tables
with (RES / "summary.csv").open("w") as f:
    keys = ["design", "algorithm", "s", "m", "tau_us", "iteration_s", "ideal_s", "exposed_comm_ms",
            "exposed_comm_pct", "reconfigs", "pp_mean_us", "pp_max_us", "mean_interruption_us"]
    w = csv.DictWriter(f, fieldnames=keys); w.writeheader()
    for r in sorted(R, key=lambda r: (r["m"], r["s"], r["algorithm"], r["design"], r.get("tau_us") or 0)):
        I = ideal(r["s"], r["m"])
        w.writerow(dict(design=r["design"], algorithm=r["algorithm"], s=r["s"], m=r["m"], tau_us=r.get("tau_us", ""),
                        iteration_s=f'{r["iteration_ns"]/1e9:.6f}', ideal_s=f"{I/1e9:.6f}",
                        exposed_comm_ms=f'{(r["iteration_ns"]-I)/1e6:.2f}',
                        exposed_comm_pct=f'{100*(r["iteration_ns"]-I)/r["iteration_ns"]:.2f}',
                        reconfigs=r["reconfigs"], pp_mean_us=f'{r["pp_mean_us"]:.1f}', pp_max_us=f'{r["pp_max_us"]:.1f}',
                        mean_interruption_us=f'{r.get("mean_interruption_us", 0):.1f}'))

step1 = []
for m in M_VALUES:
    for s in S_VALUES:
        I = ideal(s, m)
        row = dict(m=m, s=s, ideal_s=round(I / 1e9, 4))
        for d, label in [("electrical", "electrical"), ("static_k1", "static_optical")]:
            e, a = exposed_ms(d, s, m)
            row[f"{label}_best_alg"] = a; row[f"{label}_exposed_ms"] = round(e, 1)
            row[f"{label}_exposed_pct_of_iteration"] = round(100 * e / (I / 1e6 + e), 2)
        step1.append(row)
with (RES / "exposed_communication.csv").open("w") as f:
    w = csv.DictWriter(f, fieldnames=list(step1[0])); w.writeheader(); w.writerows(step1)

DESIGNS = [("electrical", "Electrical 800G star"), ("shared_k0_preempt", "Shared optics + PP priority"),
           ("static_k1", "Static optics (best fixed wiring)"), ("isolated_k1", "Isolated PP (k=1) + dynamic DP"),
           ("shared_k0", "Shared optics, no PP priority")]
best_rows = []
for m in M_VALUES:
    for s in S_VALUES:
        e_el, _ = exposed_ms("electrical", s, m)
        for tau in TAUS(m):
            cands = {d: exposed_ms(d, s, m, tau) for d in ("isolated_k1", "isolated_k2", "shared_k0", "shared_k0_preempt")}
            cands["static_k1"] = exposed_ms("static_k1", s, m); cands["static_k2"] = exposed_ms("static_k2", s, m)
            PREF = ["static_k1", "static_k2", "shared_k0_preempt", "isolated_k1", "isolated_k2", "shared_k0"]
            lo = min(v[0] for v in cands.values())
            bd = next(d for d in PREF if cands[d][0] <= lo + 0.1)   # ties (<0.1 ms) go to the simpler design
            iso = min(cands["isolated_k1"][0], cands["isolated_k2"][0])
            best_rows.append(dict(m=m, s=s, tau_us=tau, best_optical=bd, best_optical_alg=cands[bd][1],
                                  best_optical_exposed_ms=round(cands[bd][0], 1), electrical_exposed_ms=round(e_el, 1),
                                  ratio_best_optical_to_electrical=round(cands[bd][0] / e_el, 3),
                                  isolated_best_ms=round(iso, 1), shared_pp_priority_ms=round(cands["shared_k0_preempt"][0], 1),
                                  isolation_beats_shared_pp_priority=iso < cands["shared_k0_preempt"][0] - 0.05,
                                  static_ms=round(min(cands["static_k1"][0], cands["static_k2"][0]), 1)))
with (RES / "best_by_regime.csv").open("w") as f:
    w = csv.DictWriter(f, fieldnames=list(best_rows[0])); w.writeheader(); w.writerows(best_rows)

# ---------------------------------------------------------------- break-even (analytic vs simulated)
r = 100e9 / 8  # bytes/s per lane
B = json.loads((SIM / "inputs" / "calculon_gpt3_13b_800G.json").read_text())
def find(o, k):
    if isinstance(o, dict):
        for a, b in o.items():
            if a == k: return b
            v = find(b, k)
            if v is not None: return v
bucket = find(B, "block_dp_size")
chunks = [bucket / 2, bucket / 4, bucket / 8]
analytic = {f"chunk_{c/1e6:.0f}MB_ms": round(1e3 * c * (1 / 2 - 1 / 6) / r, 2) for c in chunks}

def last_tau(ys, taus, ok):
    """Largest grid tau up to which ok(y) holds at every grid point."""
    best = None
    for t, y in zip(taus, ys):
        if not ok(y): break
        best = t
    return best
sim = {}
for m in M_VALUES:
    for s in S_VALUES:
        taus = TAUS(m)
        el = exposed_ms("electrical", s, m)[0]; st = exposed_ms("static_k1", s, m)[0]
        best_opt = [min(exposed_ms(d, s, m, t)[0] for d in ("isolated_k1", "shared_k0_preempt")) for t in taus]
        shp = [exposed_ms("shared_k0_preempt", s, m, t)[0] for t in taus]
        iso = [exposed_ms("isolated_k1", s, m, t)[0] for t in taus]
        hd = [exposed_ms("isolated_k1", s, m, t, "halving_doubling")[0] for t in taus]
        st_hd = exposed_ms("static_k1", s, m, alg="halving_doubling")[0]
        sim[f"m={m},s={s}"] = dict(
            electrical_ms=round(el, 1), best_static_ms=round(st, 1),
            max_tau_us_optics_within_5pct_of_electrical=last_tau(best_opt, taus, lambda y: y <= 1.05 * el),
            max_tau_us_dynamic_beats_static_by_5pct=last_tau(best_opt, taus, lambda y: y <= 0.95 * st),
            max_tau_us_isolated_hd_beats_static_hd=last_tau(hd, taus, lambda y: y < st_hd),
            isolation_ever_beats_shared_pp_priority=any(i < p - 0.1 for i, p in zip(iso, shp)))
(RES / "break_even.json").write_text(json.dumps(dict(
    formula="tau* = (c / r) * (1/L0 - 1/L1): time saved on one halving-doubling step of chunk c by growing from L0 to L1 lanes of rate r",
    inputs=dict(bucket_bytes=bucket, lane_rate_Gbps=100, L0=2, L1=6),
    analytic_per_step=analytic, simulated=sim), indent=1))

# ---------------------------------------------------------------- figures
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
COL = {"electrical": "#257de0", "shared_k0_preempt": "#f47230", "static_k1": "#00b894",
       "isolated_k1": "#f2a600", "shared_k0": "#ee7fac"}
STY = {"electrical": dict(ls="-", marker=None), "shared_k0_preempt": dict(ls="-", marker="o"),
       "static_k1": dict(ls="--", marker=None), "isolated_k1": dict(ls="-", marker="s"),
       "shared_k0": dict(ls=":", marker="^")}
plt.rcParams.update({"font.size": 10, "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2,
                     "ytick.color": INK2, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8, "axes.axisbelow": True})

# Figure 1: exposed communication vs compute speed (step 1-2)
fig, axes = plt.subplots(1, 2, figsize=(10, 3.8), sharey=True)
for ax, m in zip(axes, M_VALUES):
    rows = [x for x in step1 if x["m"] == m]
    xs = range(len(rows)); wdt = 0.36
    for off, key, d in [(-wdt / 2 - 0.01, "electrical", "electrical"), (wdt / 2 + 0.01, "static_optical", "static_k1")]:
        vals = [x[f"{key}_exposed_pct_of_iteration"] for x in rows]
        bars = ax.bar([i + off for i in xs], vals, wdt, color=COL[d], label=dict(DESIGNS)[d])
        for b, v, x in zip(bars, vals, rows):
            ax.text(b.get_x() + b.get_width() / 2, v + 0.6, f"{v:.0f}%", ha="center", va="bottom", fontsize=8.5, color=INK)
    ax.set_xticks(list(xs)); ax.set_xticklabels([f"s={x['s']}\n(ideal {x['ideal_s']:.2f} s)" for x in rows])
    ax.set_title(f"{m} microbatches per replica", color=INK, fontsize=10.5, loc="left")
    ax.grid(axis="x", visible=False)
axes[0].set_ylabel("Exposed communication\n(% of iteration time)")
axes[0].legend(frameon=False, loc="upper left", fontsize=9)
fig.suptitle("Exposed communication grows from ~1% to ~37% of the iteration as GPUs get faster (network fixed)",
             x=0.01, ha="left", color=INK, fontsize=11.5)
fig.tight_layout(); fig.savefig(FIG / "fig1_exposed_communication.png", dpi=200); fig.savefig(FIG / "fig1_exposed_communication.pdf"); plt.close(fig)

# Figure 2: exposed communication vs switching time, per compute speed (m = 16 and m = 4)
for m in M_VALUES:
    taus = TAUS(m)
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.2))
    for ax, s in zip(axes, S_VALUES):
        top = 0
        for d, label in DESIGNS:
            if d in ("electrical", "static_k1"):
                y = [exposed_ms(d, s, m)[0]] * len(taus)
            else:
                y = [exposed_ms(d, s, m, t)[0] for t in taus]
            top = max(top, max(y))
            ax.plot(taus, y, color=COL[d], lw=2, ls=STY[d]["ls"], marker=STY[d]["marker"], ms=5, label=label,
                    markeredgecolor="white", markeredgewidth=0.8)
        if m == 16:
            ax.axvspan(2110, 8440, color="#efefef", zorder=0)
            ax.text(4200, 0.02, "analytic HD\nbreak-even\n2.1-8.4 ms", transform=ax.get_xaxis_transform(), ha="center",
                    va="bottom", fontsize=8, color=INK2)
        ax.set_xscale("log"); ax.set_ylim(0, top * 1.08)
        ax.set_xticks([1, 10, 100, 1000, 10000, 100000]); ax.set_xticklabels(["1 µs", "10 µs", "100 µs", "1 ms", "10 ms", "100 ms"])
        ax.set_title(f"s = {s}  (ideal iteration {ideal(s, m)/1e9:.2f} s)", color=INK, fontsize=10.5, loc="left")
        ax.set_xlabel("Total switch + recovery time τ (drain added separately)")
    axes[0].set_ylabel("Exposed communication (ms)")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=5, frameon=False, fontsize=9)
    fig.suptitle(f"Exposed communication vs optical switching time - {m} microbatches; each design uses its faster collective",
                 x=0.01, ha="left", color=INK, fontsize=11.5)
    fig.tight_layout(rect=(0, 0.08, 1, 1))
    fig.savefig(FIG / f"fig2_tau_sweep_m{m}.png", dpi=200); fig.savefig(FIG / f"fig2_tau_sweep_m{m}.pdf"); plt.close(fig)

# Figure 3: decision map
WIN = {"static_k1": ("Static optics", COL["static_k1"]), "static_k2": ("Static optics", COL["static_k1"]),
       "isolated_k1": ("Isolated PP + dynamic DP", COL["isolated_k1"]), "isolated_k2": ("Isolated PP + dynamic DP", COL["isolated_k1"]),
       "shared_k0_preempt": ("Shared optics + PP priority", COL["shared_k0_preempt"]), "shared_k0": ("Shared optics, no PP priority", COL["shared_k0"])}
taus_main = [1, 10, 100, 1000, 10000, 100000]
fig, axes = plt.subplots(1, 2, figsize=(12, 3.6))
for ax, m in zip(axes, M_VALUES):
    for yi, s in enumerate(S_VALUES):
        for xi, tau in enumerate(taus_main):
            row = next(x for x in best_rows if x["m"] == m and x["s"] == s and x["tau_us"] == tau)
            name, color = WIN[row["best_optical"]]
            ax.add_patch(plt.Rectangle((xi + 0.03, yi + 0.03), 0.94, 0.94, color=color, lw=0))
            ratio = row["ratio_best_optical_to_electrical"]
            ax.text(xi + 0.5, yi + 0.5, f"{ratio:.2f}×", ha="center", va="center", fontsize=10,
                    color=INK, fontweight="bold" if ratio <= 1.0 else "normal")
    ax.set_xlim(0, len(taus_main)); ax.set_ylim(0, len(S_VALUES)); ax.grid(False)
    ax.set_xticks([i + 0.5 for i in range(len(taus_main))]); ax.set_xticklabels(["1 µs", "10 µs", "100 µs", "1 ms", "10 ms", "100 ms"])
    ax.set_yticks([i + 0.5 for i in range(len(S_VALUES))]); ax.set_yticklabels([f"s = {s}" for s in S_VALUES])
    ax.set_xlabel("Optical switch + recovery time τ"); ax.set_title(f"{m} microbatches", loc="left", color=INK, fontsize=10.5)
    for sp in ax.spines.values(): sp.set_visible(False)
axes[0].set_ylabel("GPU compute speed")
seen = {}
winners = {x["best_optical"] for x in best_rows if x["tau_us"] in taus_main}
for d, (name, color) in WIN.items():
    if d in winners: seen.setdefault(name, color)
fig.legend([Patch(color=c) for c in seen.values()], list(seen), loc="lower center", ncol=4, frameon=False, fontsize=9)
fig.suptitle("Best optical design per regime; number = its exposed communication ÷ electrical 800G star (≤1.00× = optics matches or wins)",
             x=0.01, ha="left", color=INK, fontsize=11)
fig.tight_layout(rect=(0, 0.1, 1, 1))
fig.savefig(FIG / "fig3_decision_map.png", dpi=200); fig.savefig(FIG / "fig3_decision_map.pdf"); plt.close(fig)
print("wrote tables and figures")
print(json.dumps(json.loads((RES / "break_even.json").read_text()), indent=1))
