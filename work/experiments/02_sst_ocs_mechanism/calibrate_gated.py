"""Check instrumented optical transport against serialization + propagation."""
import os,json,subprocess
from pathlib import Path
import sys as _sys; from pathlib import Path as _Path
SIM = _Path(__file__).resolve().parents[2] / "sim"; _sys.path.insert(0, str(SIM))  # shared simulator: work/sim
from workload import Graph,check_results
root=Path(__file__).resolve().parent
os.environ["SST_LIB_PATH"]=str(root)+":"+os.environ.get("SST_LIB_PATH","")
results=[]
for size in [8192,1048576]:
 for frame in [1024,8192,65536]:
  out=root/"results"/f"instrumented_bytes{size}_frame{frame}";out.mkdir(exist_ok=True)
  g=Graph();g.add("transfer","send",0,1,size);g.save(out/"graph.csv")
  cmd=["sst",str(root/"gated_network.py"),"--","--graph",str(out/"graph.csv"),"--out",str(out),"--frame",str(frame),"--buffer","2MB"]
  (out/"command.json").write_text(json.dumps(cmd,indent=2))
  with (out/"sst.log").open("w") as f:subprocess.run(cmd,check=True,stdout=f,stderr=subprocess.STDOUT,timeout=60)
  s=check_results(out/"graph.csv",out/"task_stats.csv")
  expected=100+8*size/100
  s.update(expected_ns=expected,error_percent=100*(s["iteration_ns"]/expected-1),size_bytes=size,frame_bytes=frame)
  assert abs(s["error_percent"])<.5
  previous=json.loads((root/"results"/f"bytes{size}_frame{frame}"/"summary.json").read_text())
  assert s["iteration_ns"]==previous["iteration_ns"],"Instrumentation altered transparent timing"
  s["status"]="PASS";results.append(s)
  (out/"summary.json").write_text(json.dumps(s,indent=2));print(json.dumps(s),flush=True)
(root/"results/instrumented_calibration.json").write_text(json.dumps(results,indent=2))
