"""Network power and energy per iteration at matched performance. Reads the timing sweeps; no simulation.

Inputs
  power_parameters.csv                                   sourced/scenario parameters (nominal, low, high)
  ../04_decision_map/results/sweep.jsonl base workload (PP=4, DP=8), m = 16 and 4
  results/sweep_pp.jsonl                                 pp8 (m=32) and interleaved (m=16)

Switch technologies are tied to their switching time: thermo-optic silicon photonics (SiPh) tau = 10 us,
3D MEMS tau = 10 ms. Static optics uses fixed fibre (no switch). Every GPU uses one 800G DR8 module
broken out into 8 x 100G lanes; the electrical star uses the same module at both ends of each link.
"""
import csv, json, math
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import sys as _sys; from pathlib import Path as _Path
SIM = _Path(__file__).resolve().parents[2] / "sim"; _sys.path.insert(0, str(SIM))  # shared simulator: work/sim

ROOT = Path(__file__).resolve().parent
RES, FIG = ROOT / "results", ROOT / "figures"
FIG.mkdir(exist_ok=True)
P = {r["parameter"]: r for r in csv.DictReader((SIM / "inputs" / "power_parameters.csv").open())}
val = lambda k, which="nominal": float(P[k][which])
N, GPU_POWER = 32, {1: val("gpu_power_s1"), 3: val("gpu_power_s3"), 8: val("gpu_power_s8")}


# ------------------------------------------------------------------ network power model
def net_power(design, tech=None, k=None, cpo=False, **over):
    """Watts for the whole 32-GPU network. design: electrical | static | dynamic (needs tech, k)."""
    g = lambda key: over.get(key, val(key))
    optics = 1 - g("cpo_optics_reduction") if cpo else 1.0
    module = g("dr8_module_power") * optics
    parts = dict(transceivers=0.0, switch=0.0, extra_laser=0.0)
    if design == "electrical":
        parts["transceivers"] = 2 * N * module          # GPU-side and switch-side module per link
        parts["switch"] = g("electrical_switch_32x800G")
        return parts
    parts["transceivers"] = N * module                   # one DR8 per GPU, 8 lanes
    if design == "static":
        return parts                                      # fixed fibre shuffle, no active switch
    planes = 8 - 2 * k
    if tech == "mems":
        parts["switch"] = planes * g("mems_ocs_power_136port") * 32 / 136
        loss = g("mems_ocs_loss")
    else:
        parts["switch"] = planes * (g("siph_to_chip_power") + g("siph_driver_overhead"))
        loss = g("siph_to_loss")
    gap = max(0.0, loss + g("connector_loss") - g("dr8_max_insertion_loss"))
    if gap:
        launch_mw = 10 ** (g("dr8_launch_power") / 10)
        extra_w = (launch_mw * (10 ** (gap / 10) - 1)) / 1e3 / g("laser_wallplug_efficiency")
        parts["extra_laser"] = N * planes * extra_w       # only lanes that cross a switch
    return parts


def link_gap_db(tech):
    loss = val("mems_ocs_loss") if tech == "mems" else val("siph_to_loss")
    return max(0.0, loss + val("connector_loss") - val("dr8_max_insertion_loss"))


# ------------------------------------------------------------------ timing data
def load(path, workload_default):
    rows = []
    for l in Path(path).read_text().splitlines():
        if l.strip():
            r = json.loads(l); r.setdefault("workload", workload_default); rows.append(r)
    return rows
R = load(ROOT.parent / "04_decision_map/results/sweep.jsonl", "base") + load(RES / "sweep_pp.jsonl", None)
assert all(r["checks"] == "pass" and r["sent"] == r["received"] for r in R)
IDX = {(r["workload"], r["design"], r["algorithm"], r["s"], r["m"], r.get("tau_us")): r for r in R}
ALGS = ("ring", "halving_doubling")
WORKLOADS = [("base", 16, "PP4 x DP8, 16 mb"), ("base", 4, "PP4 x DP8, 4 mb"),
             ("pp8", 32, "PP8 x DP4, 32 mb"), ("interleaved", 16, "PP4 x DP8, interleaved v=2")]
TAU = dict(siph=10, mems=10000)


def it_ns(wl, m, d, s, tau=None):
    vals = [IDX[(wl, d, a, s, m, tau)]["iteration_ns"] for a in ALGS if (wl, d, a, s, m, tau) in IDX]
    return min(vals) if vals else None
def ideal(wl, m, s): return it_ns(wl, m, "ideal", s)

