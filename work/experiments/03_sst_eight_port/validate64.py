import os,json,subprocess,csv
from pathlib import Path
import sys as _sys; from pathlib import Path as _Path
SIM = _Path(__file__).resolve().parents[2] / "sim"; _sys.path.insert(0, str(SIM))  # shared simulator: work/sim
from workload import Graph,check_results
r=Path(__file__).resolve().parent
os.environ["SST_LIB_PATH"]=str(r)+":"+os.environ.get("SST_LIB_PATH","")
results=[]
for mode in ["static","isolated","reservation"]:
 out=r/"results"/("validate64_"+mode);out.mkdir(exist_ok=True)
 g=Graph();g.add("PP","send",0,1,8*1024**2);g.add("DP","send",0,4,8*1024**2)
 g.add("compute","compute",0,ns=100000)
 g.save(out/"graph.csv")
 cmd=["sst",str(r/"network.py"),"--","--graph",str(out/"graph.csv"),"--out",str(out),
 "--mode",mode,"--hold-ns","100000","--recovery-ns","20000","--until-ns","2000000","--frame","65536","--trace"]
 with (out/"sst.log").open("w") as f:subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT,check=True,timeout=120)
 s=check_results(out/"graph.csv",out/"task_stats.csv")
 stats=list(csv.DictReader((out/"task_stats.csv").open()))
 s.update(mode=mode,PP_ns=float(stats[0]["finish_ns"]),DP_ns=float(stats[1]["finish_ns"]))
 traces=[]
 for lane in range(8):
  trace=list(csv.DictReader((out/f"plane{lane}.csv").open()));traces.append(trace)
  active={};seen=set();closed=False
  for e in trace:
   if e["event"]=="close":closed=True
   if e["event"]=="recover":closed=False
   if e["event"]=="admit":
    assert not closed;assert e["packet"] not in seen;seen.add(e["packet"]);active[e["packet"]]=e["bytes"]
   if e["event"]=="tail":assert active.pop(e["packet"])==e["bytes"]
   if e["event"]=="remap":assert all(int(e[k])==0 for k in ["outstanding","admitted_bytes","credit_pending"])
  assert not active
 assert sum(int(e["bytes"]) for trace in traces for e in trace if e["event"]=="tail")==16*1024**2
 if mode=="static":
  assert abs(s["PP_ns"]/(100+8*8*1024**2/100)-1)<.005
  assert abs(s["DP_ns"]/(100+8*8*1024**2/300)-1)<.01
 if mode=="isolated":
  assert s["PP_ns"]==results[0]["PP_ns"]
  assert any(e["event"]=="tail" and 110000000<int(e["time_ps"])<120000000 for e in traces[0])
 if mode=="reservation":assert s["PP_ns"]>results[0]["PP_ns"]
 s["status"]="PASS";results.append(s);print(json.dumps(s),flush=True)
 (out/"summary.json").write_text(json.dumps(s,indent=2))
(r/"results/validation64.json").write_text(json.dumps(results,indent=2))
