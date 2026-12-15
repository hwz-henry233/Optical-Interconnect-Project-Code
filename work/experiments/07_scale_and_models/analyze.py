"""Scale study analysis (experiment 07): radix-constrained designs, slowdown and energy at 256-8192 GPUs.

Switch classes (single stage, one switch per plane, duplex ports):
  SiPh thermo-optic  32 ports    tau 10 us   10.8 dB (Suzuki et al.; needs ~8.8 dB extra launch power)
  MEMS (Palomar)     136 ports   tau 10 ms   2 dB    (Google Apollo, arXiv 2208.10041)
  MEMS large radix   384 ports   tau 50 ms   1.5-3 dB (Polatis 7000 384x384; Calient S320 <50 ms setup)

Radix each design needs on one rail of R = N/8 GPUs:
  shared lanes (phase-planned, greedy)  R       every lane must reach PP neighbours and DP partners
  isolated PP + switched DP lanes       DP      DP traffic stays inside a stage's DP group
  fixed fibre (static)                  none    no switch; halving-doubling also needs 8-2k >= log2(DP)
Each design gets the fastest switch class whose radix fits; beyond 384 ports it is infeasible
without multi-stage switching (2 x 2 dB MEMS already exceeds the 3 dB DR8 budget with connectors).

Network power per GPU (pluggable 800G DR8 = 16 W; packet-switch port 548 W / 32 = 17.1 W):
  electrical rail Clos, t tiers   2t modules + (2t - 1) switch ports    (t = 1, 2, 3 -> 49, 115, 182 W)
  optical                         1 module + switched lanes x port power (+ SiPh extra laser)
Energy per iteration = T_steady x (P_node + P_net) per GPU, P_node = DGX max / 8.
"""
import csv, json, math
from collections import defaultdict
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = Path(__file__).resolve().parent
RES, FIG = HERE / "results", HERE / "figures"; FIG.mkdir(exist_ok=True)
SIM = next(p / "sim" for p in HERE.parents if (p / "sim" / "rail.py").exists())
P = {r["parameter"]: float(r["nominal"]) for r in csv.DictReader((SIM / "inputs" / "power_parameters.csv").open())}

TECH = [  # name, radix, tau_us, W per port, loss dB
    ("SiPh 32-port, 10 µs", 32, 10, (P["siph_to_chip_power"] + P["siph_driver_overhead"]) / 32, P["siph_to_loss"]),
    ("MEMS 136-port, 10 ms", 136, 10000, P["mems_ocs_power_136port"] / 136, P["mems_ocs_loss"]),
    ("MEMS 384-port, 50 ms", 384, 50000, 45.0 / 320, 3.0),   # Calient S320: 45 W max for 320 ports, 3 dB max loss
]
NODE = {3: 10200 / 8, 8: 14300 / 8}
MODULE, EPORT = P["dr8_module_power"], P["electrical_switch_32x800G"] / 32


def tech_for(radix_needed):
    return next((t for t in TECH if t[1] >= radix_needed), None)


def extra_laser_w(loss_db):
    gap = max(0.0, loss_db + P["connector_loss"] - P["dr8_max_insertion_loss"])
    return 10 ** (P["dr8_launch_power"] / 10) * (10 ** (gap / 10) - 1) / 1e3 / P["laser_wallplug_efficiency"]


def net_w(design, tech, tiers):
    if design == "electrical": return 2 * tiers * MODULE + (2 * tiers - 1) * EPORT
    if design.startswith("static"): return MODULE
    lanes = 8 if design.startswith(("phase", "shared")) else 8 - 2 * int(design[-1])
    return MODULE + lanes * (tech[3] + extra_laser_w(tech[4]))


R = [json.loads(l) for l in (RES / "scale_all.jsonl").read_text().splitlines() if l.strip()]
R = [r for r in R if "error" not in r]
RUN_KEY = ("model", "N", "algorithm", "s", "design", "tau_us", "g", "frame")       # same as sweep.key()
R = list({tuple(r.get(k) for k in RUN_KEY): r for r in R}.values())               # one row per simulated case
assert all(r["checks"] == "pass" and r["sent"] == r["received"] for r in R)
G = {"gpt3_175b_tp8_pp8": 4, "megatron_1t_tp8_pp32": 2}                            # coarsening used for the study
conv = [r for r in R if (r["model"], r["N"], r["algorithm"], r["s"]) == ("gpt3_175b_tp8_pp8", 1024, "halving_doubling", 3)
        and (r["design"], r["tau_us"]) in {("electrical", 0), ("static_k1", 0), ("isolated_k1", 10), ("phase_q1", 10000)}]
