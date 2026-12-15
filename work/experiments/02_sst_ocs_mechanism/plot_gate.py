"""Plot saved native-SST traces; no rerun required."""
import csv,json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
root=Path(__file__).resolve().parent
figdir=root/"figures";figdir.mkdir(exist_ok=True)
case=root/"results/gate_f8192_b2MB_r100000_1"
fig,(ax,bx)=plt.subplots(2,1,figsize=(9,7),layout="constrained")
events={}
for plane,label in [(0,"Reconfigured plane"),(1,"Independent plane")]:
 t=[];y=[]
 with (case/f"plane{plane}.csv").open() as f:
  for r in csv.DictReader(f):
   us=int(r["time_ps"])/1e6
   if us>350:break
   t.append(us);y.append(int(r["admitted_bytes"])/1024**2)
   if plane==0 and r["event"] in ("close","drained","recover"):events[r["event"]]=us
 ax.step(t,y,where="post",label=label,linewidth=1.3)
ax.axvspan(events["close"],events["drained"],color="orange",alpha=.2,label="Drain old traffic")
ax.axvspan(events["drained"],events["recover"],color="gray",alpha=.2,label="100 µs recovery")
ax.set(xlabel="Simulated time (µs)",ylabel="Admitted bytes awaiting tails (MiB)",
 title="Injection closes at 1 µs; admitted traffic drains before remapping",xlim=(0,350))
ax.legend(fontsize=8,loc="upper right");ax.grid(alpha=.2)
data=json.loads((root/"results/gate_validation.json").read_text())["cases"]
for j,frame in enumerate([1024,8192]):
 vals=[next(r["first_drain_ns"]/1000 for r in data if r["gate"] and r["frame_bytes"]==frame and r["buffer"]==b and r["recovery_ns"]==100000) for b in ["64KiB","2MB"]]
 bars=bx.bar([i+(j-.5)*.32 for i in range(2)],vals,width=.32,label=f"{frame//1024} KiB frame")
 bx.bar_label(bars,fmt="%.3f µs",fontsize=9,padding=3)
bx.set_xticks([0,1],["64 KiB per queue","2 MB per queue"])
bx.set(ylabel="Drain time (µs)",title="Larger admission buffers lengthen interruption",ylim=(0,190))
bx.legend();bx.grid(axis="y",alpha=.2)
for ext in ["png","pdf"]:fig.savefig(figdir/f"gate_validation.{ext}",dpi=180)
with (root/"results/drain_summary.csv").open("w") as f:
 w=csv.DictWriter(f,fieldnames=["frame_bytes","buffer","recovery_ns","first_close_outstanding","first_close_bytes","first_drain_ns"])
 w.writeheader()
 for r in data:
  if r["gate"]:w.writerow({k:r[k] for k in w.fieldnames})
print("Saved figures/gate_validation.png and .pdf, results/drain_summary.csv")
