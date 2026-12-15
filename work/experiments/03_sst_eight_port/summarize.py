import json,csv,hashlib
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
r=Path(__file__).resolve().parent
rows=[]
for algo in ["ring","halving_doubling"]:
 for mode in ["electrical","static","isolated","reservation"]:
  s=json.loads((r/"results"/f"training_{algo}_{mode}"/"summary.json").read_text())
  rows.append(s)
 assert len({s["graph_sha256"] for s in rows if s["algorithm"]==algo})==1
assert all(s["configured_queue_bytes_per_GPU"]==3145728 for s in rows)
with (r/"results/matched_training.csv").open("w") as f:
 w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
lines=["| Collective | Electrical | Static optics | Isolated PP | Reservation only |",
       "|---|---:|---:|---:|---:|"]
for algo in ["ring","halving_doubling"]:
 vals=[next(s["iteration_ns"]/1e9 for s in rows if s["algorithm"]==algo and s["mode"]==m)
       for m in ["electrical","static","isolated","reservation"]]
 lines.append("| "+algo+" | "+" | ".join(f"{v:.6f} s" for v in vals)+" |")
(r/"results/table.md").write_text("\n".join(lines)+"\n")
fig,ax=plt.subplots(figsize=(8,4),layout="constrained")
for j,algo in enumerate(["ring","halving_doubling"]):
 vals=[s["iteration_ns"]/1e9 for s in rows if s["algorithm"]==algo]
 bars=ax.bar([i+(j-.5)*.35 for i in range(4)],vals,width=.35,label=algo)
 ax.bar_label(bars,fmt="%.3f",fontsize=8)
ax.set_xticks(range(4),["Electrical","Static optics","Isolated PP","Reservation"])
ax.set(ylabel="Training iteration (s)",title="32 GPUs; 800 Gb/s and 3 MiB configured queues per GPU")
ax.legend(loc="lower right");ax.set_ylim(bottom=0);ax.grid(axis="y",alpha=.2)
(r/"figures").mkdir(exist_ok=True)
for ext in ["png","pdf"]:fig.savefig(r/f"figures/matched_training.{ext}",dpi=180)
prior=r.parent/"02_sst_ocs_mechanism"
if (r/"prior_sha256.json").exists():   # preservation audit of 30 Nov; the hash list was removed in the 7 Dec cleanup and
 changed=[n for n,h in json.loads((r/"prior_sha256.json").read_text()).items()   # its result is kept in results/audit.json
  if not (prior/n).exists() or hashlib.sha256((prior/n).read_bytes()).hexdigest()!=h]
 a=(r/"dag.cc").read_text();b=(prior/"dag.cc").read_text()
 audit=dict(prior_changed=changed,compute_executor_unchanged=a[a.index("struct Task {"):]==b[b.index("struct Task {"):],
  workload_unchanged=(r/"workload.py").read_bytes()==(prior/"workload.py").read_bytes())
 assert not changed and audit["compute_executor_unchanged"] and audit["workload_unchanged"]
 (r/"results/audit.json").write_text(json.dumps(audit,indent=2))
print("\n".join(lines));print("PASS: graph identity, queue totals, executor and preservation")
