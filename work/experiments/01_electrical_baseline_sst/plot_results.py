"""Plot canonical results. Run with Python 3 and matplotlib; no SST rerun."""
import csv
import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

root=Path(__file__).resolve().parent
out=root/"figures"
out.mkdir(exist_ok=True)
def read(name):
    with (root/name).open() as f: return list(csv.DictReader(f))
plt.rcParams.update({"font.size":11,"axes.spines.top":False,"axes.spines.right":False,
                     "savefig.dpi":180,"font.family":"DejaVu Sans"})
def save(fig,name):
    fig.savefig(out/(name+".png"),bbox_inches="tight")
    fig.savefig(out/(name+".pdf"),bbox_inches="tight")
    plt.close(fig)

rows=read("baseline_summary.csv")
assert len(rows)==4
fig,ax=plt.subplots(figsize=(8,4.8))
for i,(alg,label,color) in enumerate([("ring","Ring","#2563a6"),("halving_doubling","Halving–doubling","#ca6b28")]):
    vals=[]
    for rate in [400,800]:
        r=next(r for r in rows if r["algorithm"]==alg and int(r["rate_Gbps"])==rate)
        s=json.loads((root/"results/dag"/f"training_{alg}_{rate}G_event32768"/"summary.json").read_text())
        value=float(r["iteration_seconds"])
        assert abs(value-s["iteration_ns"]/1e9)<1e-10
        vals.append(value)
    bars=ax.bar([x+(i-.5)*.34 for x in range(2)],vals,.34,label=label,color=color)
    ax.bar_label(bars,labels=[f"{v:.6f} s" for v in vals],padding=5,fontsize=10)
ax.set(xticks=[0,1],xticklabels=["400 Gb/s","800 Gb/s"],ylim=(0,6),
       ylabel="Simulated iteration time (s)",xlabel="Bandwidth per GPU",
       title="Electrical baseline: complete training iteration")
ax.legend(loc="lower right")
ax.grid(axis="y",alpha=.2);ax.set_axisbelow(True)
fig.text(.12,.01,"32 GPUs · PP=4, DP=8 · 16 microbatches/replica · 32 KiB events\nModel results; zero-based axis. Optical comparison is pending.",fontsize=9)
fig.subplots_adjust(bottom=.22)
save(fig,"baseline_comparison")

labels={"tiny":"Transfer → dependent compute","serial":"Serial GPU compute",
"tiny_pp_dp":"Tiny pipeline + data parallel",
"ring_reduce0":"Ring: zero reduction cost","ring_reduce100":"Ring: 100 ns/reduction",
"halving_doubling_reduce0":"Halving–doubling: zero reduction cost",
"halving_doubling_reduce100":"Halving–doubling: 100 ns/reduction"}
rows=read("calibration_summary.csv")
rows.sort(key=lambda r: list(labels).index(r["case"]))
errors=[]
for r in rows:
    v=abs(100*(float(r["simulated_ns"])/float(r["analytical_ns"])-1))
    assert abs(v-abs(float(r["error_percent"])))<1e-9 and v<.5
    errors.append(v)
fig,ax=plt.subplots(figsize=(9,4.8))
ax.barh(range(len(rows)),errors,color="#2563a6")
for i,v in enumerate(errors): ax.text(v+.007,i,f"{v:.6f}%",va="center",fontsize=9)
ax.axvline(.5,color="#b53135",linestyle="--",label="Acceptance tolerance: 0.5%")
ax.set(yticks=range(len(rows)),yticklabels=[labels[r["case"]] for r in rows],
       xlim=(0,.58),xlabel="Absolute relative timing error (%)",
       title="DAG calibration against analytical timing")
ax.invert_yaxis();ax.legend(loc="lower right",fontsize=9)
ax.grid(axis="x",alpha=.2);ax.set_axisbelow(True)
fig.text(.02,.01,"Seven checks; maximum error 0.08722%. This validates timing rules, not real GPU hardware.",fontsize=9)
fig.tight_layout(rect=(0,.05,1,1))
save(fig,"calibration_error")
print("Saved figures/baseline_comparison and figures/calibration_error as PNG and PDF.")
