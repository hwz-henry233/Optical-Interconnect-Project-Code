"""SST cross-checks of the Python fabric model at high communication intensity.

Run INSIDE the course Docker container (needs `sst`):
    cd /work/experiments/04_decision_map && python3 sst_spotcheck.py

Reuses, read-only, the SST components of two earlier checkpoints:
  electrical star : ../01_electrical_baseline_sst/dag/network.py  (+ its libproject_a_dag.so)
  8-port optical  : ../03_sst_eight_port/network.py --mode static (+ its library)
Only this folder's results/sst_spotcheck/ is written. Each case is also simulated with the
Python model and the difference recorded in results/sst_spotcheck.json.
"""
import json, os, subprocess, time
from pathlib import Path
import sys as _sys; from pathlib import Path as _Path
SIM = _Path(__file__).resolve().parents[2] / "sim"; _sys.path.insert(0, str(SIM))  # shared simulator: work/sim
from workload import check_results
from workload_scaled import training_graph_scaled
from sim import simulate

ROOT = Path(__file__).resolve().parent
STATS = json.loads((SIM / "inputs" / "calculon_gpt3_13b_800G.json").read_text())
ELEC = ROOT.parent / "01_electrical_baseline_sst/dag"
OPT = ROOT.parent / "03_sst_eight_port"
CASES = [
    dict(kind="electrical", algorithm="halving_doubling", s=8, m=16),
    dict(kind="electrical", algorithm="ring", s=8, m=4),
    dict(kind="electrical", algorithm="halving_doubling", s=3, m=16),
    dict(kind="optical_static_reciprocal", algorithm="ring", s=8, m=16),
]
rows = []
for c in CASES:
    out = ROOT / "results/sst_spotcheck" / f'{c["kind"]}_{c["algorithm"]}_s{c["s"]}_m{c["m"]}'
    out.mkdir(parents=True, exist_ok=True)
    training_graph_scaled(STATS, c["algorithm"], s=c["s"], microbatches=c["m"]).save(out / "graph.csv")
    env = os.environ.copy()
    if c["kind"] == "electrical":
        env["SST_LIB_PATH"] = f"{ELEC}:" + env.get("SST_LIB_PATH", "")
        cmd = ["sst", str(ELEC / "network.py"), "--", "--nodes", "32", "--rate", "800", "--event-bytes", "65536",
               "--graph", str(out / "graph.csv"), "--out", str(out)]
        py = dict(design="electrical", algorithm=c["algorithm"], s=c["s"], m=c["m"])
    else:
        env["SST_LIB_PATH"] = f"{OPT}:" + env.get("SST_LIB_PATH", "")
        cmd = ["sst", str(OPT / "network.py"), "--", "--graph", str(out / "graph.csv"), "--out", str(out),
               "--algorithm", "ring", "--mode", "static", "--frame", "65536", "--buffer", "64KiB",
               "--hold-ns", "1000000", "--recovery-ns", "100000", "--until-ns", "7000000000"]
        py = dict(design="static_k1_recip", algorithm="ring", s=c["s"], m=c["m"])
    (out / "command.json").write_text(json.dumps(cmd, indent=1))
    t0 = time.monotonic()
    with (out / "sst.log").open("w") as f:
        subprocess.run(cmd, env=env, stdout=f, stderr=subprocess.STDOUT, check=True, timeout=1200)
    sst = check_results(out / "graph.csv", out / "task_stats.csv")
    p = simulate(py)
    ideal = simulate(dict(design="ideal", algorithm=c["algorithm"], s=c["s"], m=c["m"]))["iteration_ns"]
    row = dict(c, sst_iteration_s=sst["iteration_ns"] / 1e9, python_iteration_s=p["iteration_ns"] / 1e9,
               difference_percent=100 * (p["iteration_ns"] / sst["iteration_ns"] - 1),
               sst_exposed_ms=(sst["iteration_ns"] - ideal) / 1e6, python_exposed_ms=(p["iteration_ns"] - ideal) / 1e6,
               exposed_difference_percent=100 * ((p["iteration_ns"] - ideal) / (sst["iteration_ns"] - ideal) - 1),
               sst_wall_s=time.monotonic() - t0, dependency_checks=sst["dependency_checks"])
    rows.append(row); print(json.dumps(row), flush=True)
    (ROOT / "results/sst_spotcheck.json").write_text(json.dumps(rows, indent=1))
print("SST SPOT-CHECK COMPLETE")