R = [r for r in R if r["g"] == G[r["model"]] and r["frame"] == 4 << 20]
IDX = {(r["model"], r["N"], r["algorithm"], r["s"], r["design"], r["tau_us"]): r for r in R}

# ---------------------------------------------------------------- convergence of the coarsenings
if conv:
    with (RES / "convergence.csv").open("w", newline="") as f:
        w = csv.writer(f); w.writerow(["design", "tau_us", "g", "frame_MiB", "steady_ms", "diff_vs_g1_pct"])
        ref = {(r["design"], r["tau_us"]): r["steady_ns"] for r in conv if r["g"] == 1}
        for r in sorted(conv, key=lambda r: (r["design"], r["g"], r["frame"])):
            base = ref.get((r["design"], r["tau_us"]))
            w.writerow([r["design"], r["tau_us"], r["g"], r["frame"] >> 20, round(r["steady_ns"] / 1e6, 2),
                        round(100 * (r["steady_ns"] / base - 1), 3) if base else ""])

# ---------------------------------------------------------------- feasible best per family
rows = []
for (model, N, alg, s) in sorted({(r["model"], r["N"], r["algorithm"], r["s"]) for r in R}):
    get = lambda d, tau=0: IDX.get((model, N, alg, s, d, tau))
    ideal, el = get("ideal"), get("electrical")
    if not (ideal and el): continue
    pp = {"gpt3_175b_tp8_pp8": 8, "megatron_1t_tp8_pp32": 32}[model]
    rail = N // 8; dp = rail // pp; tiers = el["clos_tiers"]
    cand = {"fixed fibre": [], "isolated PP + switched DP": [], "shared, phase-planned": [], "shared, greedy": []}
    for k in (1, 2):
        r = get(f"static_k{k}")
        if r: cand["fixed fibre"].append((r["steady_ns"], f"static_k{k}", None, r))
    t_iso = tech_for(dp); t_sh = tech_for(rail)
    if t_iso:
        for k in (1, 2):
            r = get(f"isolated_k{k}", t_iso[2])
            if r: cand["isolated PP + switched DP"].append((r["steady_ns"], f"isolated_k{k}", t_iso, r))
    if t_sh:
        for q in (1, 2):
            r = get(f"phase_q{q}", t_sh[2])
            if r: cand["shared, phase-planned"].append((r["steady_ns"], f"phase_q{q}", t_sh, r))
        if t_sh[2] == 10:
            r = get("shared_k0_preempt", 10)
            if r: cand["shared, greedy"].append((r["steady_ns"], "shared_k0_preempt", t_sh, r))
    el_w = net_w("electrical", None, tiers)
    for fam, c in cand.items():
        if not c:
            rows.append(dict(model=model, N=N, algorithm=alg, s=s, rail_gpus=rail, dp=dp, family=fam, feasible=False,
                             switch=("HD needs more lanes" if fam == "fixed fibre" else
                                     "no 10 µs switch with rail radix" if fam == "shared, greedy" else "none fits"))); continue
        t, d, tech, r = min(c, key=lambda x: x[0])
        w = net_w(d, tech, tiers)
        e_ratio = t / el["steady_ns"] * (NODE[s] + w) / (NODE[s] + el_w)
        rows.append(dict(model=model, N=N, algorithm=alg, s=s, rail_gpus=rail, dp=dp, family=fam, feasible=True,
                         design=d, switch=tech[0] if tech else "no switch", tau_us=tech[2] if tech else 0,
                         steady_ms=round(t / 1e6, 2), electrical_ms=round(el["steady_ns"] / 1e6, 2),
                         ideal_ms=round(ideal["steady_ns"] / 1e6, 2),
                         electrical_exposed_pct=round(100 * (el["steady_ns"] / ideal["steady_ns"] - 1), 2),
                         slowdown_vs_electrical_pct=round(100 * (t / el["steady_ns"] - 1), 2),
                         net_w_per_gpu=round(w, 1), electrical_net_w_per_gpu=round(el_w, 1), clos_tiers=tiers,
                         energy_vs_electrical_pct=round(100 * (e_ratio - 1), 2)))
    mp = next((r for (m_, n_, a_, s_, d_, t_), r in IDX.items()
               if (m_, n_, a_, s_) == (model, N, alg, s) and d_.startswith("electrical_g")), None)
    if mp:   # electrical rail Clos throttled to the optical power budget (~18.5 W/GPU): the matched-power baseline
        rate = int(mp["design"][len("electrical_g"):]); w = net_w("electrical", None, tiers) * rate / 800
        e_ratio = mp["steady_ns"] / el["steady_ns"] * (NODE[s] + w) / (NODE[s] + el_w)
        rows.append(dict(model=model, N=N, algorithm=alg, s=s, rail_gpus=rail, dp=dp, family="electrical at optical power",
                         feasible=True, design=mp["design"], switch=f"{rate} Gb/s per GPU", tau_us=0,
                         steady_ms=round(mp["steady_ns"] / 1e6, 2), electrical_ms=round(el["steady_ns"] / 1e6, 2),
                         ideal_ms=round(ideal["steady_ns"] / 1e6, 2),
                         electrical_exposed_pct=round(100 * (el["steady_ns"] / ideal["steady_ns"] - 1), 2),
                         slowdown_vs_electrical_pct=round(100 * (mp["steady_ns"] / el["steady_ns"] - 1), 2),
                         net_w_per_gpu=round(w, 1), electrical_net_w_per_gpu=round(el_w, 1), clos_tiers=tiers,
                         energy_vs_electrical_pct=round(100 * (e_ratio - 1), 2)))