# Candidate designs for each fabric family: (label, design names, k for power)
FAMILIES = {
    "electrical": [("electrical", None)],
    "static": [("static_k1", 1), ("static_k2", 2)],
    "shared": [("shared_k0_preempt", 0), ("shared2_k0_preempt", 0), ("shared_k0", 0), ("shared2_k0", 0)],
    "isolated": [("isolated_k1", 1), ("isolated_k2", 2)],
}


def best(wl, m, s, family, tech=None, cpo=False):
    """Lowest-energy member of a design family at the technology's tau. Returns dict or None."""
    out = None
    for d, k in FAMILIES[family]:
        tau = TAU[tech] if family in ("shared", "isolated") else None
        t = it_ns(wl, m, d, s, tau)
        if t is None: continue
        kind = "electrical" if family == "electrical" else ("static" if family == "static" else "dynamic")
        pw = sum(net_power(kind, tech, k, cpo).values())
        e = (N * GPU_POWER[s] + pw) * t / 1e9
        cand = dict(workload=wl, m=m, s=s, family=family, tech=tech or "", design=d, k=k, tau_us=tau or "",
                    iteration_s=t / 1e9, exposed_ms=(t - ideal(wl, m, s)) / 1e6, network_W=pw,
                    system_W=N * GPU_POWER[s] + pw, energy_kJ=e / 1e3)
        if out is None or cand["energy_kJ"] < out["energy_kJ"]: out = cand
    return out


# ------------------------------------------------------------------ tables
rows = []
for cpo in (False, True):
    for wl, m, _ in WORKLOADS:
        for s in (1, 3, 8):
            el = best(wl, m, s, "electrical", cpo=cpo)
            for fam, tech in [("electrical", None), ("static", None), ("shared", "siph"), ("isolated", "siph"),
                              ("shared", "mems"), ("isolated", "mems")]:
                b = best(wl, m, s, fam, tech, cpo)
                if b is None: continue
                b.update(scenario="CPO" if cpo else "pluggable",
                         network_power_vs_electrical=b["network_W"] / el["network_W"],
                         iteration_vs_electrical=b["iteration_s"] / el["iteration_s"],
                         energy_vs_electrical=b["energy_kJ"] / el["energy_kJ"],
                         standard_module_feasible=(tech != "siph"),
                         link_gap_dB=round(link_gap_db(tech), 1) if tech else 0.0)
                rows.append(b)
keys = ["scenario", "workload", "m", "s", "family", "tech", "design", "k", "tau_us", "iteration_s", "exposed_ms",
        "network_W", "system_W", "energy_kJ", "network_power_vs_electrical", "iteration_vs_electrical",
        "energy_vs_electrical", "standard_module_feasible", "link_gap_dB"]
with (RES / "energy_at_matched_performance.csv").open("w") as f:
    w = csv.DictWriter(f, fieldnames=keys); w.writeheader()
    for r in rows:
        w.writerow({k: (f"{r[k]:.6g}" if isinstance(r[k], float) else r[k]) for k in keys})

ledger = []
for scen, cpo in (("pluggable", False), ("CPO", True)):
    for label, args in [("Electrical 800G star", ("electrical",)), ("Static optics (fixed fibre)", ("static",)),
                        ("MEMS OCS, shared k=0", ("dynamic", "mems", 0)), ("MEMS OCS, isolated k=1", ("dynamic", "mems", 1)),
                        ("SiPh OCS, shared k=0", ("dynamic", "siph", 0)), ("SiPh OCS, isolated k=1", ("dynamic", "siph", 1))]:
        p = net_power(*args, cpo=cpo)
        ledger.append(dict(scenario=scen, design=label, **{k: round(v, 1) for k, v in p.items()}, total_W=round(sum(p.values()), 1)))
with (RES / "network_power_ledger.csv").open("w") as f:
    w = csv.DictWriter(f, fieldnames=list(ledger[0])); w.writeheader(); w.writerows(ledger)

# Sensitivity of the headline (SiPh shared vs electrical, base workload, s = 8) to uncertain inputs.
sens = []
el_t = it_ns("base", 16, "electrical", 8); sh_t = it_ns("base", 16, "shared_k0_preempt", 8, TAU["siph"])
for key in ["dr8_module_power", "electrical_switch_32x800G", "siph_driver_overhead", "laser_wallplug_efficiency",
            "connector_loss", "mems_ocs_power_136port"]:
    for which in ("low", "high"):
        if not P[key][which]: continue
        o = {key: val(key, which)}
        pe = sum(net_power("electrical", **o).values()); po = sum(net_power("dynamic", "siph", 0, **o).values())
        e_ratio = (N * GPU_POWER[8] + po) * sh_t / ((N * GPU_POWER[8] + pe) * el_t)
        sens.append(dict(parameter=key, setting=which, value=val(key, which), electrical_W=round(pe, 1),
                         siph_shared_W=round(po, 1), network_saving_pct=round(100 * (1 - po / pe), 1),
                         energy_vs_electrical=round(e_ratio, 4)))
