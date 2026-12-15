"""SST cross-check of the two-iteration (steady-state) task graphs.
Run inside the course container:  cd /work/experiments/06_steady_state_controllers && python3 sst_spotcheck3.py
Reuses read-only: ../01_electrical_baseline_sst/dag (electrical star) and
../03_sst_eight_port/network.py --mode static (8 lanes, 2 fixed PP, 6 DP planes, reciprocal ring).
Writes results/sst_spotcheck3*."""
import csv, json, os, subprocess, sys, time
from pathlib import Path
from collections import defaultdict
import sys as _sys; from pathlib import Path as _Path
SIM = _Path(__file__).resolve().parents[2] / "sim"; _sys.path.insert(0, str(SIM))  # shared simulator: work/sim
from workload import check_results
from workload_multi import multi_iteration_graph, iteration_of
from steady_state import simulate

ROOT = Path(__file__).resolve().parent
STATS = json.loads((SIM / "inputs" / "calculon_gpt3_13b_800G.json").read_text())
ELEC = ROOT.parent / "01_electrical_baseline_sst/dag"
OPT = ROOT.parent / "03_sst_eight_port"
CASES = [dict(kind="electrical", workload="base", algorithm="ring", s=8, m=16),
         dict(kind="electrical", workload="pp8", algorithm="halving_doubling", s=8, m=32),
         dict(kind="optical_static_reciprocal", workload="base", algorithm="ring", s=8, m=16)]
only = sys.argv[1:]
rows = json.loads((ROOT / "results/sst_spotcheck3.json").read_text()) if (ROOT / "results/sst_spotcheck3.json").exists() else []
for i, c in enumerate(CASES):
    if only and str(i) not in only: continue
    out = ROOT / "results/sst_spotcheck3" / f'{c["kind"]}_{c["workload"]}_{c["algorithm"]}_s{c["s"]}'
    out.mkdir(parents=True, exist_ok=True)
    multi_iteration_graph(c["workload"], STATS, c["algorithm"], s=c["s"], m=c["m"], iterations=2).save(out / "graph.csv")
    env = os.environ.copy()
    if c["kind"] == "electrical":
        env["SST_LIB_PATH"] = f"{ELEC}:" + env.get("SST_LIB_PATH", "")
        cmd = ["sst", str(ELEC / "network.py"), "--", "--nodes", "32", "--rate", "800", "--event-bytes", "65536",
               "--graph", str(out / "graph.csv"), "--out", str(out)]
        design = "electrical"
    else:
        env["SST_LIB_PATH"] = f"{OPT}:" + env.get("SST_LIB_PATH", "")
        cmd = ["sst", str(OPT / "network.py"), "--", "--graph", str(out / "graph.csv"), "--out", str(out),
               "--algorithm", "ring", "--mode", "static", "--frame", "65536", "--buffer", "64KiB",
               "--hold-ns", "1000000", "--recovery-ns", "100000", "--until-ns", "14000000000"]
        design = "static_k1_recip"
    (out / "command.json").write_text(json.dumps(cmd, indent=1)); t0 = time.monotonic()
    with (out / "sst.log").open("w") as f:
        subprocess.run(cmd, env=env, stdout=f, stderr=subprocess.STDOUT, check=True, timeout=3000)
    sst = check_results(out / "graph.csv", out / "task_stats.csv")
    ends = defaultdict(float)
    for r in csv.DictReader(open(out / "task_stats.csv")):
        it = iteration_of(r["name"]); ends[it] = max(ends[it], float(r["finish_ns"]))
    sst_steady = ends[1] - ends[0]
    case = dict(workload=c["workload"], algorithm=c["algorithm"], s=c["s"], m=c["m"])
    if design == "static_k1_recip":
        # sim3 has no reciprocal design; build it through the decision-map Fabric options directly.
        from fabric import Fabric
        from workload_pp import workload_shape
        g = multi_iteration_graph(c["workload"], STATS, c["algorithm"], s=c["s"], m=c["m"], iterations=2)
        fab = Fabric("optical", k=1, policy="static", dp_pattern="ring", reciprocal_ring=True, frame=65536)
        fab.load_graph(g); fab.run(); fab.check()
        pe = defaultdict(float)
        for t in fab.tasks: pe[iteration_of(t["name"])] = max(pe[iteration_of(t["name"])], t["finish"])
        py_steady = pe[1] - pe[0]
    else:
        py_steady = simulate(dict(case, design=design, frame=65536))["steady_ns"]
    ideal = simulate(dict(case, design="ideal"))["steady_ns"]
    row = dict(c, sst_steady_ms=sst_steady / 1e6, python_steady_ms=py_steady / 1e6,
               difference_percent=100 * (py_steady / sst_steady - 1),
               sst_exposed_ms=(sst_steady - ideal) / 1e6, python_exposed_ms=(py_steady - ideal) / 1e6,
               exposed_difference_percent=100 * ((py_steady - ideal) / (sst_steady - ideal) - 1),
               sst_iteration_ends_ms=[ends[0] / 1e6, ends[1] / 1e6], sst_tasks=sst["tasks"],
               sst_wall_s=time.monotonic() - t0, dependency_checks=sst["dependency_checks"])
    rows = [r for r in rows if not (r["kind"] == c["kind"] and r["workload"] == c["workload"] and r["algorithm"] == c["algorithm"])]
    rows.append(row); print(json.dumps(row), flush=True)
    (ROOT / "results/sst_spotcheck3.json").write_text(json.dumps(rows, indent=1))
print("SST SPOT-CHECK 3 COMPLETE")
