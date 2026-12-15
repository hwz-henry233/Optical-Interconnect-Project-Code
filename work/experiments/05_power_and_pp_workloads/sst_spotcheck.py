"""SST cross-check of the two new task graphs (pp8, interleaved) on the SST electrical star.
Run inside the course container:  cd /work/experiments/05_power_and_pp_workloads && python3 sst_spotcheck2.py
Reuses ../01_electrical_baseline_sst/dag (read-only); writes results/sst_spotcheck2*."""
import json, os, subprocess, time
from pathlib import Path
import sys as _sys; from pathlib import Path as _Path
SIM = _Path(__file__).resolve().parents[2] / "sim"; _sys.path.insert(0, str(SIM))  # shared simulator: work/sim
from workload import check_results
from workload_pp import build_graph
from single_iteration import simulate

ROOT = Path(__file__).resolve().parent
STATS = json.loads((SIM / "inputs" / "calculon_gpt3_13b_800G.json").read_text())
ELEC = ROOT.parent / "01_electrical_baseline_sst/dag"
rows = []
for wl, m, alg in [("pp8", 32, "halving_doubling"), ("interleaved", 16, "halving_doubling"), ("interleaved", 16, "ring")]:
    out = ROOT / "results/sst_spotcheck2" / f"electrical_{wl}_{alg}_s8"; out.mkdir(parents=True, exist_ok=True)
    build_graph(wl, STATS, alg, s=8, m=m).save(out / "graph.csv")
    env = os.environ.copy(); env["SST_LIB_PATH"] = f"{ELEC}:" + env.get("SST_LIB_PATH", "")
    cmd = ["sst", str(ELEC / "network.py"), "--", "--nodes", "32", "--rate", "800", "--event-bytes", "65536",
           "--graph", str(out / "graph.csv"), "--out", str(out)]
    (out / "command.json").write_text(json.dumps(cmd, indent=1)); t0 = time.monotonic()
    with (out / "sst.log").open("w") as f:
        subprocess.run(cmd, env=env, stdout=f, stderr=subprocess.STDOUT, check=True, timeout=1200)
    sst = check_results(out / "graph.csv", out / "task_stats.csv")
    case = dict(workload=wl, algorithm=alg, s=8, m=m)
    py = simulate(dict(case, design="electrical", frame=65536))["iteration_ns"]
    ideal = simulate(dict(case, design="ideal"))["iteration_ns"]
    row = dict(case, sst_iteration_s=sst["iteration_ns"] / 1e9, python_iteration_s=py / 1e9,
               difference_percent=100 * (py / sst["iteration_ns"] - 1),
               sst_exposed_ms=(sst["iteration_ns"] - ideal) / 1e6, python_exposed_ms=(py - ideal) / 1e6,
               exposed_difference_percent=100 * ((py - ideal) / (sst["iteration_ns"] - ideal) - 1),
               sst_tasks=sst["tasks"], sst_wall_s=time.monotonic() - t0, dependency_checks=sst["dependency_checks"])
    rows.append(row); print(json.dumps(row), flush=True)
    (ROOT / "results/sst_spotcheck2.json").write_text(json.dumps(rows, indent=1))
print("SST SPOT-CHECK 2 COMPLETE")