with (RES / "power_sensitivity.csv").open("w") as f:
    w = csv.DictWriter(f, fieldnames=list(sens[0])); w.writeheader(); w.writerows(sens)

# Break-even: optics saves energy iff T_opt / T_el < (N P_gpu + P_el) / (N P_gpu + P_opt).
pe, ps = sum(net_power("electrical").values()), sum(net_power("dynamic", "siph", 0).values())
pm, pst = sum(net_power("dynamic", "mems", 0).values()), sum(net_power("static").values())
breakeven = {f"s={s}": dict(gpu_W=GPU_POWER[s],
             max_slowdown_pct_siph=round(100 * ((N * GPU_POWER[s] + pe) / (N * GPU_POWER[s] + ps) - 1), 2),
             max_slowdown_pct_mems=round(100 * ((N * GPU_POWER[s] + pe) / (N * GPU_POWER[s] + pm) - 1), 2),
             max_slowdown_pct_static=round(100 * ((N * GPU_POWER[s] + pe) / (N * GPU_POWER[s] + pst) - 1), 2))
             for s in (1, 3, 8)}
(RES / "energy_breakeven.json").write_text(json.dumps(dict(
    rule="optical design uses less energy per iteration iff T_opt/T_el < (N*P_gpu + P_net,el)/(N*P_gpu + P_net,opt)",
    network_W=dict(electrical=round(pe, 1), siph_shared=round(ps, 1), mems_shared=round(pm, 1), static=round(pst, 1)),
    allowed_slowdown=breakeven), indent=1))

# ------------------------------------------------------------------ figures
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
plt.rcParams.update({"font.size": 10, "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2,
                     "ytick.color": INK2, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8, "axes.axisbelow": True})
C1, C2, C3, C4, C5 = "#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"

# Figure 4: power ledger
fig, axes = plt.subplots(1, 2, figsize=(12, 3.9), sharey=True)
for ax, scen in zip(axes, ("pluggable", "CPO")):
    L = [x for x in ledger if x["scenario"] == scen][::-1]
    y = range(len(L)); left = [0] * len(L)
    for comp, col, lab in [("transceivers", C1, "Transceivers (800G DR8 class)"), ("switch", C2, "Switch (packet ASIC or OCS)"),
                           ("extra_laser", C5, "Extra launch power for SiPh loss")]:
        v = [x[comp] for x in L]
        ax.barh(list(y), v, left=left, color=col, height=0.62, label=lab, edgecolor="white", linewidth=1)
        left = [a + b for a, b in zip(left, v)]
    for yi, x in zip(y, L):
        ax.text(x["total_W"] + 15, yi, f'{x["total_W"]:.0f} W', va="center", fontsize=9, color=INK)
    ax.set_yticks(list(y)); ax.set_yticklabels([x["design"] for x in L])
    ax.set_xlim(0, max(x["total_W"] for x in L) * 1.18); ax.grid(axis="y", visible=False)
    ax.set_title("Pluggable modules" if scen == "pluggable" else "Co-packaged optics (65% less optics power, both fabrics)",
                 loc="left", color=INK, fontsize=10.5)
    ax.set_xlabel("Network power for 32 GPUs (W)")
axes[0].legend(frameon=False, loc="lower right", fontsize=8.5)
fig.suptitle("Network power: removing the packet switch and its 32 switch-side modules saves 55-67% (pluggable)",
             x=0.01, ha="left", color=INK, fontsize=11.5)
fig.tight_layout(); fig.savefig(FIG / "fig4_network_power.png", dpi=200); fig.savefig(FIG / "fig4_network_power.pdf"); plt.close(fig)

# Figure 5: energy per iteration relative to electrical
fig, axes = plt.subplots(1, 4, figsize=(15, 3.9), sharey=True)
series = [(("static", ""), "Static optics (no switch; standard modules)", C3, "--", "D"),
          (("shared", "mems"), "MEMS OCS, τ = 10 ms (best design; standard modules)", C4, "-", "s"),
          (("shared", "siph"), "SiPh OCS, τ = 10 µs (best design; needs custom optics, +8.8 dB)", C2, "-", "o")]
