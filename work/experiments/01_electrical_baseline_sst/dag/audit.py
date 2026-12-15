"""Recheck saved evidence without rerunning SST or modifying original results."""
import csv
import hashlib
import json
import math
from pathlib import Path
import sys as _sys; from pathlib import Path as _Path
SIM = _Path(__file__).resolve().parents[3] / "sim"; _sys.path.insert(0, str(SIM))  # shared simulator: work/sim
from workload import check_results

root = Path(__file__).resolve().parent.parent
def rows(path):
    with path.open() as f:
        return list(csv.DictReader(f))
def close(a, b, tol=0.002):
    assert math.isclose(float(a), float(b), rel_tol=1e-12, abs_tol=tol), (a, b)
report = {"scope": "saved-result consistency and independent traffic/accounting checks",
          "saved_dag_cases": [], "fresh_reruns": []}
for p in sorted((root/"results/dag").glob("*/summary.json")):
    s = json.loads(p.read_text())
    checked = check_results(p.parent/"graph.csv", p.parent/"task_stats.csv")
    for key, value in checked.items():
        if isinstance(value, (float, int)): close(value, s[key])
        else: assert value == s[key]
    graph = rows(p.parent/"graph.csv")
    if p.parent.name.startswith("training_"):
        pp = sum(int(t["bytes"]) for t in graph if t["name"].startswith("pp"))
        dp = sum(int(t["bytes"]) for t in graph if t["name"].startswith("dp") and t["type"]=="send")
        # 8 replicas * 3 boundaries * 16 microbatches * forward/backward.
        assert pp == 8*3*16*2*(2048*5140*2) == 16169041920
        # 32 ranks * 10 buckets * 2*(8-1)/8 collective expansion.
        assert dp == 32*10*633289120*14//8 == 354641907200
        byname = {t["name"]: t for t in graph}
        byid = {t["id"]: t for t in graph}
        for t in graph:
            if t["name"].startswith("dp") and "_step0_send" in t["name"]:
                stage = int(t["name"].split("_")[1][1:])
                block = int(t["name"].split("_")[2][1:])
                assert int(t["rank"]) % 4 == stage
                assert [byid[d]["name"] for d in t["deps"].split(";")] == [f'B_r{t["rank"]}_m15_b{block}']
        assert sum(t["name"].startswith("optimizer_") for t in graph) == 32
    else:
        error = 100*(s["iteration_ns"]/s["analytical_ns"]-1)
        close(error, s["error_percent"], 1e-10)
        assert abs(error) < 0.5
    report["saved_dag_cases"].append(p.parent.name)
assert len(report["saved_dag_cases"]) == 19

for p in sorted((root/"results/audit-20261128").glob("*/summary.json")):
    old = root/"results/dag"/p.parent.name
    a = json.loads(p.read_text()); b = json.loads((old/"summary.json").read_text())
    check_results(p.parent/"graph.csv", p.parent/"task_stats.csv")
    for key in b:
        if key != "wall_seconds": assert a[key] == b[key], (p, key)
    for name in ["graph.csv", "task_stats.csv"]:
        assert (p.parent/name).read_bytes() == (old/name).read_bytes(), (p, name)
    report["fresh_reruns"].append(p.parent.name)
assert len(report["fresh_reruns"]) == 11

network = rows(root/"results/tail-calibrated/network_summary.csv")
assert len(network)==16
for r in network:
    factor = 31 if r["case"].startswith("incast") else 1
    expected = 925+8*int(r["size_bytes"])*factor/int(r["rate_Gbps"])
    close(expected,r["ideal_L_plus_S_over_R_ns"])
    err=100*(float(r["max_fct_ns"])/expected-1)
    close(err,r["difference_percent"],1e-9)
    assert abs(err)<0.5
report["saved_network_checks"]=16
report["network_max_error_percent"]=max(abs(float(r["difference_percent"])) for r in network)

for r in rows(root/"baseline_summary.csv"):
    name=f'training_{r["algorithm"]}_{r["rate_Gbps"]}G_event{r["event_bytes"]}'
    s=json.loads((root/"results/dag"/name/"summary.json").read_text())
    close(r["iteration_seconds"],s["iteration_ns"]/1e9,1e-12)
    assert int(r["send_bytes"])==s["send_bytes"]
    assert int(r["tasks"])==s["tasks"]
for r in rows(root/"convergence_summary.csv"):
    sizes={32768,131072,524288}
    values=[json.loads((root/"results/dag"/f'training_{r["algorithm"]}_{r["rate_Gbps"]}G_event{n}'/"summary.json").read_text())["iteration_ns"] for n in sizes]
    close(r["spread_percent"],100*(max(values)-min(values))/min(values),1e-10)

ledger=json.loads((root/"power_ledger.json").read_text())
for r in ledger:
    k=r["k"]
    assert r["ocs_endpoint_ports"]+r["fixed_endpoint_ports"]+r["unused_installed_ports"]==256
    expected_laser=4*(32*(8-2*k)*10**(6.8/10)*1e-3+48*k*10**(-4/10)*1e-3)/0.2
    close(r["laser_electric_W"],expected_laser,1e-10)
    close(r["modeled_subtotal_W"],expected_laser+(256-16*k)*100e9*1.5e-12+(8-2*k)*1.9,1e-10)
    assert r["system_total_W"] is None and r["unresolved_auxiliary_W"] is None
report["power_ledger"]="arithmetic consistent; total system power remains unresolved"
report["source_sha256"]={str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest()
    for p in sorted((root/"dag").glob("*")) if p.suffix in [".py",".cc"] or p.name=="Makefile"}
report["status"]="PASS"
out=root/"results/audit-20261128/audit_summary.json"
out.write_text(json.dumps(report,indent=2)+"\n")
print(json.dumps(report,indent=2))
