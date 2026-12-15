"""Energy audit of published optical-fabric results, and of this project, with whole-node power.

Rule (same as ../05_power_and_pp_workloads, now with the whole node instead of the GPU alone):
    E_opt / E_el = (1 + x) * (P_node + P_net,opt) / (P_node + P_net,el)          per GPU
    break-even slowdown   x* = (P_net,el - P_net,opt) / (P_node + P_net,opt)
x is the iteration-time slowdown of the optical fabric relative to the electrical one.

Inputs (all per GPU)
  Opus (arXiv 2602.12521, Table 2 and Sec. 5): one GPU transceiver (10 W at 400G, 16 W at 800G)
    plus two OCS ports of 0.39 W; network power ratio EPS/Opus = 23.9x (H200, 400G) and 15.4x
    (B200, 800G; the EPS baseline there uses co-packaged optics).
  Node power: NVIDIA DGX H200 ~10.2 kW max and DGX B200 ~14.3 kW max for 8 GPUs (NVIDIA spec
    sheets); DGX A100 6.5 kW. GPU-only alternative: 700 W (H200/H100), 1000 W (B200), 400 W (A100).
    The DGX figure is a maximum, not an average, and may already include the GPU-side transceiver
    (a <=16 W double count, <1% of node power). Facility PUE multiplies both sides and cancels.
  This project: 32 GPUs on one 800G electrical star = 1572 W (49.1 W/GPU); shared SiPh OCS 618 W,
    shared MEMS OCS 715 W, static fibre 512 W (../05_power_and_pp_workloads/results/network_power_ledger.csv).
"""
import csv, json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "results"; FIG = ROOT / "figures"; OUT.mkdir(exist_ok=True); FIG.mkdir(exist_ok=True)

NODE = {"A100": 6500 / 8, "H200": 10200 / 8, "B200": 14300 / 8}       # W per GPU, DGX max
GPU = {"A100": 400, "H200": 700, "B200": 1000}                          # W, GPU TDP only

opus_opt = {"H200": 10 + 2 * 0.39, "B200": 16 + 2 * 0.39}
fabrics = {
    "Opus 3-tier rail EPS vs photonic rails, H200 400G": ("H200", 23.9 * opus_opt["H200"], opus_opt["H200"]),
    "Opus 3-tier rail EPS vs photonic rails, B200 800G": ("B200", 15.4 * opus_opt["B200"], opus_opt["B200"]),
    "This project, 1-tier 800G star vs SiPh OCS, B200": ("B200", 1572 / 32, 618 / 32),
    "This project, 1-tier 800G star vs MEMS OCS, B200": ("B200", 1572 / 32, 715 / 32),
    "This project, 1-tier 800G star vs SiPh OCS, A100": ("A100", 1572 / 32, 618 / 32),
}

# Opus's own reported slowdowns versus EPS (with provisioning), arXiv 2602.12521 Sec. 5.
OPUS_POINTS = [
    ("128 H200, Llama-80B, 100 ms OCS", "H200", 5.31),
    ("512 H200, 10 ms OCS", "H200", 6.62),
    ("256 H200 MoE, 88.9% A2A on scale-out, 1 ms", "H200", 8.1),
    ("256 H200 MoE, 88.9% A2A on scale-out, 10 ms", "H200", 22.5),
    ("512 B200, GPT-80B, 10 ms OCS", "B200", 2.49),
    ("2048 B200, 10 ms OCS", "B200", 11.22),
]


def energy_change(x_pct, node, p_el, p_opt):
    return 100 * ((1 + x_pct / 100) * (node + p_opt) / (node + p_el) - 1)


rows = []
for name, (gpu, p_el, p_opt) in fabrics.items():
    for basis, pn in (("whole node (DGX max)", NODE[gpu]), ("GPU TDP only", GPU[gpu])):
        rows.append(dict(fabric=name, gpu=gpu, power_basis=basis, p_node_w=round(pn, 1),
                         p_net_el_w=round(p_el, 1), p_net_opt_w=round(p_opt, 1),
                         network_power_saving_pct=round(100 * (1 - p_opt / p_el), 1),
                         breakeven_slowdown_pct=round(100 * (p_el - p_opt) / (pn + p_opt), 2),
                         energy_change_at_zero_slowdown_pct=round(energy_change(0, pn, p_el, p_opt), 2)))
