import argparse
import json
import os
from pathlib import Path
import subprocess
import time
import sys as _sys; from pathlib import Path as _Path
SIM = _Path(__file__).resolve().parents[3] / "sim"; _sys.path.insert(0, str(SIM))  # shared simulator: work/sim
from workload import calibration_graph,training_graph,check_results
p=argparse.ArgumentParser()
p.add_argument('--training',action='store_true')
p.add_argument('--rate',type=int,default=800)
p.add_argument('--algorithm',default='ring',choices=['ring','halving_doubling'])
p.add_argument('--event-bytes',type=int,default=524288)
p.add_argument('--output-root',type=Path,help='Separate result directory; default: results/dag')
a=p.parse_args()
root=Path(__file__).resolve().parent
os.environ['SST_LIB_PATH']=str(root)+':'+os.environ.get('SST_LIB_PATH','')
def run(name,g,nodes,rate,event,expected=None):
    out=(a.output_root.resolve() if a.output_root else root.parent/'results'/'dag')/name;out.mkdir(parents=True,exist_ok=True)
    graph=out/'graph.csv';g.save(graph)
    cmd=['sst',str(root/'network.py'),'--','--nodes',str(nodes),'--rate',str(rate),
         '--event-bytes',str(event),'--graph',str(graph),'--out',str(out)]
    (out/'command.json').write_text(json.dumps(cmd,indent=2))
    start=time.monotonic()
    with (out/'sst.log').open('w') as log: subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,check=True,timeout=600)
    summary=check_results(graph,out/'task_stats.csv');summary['wall_seconds']=time.monotonic()-start
    if expected is not None:
        summary.update(analytical_ns=expected,error_percent=100*(summary['iteration_ns']/expected-1))
        assert abs(summary['error_percent'])<.5,summary
    (out/'summary.json').write_text(json.dumps(summary,indent=2))
    print(name,json.dumps(summary),flush=True)
    return summary
if not a.training:
    run('tiny',calibration_graph('tiny'),3,100,1024,100+925+8*8192/100+200)
    run('serial',calibration_graph('serial'),2,100,1024,300)
    # Hand timeline: the last stage-0 backward finishes at 11013.84 ns.
    # Its two-rank ring adds 2*(925+81.92) ns, one 1024-byte reduction
    # adds 3*1024/(0.9*2048e9) seconds, then a 50 ns optimizer step.
    tiny_stats=dict(block_fw_time=1e-6,block_re_time=0,block_agrad_time=2e-6,
        block_wgrad_time=0,block_fw_pp_size=1024,block_dp_size=2048,block_optim_time=50e-9)
    expected=11013.84+2*(925+81.92)+3*1024/(.9*2048e9)*1e9+50
    run('tiny_pp_dp',training_graph(tiny_stats,'ring',pp=2,dp=2,microbatches=2,blocks=1),
        4,100,1024,expected)
    for algorithm in ['ring','halving_doubling']:
        for reduction in [0,100]:
            rounds=14 if algorithm=='ring' else 6
            reduces=7 if algorithm=='ring' else 3
            size=8*1024*1024
            expected=rounds*925+1.75*8*size/100+reduces*reduction
            run(f'{algorithm}_reduce{reduction}',calibration_graph('collective',algorithm,size,reduction),
                8,100,65536,expected)
else:
    stats=json.loads((root.parent/'results/tail-calibrated/calculon_800G.json').read_text())
    g=training_graph(stats,a.algorithm)
    run(f'training_{a.algorithm}_{a.rate}G_event{a.event_bytes}',g,32,a.rate,a.event_bytes)
