"""Create compact tables from the verified SST run summaries."""
import csv
import json
from pathlib import Path
root=Path(__file__).resolve().parent.parent
folder=root/'results/dag'
training=[];calibration=[];convergence=[]
for p in sorted(folder.glob('*/summary.json')):
    s=json.loads(p.read_text());name=p.parent.name
    if name.startswith('training_'):
        algorithm=name[len('training_'):].rsplit('_',2)[0]
        rate=int(name.rsplit('_',2)[1][:-1]);event=int(name.rsplit('_',1)[1][5:])
        training.append(dict(algorithm=algorithm,rate_Gbps=rate,event_bytes=event,
                             iteration_seconds=s['iteration_ns']/1e9,tasks=s['tasks'],
                             send_bytes=s['send_bytes'],wall_seconds=s['wall_seconds']))
    else:
        calibration.append(dict(case=name,simulated_ns=s['iteration_ns'],
            analytical_ns=s['analytical_ns'],error_percent=s['error_percent'],
            tasks=s['tasks']))
for algorithm in ['ring','halving_doubling']:
    for rate in [400,800]:
        values=[s['iteration_seconds'] for s in training if s['algorithm']==algorithm and s['rate_Gbps']==rate]
        assert len(values)==3
        spread=(max(values)-min(values))/min(values)*100
        assert spread<.005
        convergence.append(dict(algorithm=algorithm,rate_Gbps=rate,event_sizes_bytes='32768;131072;524288',
                                spread_percent=spread))
for name,rows in [('baseline_summary', [s for s in training if s['event_bytes']==32768]),
                  ('calibration_summary',calibration),('convergence_summary',convergence)]:
    with (root/(name+'.csv')).open('w') as f:
        w=csv.DictWriter(f,fieldnames=rows[0].keys());w.writeheader();w.writerows(rows)
    print(name,json.dumps(rows))
