"""Native SST backlog/drain/recovery regression; fails closed on any invariant."""
import csv,json,os,subprocess,hashlib
from pathlib import Path
import sys as _sys; from pathlib import Path as _Path
SIM = _Path(__file__).resolve().parents[2] / "sim"; _sys.path.insert(0, str(SIM))  # shared simulator: work/sim
from workload import Graph,check_results
root=Path(__file__).resolve().parent
os.environ["SST_LIB_PATH"]=str(root)+":"+os.environ.get("SST_LIB_PATH","")
def rows(path):
 with path.open() as f:return [{k:(v if k=="event" else int(v)) for k,v in r.items()} for r in csv.DictReader(f)]
def run(frame,buffer,recovery,gate):
 out=root/"results"/f"gate_f{frame}_b{buffer}_r{recovery}_{int(gate)}";out.mkdir(exist_ok=True)
 g=Graph()
 for src,dst in [(0,1),(1,0),(2,3),(3,2)]:
  g.add(f"old_{src}","send",src,dst,8*1024**2)
 if gate:
  for src,dst in [(0,2),(2,0),(1,3),(3,1)]:
   g.add(f"new_{src}","send",src,dst,8*1024**2)
 g.add("unaffected","send",4,5,64*1024**2)
 g.add("compute","compute",6,ns=500000)
 g.save(out/"graph.csv")
 (out/"schedule.csv").write_text("1000,2,3,0,1\n2000000,1,0,3,2\n4000000,2,3,0,1\n")
 cmd=["sst",str(root/"gated_network.py"),"--","--graph",str(out/"graph.csv"),"--out",str(out),
      "--frame",str(frame),"--buffer",buffer,"--recovery-ns",str(recovery)]+(["--gate"] if gate else [])
 (out/"command.json").write_text(json.dumps(cmd,indent=2))
 with (out/"sst.log").open("w") as f:subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT,check=True,timeout=120)
 summary=check_results(out/"graph.csv",out/"task_stats.csv")
 traces=[rows(out/f"plane{i}.csv") for i in range(2)]
 for trace in traces:
  admitted={};received=set()
  for e in trace:
   if e["event"]=="admit":
    assert e["packet"] not in admitted
    admitted[e["packet"]]=e["bytes"]
   elif e["event"]=="tail":
    assert e["packet"] not in received and admitted[e["packet"]]==e["bytes"]
    received.add(e["packet"])
  assert set(admitted)==received,"Lost admitted packets"
  assert trace[-1]["outstanding"]==0 and trace[-1]["admitted_bytes"]==0
 if gate:
  trace=traces[0]
  closes=[i for i,e in enumerate(trace) if e["event"]=="close"]
  assert len(closes)==3
  assert trace[closes[0]]["outstanding"]>0,"Outage must occur under active backlog"
  assert sum(e["bytes"] for e in trace[:closes[0]] if e["event"]=="admit")<32*1024**2,"Need software backlog too"
  for c in closes:
   end=next(i for i in range(c+1,len(trace)) if trace[i]["event"]=="recover")
   interval=trace[c:end+1]; remap=next(e for e in interval if e["event"]=="remap")
   assert not any(e["event"]=="admit" for e in interval)
   assert remap["outstanding"]==remap["admitted_bytes"]==remap["credit_pending"]==0
   assert interval[-1]["time_ps"]-remap["time_ps"]==recovery*1000
   assert not any(e["event"] in ("switch_data","tail") and e["time_ps"]>remap["time_ps"] for e in interval)
   credits=[e["time_ps"] for e in trace[:end] if e["event"]=="credit_return" and e["time_ps"]<=remap["time_ps"]]
   if credits:assert remap["time_ps"]>=max(credits)+50000
  first=trace[closes[0]]["time_ps"];last=next(e["time_ps"] for e in trace[closes[0]:] if e["event"]=="recover")
  assert any(first<e["time_ps"]<last and e["event"]=="tail" for e in traces[1]),"Independent plane stopped"
  assert any(e["event"]=="admit" and e["time_ps"]>=2000000000 for e in trace),"Old backlog did not resume"
 with (out/"task_stats.csv").open() as f: stats=list(csv.DictReader(f))
 summary.update(frame_bytes=frame,buffer=buffer,recovery_ns=recovery,gate=gate,
   unaffected_finish_ns=float(next(r["finish_ns"] for r in stats if r["name"]=="unaffected")),
   status="PASS")
 if gate:
  close=traces[0][closes[0]];drain=next(e for e in traces[0][closes[0]:] if e["event"]=="drained")
  summary.update(first_close_outstanding=close["outstanding"],first_close_bytes=close["admitted_bytes"],
    first_drain_ns=(drain["time_ps"]-close["time_ps"])/1000)
 (out/"summary.json").write_text(json.dumps(summary,indent=2));print(json.dumps(summary),flush=True)
 return summary
results=[]
for frame in [1024,8192]:
 for buffer in ["64KiB","2MB"]:
  control=run(frame,buffer,100000,False);results.append(control)
  for recovery in [0,100000]:
   s=run(frame,buffer,recovery,True)
   assert s["unaffected_finish_ns"]==control["unaffected_finish_ns"],"Independent plane timing changed"
   results.append(s)
(root/"results/gate_validation.json").write_text(json.dumps(dict(status="PASS",cases=results),indent=2))
# Protect both established checkpoints, including every snapshotted file.
checks={}
for folder,files in json.loads((root/"preservation.json").read_text()).items():
 changed=[name for name,h in files.items() if not (root.parent/folder/name).exists() or hashlib.sha256((root.parent/folder/name).read_bytes()).hexdigest()!=h]
 checks[folder]=dict(files=len(files),changed=changed)
 assert not changed,checks
(root/"results/preservation_check.json").write_text(json.dumps(checks,indent=2))
print("PASS: all backlog, conservation, remap, credit, recovery, independence and preservation checks")
