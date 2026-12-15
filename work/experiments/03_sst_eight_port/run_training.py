"""Matched optical controls. Run only after validate.py succeeds."""
import os,json,subprocess,time,csv,hashlib
from pathlib import Path
import sys as _sys; from pathlib import Path as _Path
SIM = _Path(__file__).resolve().parents[2] / "sim"; _sys.path.insert(0, str(SIM))  # shared simulator: work/sim
from workload import training_graph,check_results
r=Path(__file__).resolve().parent
assert len(json.loads((r/"results/validation.json").read_text()))==3
os.environ["SST_LIB_PATH"]=str(r)+":"+os.environ.get("SST_LIB_PATH","")
stats=json.loads((r.parent/"01_electrical_baseline_sst/results/tail-calibrated/calculon_800G.json").read_text())
rows=[]
for algorithm in ["ring","halving_doubling"]:
 for mode in ["static","isolated","reservation"]:
  out=r/"results"/f"training_{algorithm}_{mode}";out.mkdir(exist_ok=True)
  g=training_graph(stats,algorithm);g.save(out/"graph.csv")
  cmd=["sst",str(r/"network.py"),"--","--graph",str(out/"graph.csv"),"--out",str(out),
       "--algorithm",algorithm,"--mode",mode,"--frame","65536","--buffer","64KiB",
       "--hold-ns","1000000","--recovery-ns","100000","--until-ns","7000000000"]
  (out/"command.json").write_text(json.dumps(cmd,indent=2))
  start=time.monotonic()
  with (out/"sst.log").open("w") as f:subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT,check=True,timeout=900)
  s=check_results(out/"graph.csv",out/"task_stats.csv")
  s.update(algorithm=algorithm,mode=mode,ports_per_GPU=8,port_Gbps=100,
    buffer_per_queue_bytes=65536,configured_queue_bytes_per_GPU=48*65536,
    frame_bytes=65536,hold_ns=1000000,recovery_ns=100000,
    graph_sha256=hashlib.sha256((out/"graph.csv").read_bytes()).hexdigest(),
    wall_seconds=time.monotonic()-start)
  assert s["iteration_ns"]<7000000000,"Extend controller schedule before accepting result"
  (out/"summary.json").write_text(json.dumps(s,indent=2));print(json.dumps(s),flush=True);rows.append(s)
  with (r/"results/matched_training.csv").open("w") as f:
   w=csv.DictWriter(f,fieldnames=list(s));w.writeheader();w.writerows(rows)
for algo in ["ring","halving_doubling"]:
 assert len({s["graph_sha256"] for s in rows if s["algorithm"]==algo})==1
print("PASS: six matched optical runs; identical graph within each algorithm")
