"""Test whether the stock course controller alone enforces a blackout."""
import os,json,subprocess
from pathlib import Path
import sys as _sys; from pathlib import Path as _Path
SIM = _Path(__file__).resolve().parents[2] / "sim"; _sys.path.insert(0, str(SIM))  # shared simulator: work/sim
from workload import Graph,check_results
r=Path(__file__).resolve().parent;o=r/"results/blackout_probe";o.mkdir(exist_ok=True)
os.environ["SST_LIB_PATH"]=str(r)+":"+os.environ.get("SST_LIB_PATH","")
(o/"schedule.csv").write_text("time_ns,matching\n1000,0-2;1-3\n")
g=Graph();g.add("bulk","send",0,1,1048576);g.save(o/"graph.csv")
cmd=["sst",str(r/"network.py"),"--","--graph",str(o/"graph.csv"),"--out",str(o),"--blackout-probe"]
(o/"command.json").write_text(json.dumps(cmd,indent=2))
with (o/"sst.log").open("w") as f:subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT,check=True,timeout=60)
s=check_results(o/"graph.csv",o/"task_stats.csv")
s.update(request_ns=1000,configured_reconfiguration_ns=100000,new_mapping_earliest_ns=101000)
# Bulk cannot finish at ~84 us if injection stops at 1 us and remains blocked.
s["blackout_enforced"]=not (1000<s["iteration_ns"]<101000)
s["status"]="PASS" if s["blackout_enforced"] else "BLOCKED"
(o/"summary.json").write_text(json.dumps(s,indent=2));print(json.dumps(s,indent=2))
assert s["blackout_enforced"],"Stock controller delay does not enforce blackout. Do not run dynamic comparisons."