for ax, (wl, m, title) in zip(axes, WORKLOADS):
    for (fam, tech), lab, col, ls, mk in series:
        ys = []
        for s in (1, 3, 8):
            cands = [r for r in rows if r["scenario"] == "pluggable" and r["workload"] == wl and r["m"] == m
                     and r["s"] == s and r["tech"] == tech and r["family"] in ((fam,) if fam == "static" else ("shared", "isolated"))]
            ys.append(min(c["energy_vs_electrical"] for c in cands))
        ax.plot([1, 3, 8], ys, color=col, ls=ls, marker=mk, lw=2, ms=6, label=lab, markeredgecolor="white")
    ax.axhline(1.0, color=C1, lw=2); ax.text(8, 1.003, "electrical", color=INK2, fontsize=8.5, ha="right", va="bottom")
    ax.set_xscale("log"); ax.set_xticks([1, 3, 8]); ax.set_xticklabels(["s=1\nA100", "s=3\n~H100", "s=8\n~B200"])
    ax.minorticks_off(); ax.set_title(title, loc="left", color=INK, fontsize=10)
axes[0].set_ylabel("Energy per iteration\n÷ electrical star")
h, l = axes[0].get_legend_handles_labels(); fig.legend(h, l, loc="lower center", ncol=3, frameon=False, fontsize=9)
fig.suptitle("Energy per iteration (GPUs at TDP + network, pluggable modules): fast optics saves 2-7%; slow optics can cost energy",
             x=0.01, ha="left", color=INK, fontsize=11.5)
fig.tight_layout(rect=(0, 0.08, 1, 1)); fig.savefig(FIG / "fig5_energy_per_iteration.png", dpi=200)
fig.savefig(FIG / "fig5_energy_per_iteration.pdf"); plt.close(fig)

# Figure 6: isolation versus sharing across workloads (s = 8)
fig, axes = plt.subplots(1, 3, figsize=(14, 3.9))
taus = [1, 10, 100, 1000, 10000, 100000]
for ax, (wl, m, title) in zip(axes, [WORKLOADS[0], WORKLOADS[2], WORKLOADS[3]]):
    I = ideal(wl, m, 8)
    ex = lambda names, t: min((it_ns(wl, m, d, 8, t) - I) / 1e6 for d in names if it_ns(wl, m, d, 8, t) is not None)
    el = ex(["electrical"], None); st = ex(["static_k1", "static_k2"], None)
    iso = [ex(["isolated_k1", "isolated_k2"], t) for t in taus]
    sh = [ex(["shared_k0_preempt", "shared2_k0_preempt"], t) for t in taus]
    ax.plot(taus, [el] * 6, color=C1, lw=2, label="Electrical 800G star")
    ax.plot(taus, sh, color=C2, lw=2, marker="o", ms=5, label="Shared lanes + PP priority (best start wiring)", markeredgecolor="white")
    ax.plot(taus, [st] * 6, color=C3, lw=2, ls="--", label="Static optics (best k)")
    ax.plot(taus, iso, color=C4, lw=2, marker="s", ms=5, label="Isolated PP (best k) + dynamic DP", markeredgecolor="white")
    ax.set_xscale("log"); ax.set_xticks(taus); ax.set_xticklabels(["1 µs", "10 µs", "100 µs", "1 ms", "10 ms", "100 ms"])
    ax.set_ylim(0, max(iso + sh + [st]) * 1.1); ax.set_title(f"{title}, s = 8", loc="left", color=INK, fontsize=10)
    ax.set_xlabel("Switch + recovery time τ")
axes[0].set_ylabel("Exposed communication (ms)")
h, l = axes[0].get_legend_handles_labels(); fig.legend(h, l, loc="lower center", ncol=4, frameon=False, fontsize=9)
fig.suptitle("Isolation never beats sharing with PP priority once both start from the same wiring (ties only when nothing reconfigures)",
             x=0.01, ha="left", color=INK, fontsize=11.5)
fig.tight_layout(rect=(0, 0.1, 1, 1)); fig.savefig(FIG / "fig6_isolation_vs_sharing.png", dpi=200)
fig.savefig(FIG / "fig6_isolation_vs_sharing.pdf"); plt.close(fig)

print(json.dumps(json.loads((RES / "energy_breakeven.json").read_text()), indent=1))
for x in ledger: print(x)
