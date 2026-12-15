"""Energy per steady-state iteration, optical vs electrical, with whole-node power.

E = T_steady * (32 * P_node + P_network). The optical design is the lowest-energy option available
with each switch technology; fixed fibre (isolation, no switch) is always available.
Network power (32 GPUs, pluggable 800G DR8 modules) from ../05_power_and_pp_workloads/results/network_power_ledger.csv:
  electrical star 1572 W, fixed fibre 512 W, shared MEMS OCS 715 W, shared SiPh OCS 618 W.
Node power per GPU: DGX max / 8 (A100 812.5 W, H100/H200 1275 W, B200 1787.5 W); GPU-only alternative 400/700/1000 W.
"""
import csv, json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
R = [json.loads(l) for l in (ROOT / "results/steady_all.jsonl").read_text().splitlines()]
T = {(r["workload"], r["algorithm"], r["s"], r["design"], r.get("tau_us")): r["steady_ns"] / 1e9 for r in R}
NODE = {1: 6500 / 8, 3: 10200 / 8, 8: 14300 / 8}; GPU_ONLY = {1: 400, 3: 700, 8: 1000}
NET = {"electrical": 1572.0, "fibre": 512.0, "MEMS": 715.3, "SiPh": 617.8}
TECH = {"SiPh thermo-optic (10 µs)": ("SiPh", 10), "MEMS (10 ms)": ("MEMS", 10000), "Slow MEMS/Polatis-class (30 ms)": ("MEMS", 30000)}
SWITCHED = ["phase_q1", "phase_q2", "shared_k0_preempt", "shared2_k0_preempt"]

rows = []
for (wl, alg, s, d, tau) in sorted(k for k in T if k[3] == "electrical"):
    t_el = T[(wl, alg, s, "electrical", None)]
    for basis, pn in (("node", NODE[s]), ("gpu_only", GPU_ONLY[s])):
        e_el = t_el * (32 * pn + NET["electrical"])
        for tech, (kind, tau_us) in TECH.items():
            opts = [(T[(wl, alg, s, d2, tau_us)] * (32 * pn + NET[kind]), d2, T[(wl, alg, s, d2, tau_us)]) for d2 in SWITCHED]
            opts += [(T[(wl, alg, s, d2, None)] * (32 * pn + NET["fibre"]), d2, T[(wl, alg, s, d2, None)]) for d2 in ("static_k1", "static_k2")]
            e, d_best, t = min(opts)
            rows.append(dict(workload=wl, algorithm=alg, s=s, power_basis=basis, technology=tech, best_design=d_best,
                             slowdown_pct=round(100 * (t / t_el - 1), 2), energy_change_pct=round(100 * (e / e_el - 1), 2)))
with (ROOT / "results/energy_steady.csv").open("w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)

summary = {}
for basis in ("node", "gpu_only"):
    for tech in TECH:
        for s in (1, 3, 8):
            sel = [r for r in rows if r["power_basis"] == basis and r["technology"] == tech and r["s"] == s]
            ch = [r["energy_change_pct"] for r in sel]
            summary[f"{basis} | {tech} | s={s}"] = dict(min=min(ch), max=max(ch), saves_in=sum(c < 0 for c in ch), of=len(ch),
                                                       designs=sorted({r["best_design"] for r in sel}))
(ROOT / "results/energy_steady_summary.json").write_text(json.dumps(summary, indent=1))
for k, v in summary.items(): print(k, v)