with (RES / "scale_feasible_best.csv").open("w", newline="") as f:
    keys = list(dict.fromkeys(k for r in rows for k in r))
    w = csv.DictWriter(f, fieldnames=keys); w.writeheader(); w.writerows(rows)

# ---------------------------------------------------------------- tau sensitivity: who wins at each (N, tau)
# Every switched design at every tau, whether or not a real switch of that speed has the radix it needs
# (columns *_switch_exists say whether one does). Rows only where both switched families were run at that tau.
sens = []
for (model, N, alg, s) in sorted({(r["model"], r["N"], r["algorithm"], r["s"]) for r in R}):
    el = IDX.get((model, N, alg, s, "electrical", 0))
    if not el: continue
    pp = {"gpt3_175b_tp8_pp8": 8, "megatron_1t_tp8_pp32": 32}[model]; rail = N // 8; dp = rail // pp
    pick = lambda pre, tau: [IDX[k]["steady_ns"] for k in IDX if k[:4] == (model, N, alg, s) and k[4].startswith(pre) and k[5] == tau]
    static = pick("static", 0)
    for tau in (10, 1000, 10000, 50000):
        iso, ph, gr = pick("isolated", tau), pick("phase", tau), pick("shared", tau)
        if not (iso and ph): continue
        best = {"fixed fibre": min(static) if static else math.inf, "isolated PP + switched DP": min(iso),
                "shared, phase-planned": min(ph), "shared, greedy": min(gr) if gr else math.inf}
        pct = lambda v: round(100 * (v / el["steady_ns"] - 1), 2) if v < math.inf else ""
        exists = lambda radix: any(t[1] >= radix and t[2] <= tau for t in TECH)
        sens.append(dict(model=model, N=N, algorithm=alg, s=s, tau_us=tau, winner=min(best, key=best.get),
                         **{f"{k} slowdown %": pct(v) for k, v in best.items()},
                         isolated_switch_exists=exists(dp), shared_switch_exists=exists(rail)))