with (OUT / "energy_breakeven_by_fabric.csv").open("w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)

points = []
for label, gpu, x in OPUS_POINTS:
    name = [n for n, v in fabrics.items() if n.startswith("Opus") and v[0] == gpu][0]
    _, p_el, p_opt = fabrics[name]
    points.append(dict(result=label, gpu=gpu, reported_slowdown_pct=x,
                       energy_change_node_pct=round(energy_change(x, NODE[gpu], p_el, p_opt), 2),
                       energy_change_gpu_only_pct=round(energy_change(x, GPU[gpu], p_el, p_opt), 2)))
with (OUT / "energy_audit_opus.csv").open("w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(points[0])); w.writeheader(); w.writerows(points)
(OUT / "energy_audit.json").write_text(json.dumps(dict(breakeven=rows, opus_points=points), indent=1))

# ---------------------------------------------------------------- figure 7
plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
fig, ax = plt.subplots(figsize=(11.5, 4.8))
series = [("Opus 3-tier rail EPS vs photonic rails, H200 400G", "#257de0", "Opus fabric, H200 (network 258 W/GPU)"),
          ("Opus 3-tier rail EPS vs photonic rails, B200 800G", "#f47230", "Opus fabric, B200 (network 258 W/GPU)"),
          ("This project, 1-tier 800G star vs SiPh OCS, B200", "#00b894", "This project, 1-tier star, B200 (49 W/GPU)")]
xs = [i / 10 for i in range(0, 251)]
for name, color, label in series:
    gpu, p_el, p_opt = fabrics[name]
    ax.plot(xs, [energy_change(x, NODE[gpu], p_el, p_opt) for x in xs], color=color, lw=2, label=label)
    xstar = 100 * (p_el - p_opt) / (NODE[gpu] + p_opt)
    ax.plot([xstar], [0], marker="o", ms=5, color=color, mec="white", mew=1.5, zorder=4)
for p in points:
    name = [n for n, _, _ in series if n.startswith("Opus") and fabrics[n][0] == p["gpu"]][0]
    color = [c for n, c, _ in series if n == name][0]
    ax.plot([p["reported_slowdown_pct"]], [p["energy_change_node_pct"]], marker="D", ms=7, color=color,
            mec="white", mew=1.5, zorder=5)
ax.axhline(0, color="#999999", lw=0.8)
SHORT = ["128 H200, Llama-80B, 100 ms", "512 H200, 10 ms", "256 H200 MoE, 1 ms",
         "256 H200 MoE, 10 ms", "512 B200, GPT-80B, 10 ms", "2048 B200, 10 ms"]
for i, p in enumerate(points, 1):
    ax.annotate(str(i), (p["reported_slowdown_pct"], p["energy_change_node_pct"]), xytext=(0, 9),
                textcoords="offset points", fontsize=8, color="#333333", ha="center", va="bottom",
                bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none"))
key = "Opus's reported results (diamonds)\n" + "\n".join(f"{i}  {t}\n     {p['reported_slowdown_pct']}% slower -> energy {p['energy_change_node_pct']:+.1f}%"
                                                for i, (t, p) in enumerate(zip(SHORT, points), 1))
fig.text(0.665, 0.5, key + "\n\nCircles: break-even slowdown.\nNode power = DGX max / 8 (H200 1275 W,\nB200 1788 W); network per Opus Table 2.",
         ha="left", va="center", fontsize=8, color="#333333", linespacing=1.45)
ax.set_xlabel("Iteration slowdown of the optical fabric vs. electrical (%)")
ax.set_ylabel("Change in energy per iteration (%)\n(whole node + network)")
ax.set_xlim(0, 25); ax.set_ylim(-17, 24); ax.grid(axis="y", color="#eeeeee")
ax.set_title("A 15-24x network-power cut is a 2-16% energy cut, and slowdown spends it", loc="left", fontsize=11)
ax.legend(frameon=False, loc="upper left", fontsize=8.5)
fig.subplots_adjust(left=0.08, right=0.64, bottom=0.13, top=0.9)
for ext in ("png", "pdf"): fig.savefig(FIG / f"fig7_energy_audit.{ext}", dpi=200)
print(json.dumps(dict(breakeven=[(r["fabric"], r["power_basis"], r["breakeven_slowdown_pct"]) for r in rows],
                      opus=[(p["result"], p["energy_change_node_pct"], p["energy_change_gpu_only_pct"]) for p in points]), indent=1))
