"""Calibration of the rail model against Calculon's own iteration time (A100-class, s = 1).

Same configuration Calculon was run with (calculon_models.py): TP 8, the given PP and DP, microbatch 1,
one 800 Gb/s port per GPU with 925 ns latency, ring all-reduce, no DP overlap in Calculon.
Our model overlaps gradient buckets with the backward pass, so it can be slightly faster than Calculon's
no-overlap total; the zero-cost network ('ideal') bounds it from below.
Writes results/calculon_crosscheck.csv.
"""
import csv, json, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SIM = next(p / "sim" for p in HERE.parents if (p / "sim" / "rail.py").exists()); sys.path.insert(0, str(SIM))
import fabric as F                  # noqa: E402
from rail import simulate           # noqa: E402

F.Fabric.run.__defaults__ = (1e12,)  # two 1T iterations at A100 speed exceed the default 100 s guard

rows = []
for model, g in (("gpt3_175b_tp8_pp8", 4), ("megatron_1t_tp8_pp32", 2)):
    st = json.loads((HERE / "inputs" / model / "rail_stats.json").read_text())
    N = 8 * st["pp"] * st["calculon_dp_for_total"]
    for design in ("ideal", "electrical"):
        r = simulate(dict(N=N, algorithm="ring", s=1, design=design, tau_us=0, g=g, frame=4 << 20), st)
        rows.append(dict(model=model, N=N, design=design, simulated_s=round(r["steady_ns"] / 1e9, 4),
                         calculon_s=round(st["calculon_total_time_s"], 4),
                         diff_pct=round(100 * (r["steady_ns"] / 1e9 / st["calculon_total_time_s"] - 1), 2)))
        print(rows[-1], flush=True)
with (HERE / "results" / "calculon_crosscheck.csv").open("w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