with (RES / "scale_tau_sensitivity.csv").open("w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(sens[0])); w.writeheader(); w.writerows(sens)

# ---------------------------------------------------------------- figures 11 and 12
FAM_STYLE = {"fixed fibre": ("#00b894", "--", "s"), "isolated PP + switched DP": ("#f2a600", "-", "o"),
             "shared, phase-planned": ("#6a4ce2", "-", "D"), "shared, greedy": ("#f47230", "-", "^"), "electrical at optical power": ("#8a8a8a", ":", "x")}
TECH_MARK = {"no switch": "s", "SiPh 32-port, 10 µs": "o", "MEMS 136-port, 10 ms": "D", "MEMS 384-port, 50 ms": "v"}
plt.rcParams.update({"font.size": 9.5, "axes.spines.top": False, "axes.spines.right": False})
for metric, fname, ylabel, title in (
        ("slowdown_vs_electrical_pct", "fig11_scale_slowdown", "Iteration time vs electrical rail Clos (%)",
         "GPT-3 175B, strong scaling (batch 1536): best radix-feasible optical design per family"),
        ("energy_vs_electrical_pct", "fig12_scale_energy", "Energy per iteration vs electrical rail Clos (%)",
         "GPT-3 175B: energy per iteration (whole node + network) of the best feasible design per family")):
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.6), sharey=False)
    for ax, s in zip(axes, (3, 8)):
        sel = [r for r in rows if r["model"] == "gpt3_175b_tp8_pp8" and r["algorithm"] == "halving_doubling" and r["s"] == s and r["feasible"]]
        # y range set by the optical families; the matched-power electrical points above it are clipped and labelled
        opt = [r[metric] for r in sel if r["family"] != "electrical at optical power"]
        top = 1.15 * max(opt); bot = min(0, min(opt)) - 0.08 * (top - min(0, min(opt)))
        for fam, (col, ls, mk) in FAM_STYLE.items():
            pts = sorted((r["N"], r[metric], r["switch"]) for r in sel if r["family"] == fam)
            if not pts: continue
            ax.plot([p[0] for p in pts], [min(p[1], top) for p in pts], color=col, ls=ls, lw=2, label=fam)
            for x, y, sw in pts:
                if y > top:
                    ax.plot([x], [top], marker="^", color=col, ms=7, zorder=4, clip_on=False)
                    ax.annotate(f"{y:.0f}%", (x, top), xytext=(0, 5), textcoords="offset points", ha="center",
                                fontsize=8, color="#555555", annotation_clip=False)
                    continue
                ax.plot([x], [y], marker=TECH_MARK.get(sw, mk), color=col, ms=6, zorder=4,
                        mec=col if sw not in TECH_MARK else "white", mew=1.5 if sw not in TECH_MARK else 1)
        ax.set_ylim(bot, top)
        ax.axvline(724, color="#bbbbbb", lw=1, ls=(0, (2, 3)))   # rail of 64 GPUs: last single-tier electrical Clos
        ax.text(700, top, "1-tier Clos ", ha="right", va="top", fontsize=7.5, color="#777777")
        ax.text(750, top, " 2-tier Clos", ha="left", va="top", fontsize=7.5, color="#777777")
        ax.axhline(0, color="#257de0", lw=1.2, alpha=0.8)
        ax.set_xscale("log", base=2); Ns = sorted({r["N"] for r in sel}); ax.set_xticks(Ns); ax.set_xticklabels([str(n) for n in Ns])
        ax.set_xlabel("GPUs (rail = N/8 GPUs; DP = N/64)"); ax.grid(axis="y", color="#eeeeee")
        ax.set_title({3: "H100-class GPUs", 8: "B200-class GPUs"}[s] + "   (0 = electrical rail Clos, 800 Gb/s per GPU)",
                     loc="left", fontsize=10, pad=16)
        if ax is axes[0]: ax.set_ylabel(ylabel)
    h, l = axes[0].get_legend_handles_labels()
    th = [plt.Line2D([], [], marker=m, color="#555555", ls="", ms=6) for m in TECH_MARK.values()]
    l = [{"electrical at optical power": "electrical Clos at the optical power (~18.5 W/GPU)",
          "shared, greedy": "shared, greedy (needs a 10 µs rail-radix switch: 256 GPUs only)"}.get(x, x) for x in l]
    fig.legend(h + th, l + list(TECH_MARK), loc="lower center", ncol=4, frameon=False, fontsize=8)
    fig.suptitle(title + " (halving-doubling DP)", x=0.01, ha="left", fontsize=10.5)
    fig.tight_layout(rect=(0, 0.13, 1, 0.94))
    for ext in ("png", "pdf"): fig.savefig(FIG / f"{fname}.{ext}", dpi=180)
    plt.close(fig)
print(json.dumps(dict(runs=len(R), convergence=len(conv), feasible_rows=len(rows)), indent=1))
