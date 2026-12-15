import os,json,csv,time,subprocess,hashlib
from pathlib import Path
import sys as _sys; from pathlib import Path as _Path
SIM = _Path(__file__).resolve().parents[2] / "sim"; _sys.path.insert(0, str(SIM))  # shared simulator: work/sim
from workload import training_graph,check_results
r=Path(__file__).resolve().parent;b=r.parent/"01_electrical_baseline_sst"
env=os.environ.copy();env["SST_LIB_PATH"]=str(b/"dag")+":"+env.get("SST_LIB_PATH","")
stats=json.loads((b/"results/tail-calibrated/calculon_800G.json").read_text())
rows=[]
for algo in ["ring","halving_doubling"]:
 out=r/"results"/f"training_{algo}_electrical";out.mkdir(exist_ok=True)
 training_graph(stats,algo).save(out/"graph.csv")
 cmd=["sst",str(r/"electrical_matched.py"),"--","--graph",str(out/"graph.csv"),"--out",str(out),
      "--rate","800","--event-bytes","65536"]
 (out/"command.json").write_text(json.dumps(cmd,indent=2));start=time.monotonic()
 with (out/"sst.log").open("w") as f:subprocess.run(cmd,env=env,stdout=f,stderr=subprocess.STDOUT,check=True,timeout=600)
 s=check_results(out/"graph.csv",out/"task_stats.csv")
 s.update(algorithm=algo,mode="electrical",ports_per_GPU=1,port_Gbps=800,
   buffer_per_queue_bytes=786432,configured_queue_bytes_per_GPU=3145728,frame_bytes=65536,
   hold_ns=0,recovery_ns=0,graph_sha256=hashlib.sha256((out/"graph.csv").read_bytes()).hexdigest(),
   wall_seconds=time.monotonic()-start)
 (out/"summary.json").write_text(json.dumps(s,indent=2));rows.append(s);print(json.dumps(s),flush=True)
(r/"results/electrical_matched.json").write_text(json.dumps(rows,indent=2))
