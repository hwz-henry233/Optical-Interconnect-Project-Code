"""Run reproducible network-only checks plus an explicitly analytical workload estimate."""
import csv
import json
import os
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent
OUT = ROOT / 'results' / 'tail-calibrated'
OUT.mkdir(parents=True, exist_ok=True)
os.environ['SST_LIB_PATH'] = str(ROOT/'endpoint') + ':' + os.environ.get('SST_LIB_PATH','')
rows = []

def run(name, flows, rate=800, event=8192, latency=825):
    d = OUT / name
    d.mkdir(exist_ok=True)
    trace = d / 'traffic.csv'
    with trace.open('w') as f:
        csv.writer(f).writerows([['time_ns','src','dst','size_bytes']] + flows)
    cmd = ['sst', str(ROOT/'electrical_star.py'), '--', '--rate', str(rate),
           '--event-bytes', str(event), '--latency', str(latency),
           '--trace', str(trace), '--out', str(d)]
    (d/'command.json').write_text(json.dumps(cmd, indent=2))
    with (d/'sst.log').open('w') as log:
        subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=120)
    data = list(csv.DictReader((d/'flow_stats.csv').open()))
    assert len(data) == len(flows) and all(int(x['complete']) for x in data), name
    fct = [float(x['fct_ns']) for x in data]
    # Incast is limited by one receiver, so compare its last completion
    # with aggregate serialization, not with a single isolated transfer.
    incast = len(flows)>1 and len({f[2] for f in flows})==1
    ideal = latency + 100 + 8*flows[0][3]*(len(flows) if incast else 1)/rate
    row = dict(case=name, flows=len(data), rate_Gbps=rate, event_bytes=event,
               size_bytes=flows[0][3], mean_fct_ns=sum(fct)/len(fct), max_fct_ns=max(fct),
               ideal_L_plus_S_over_R_ns=ideal, difference_percent=100*(max(fct)/ideal-1))
    rows.append(row)
    assert abs(row['difference_percent']) < 0.5, row
    print(json.dumps(row), flush=True)

if '--compute-only' not in sys.argv:
    for rate in [100, 400, 800]:
        for size in [8192, 1048576, 21053440]:
            run(f'isolated_{rate}G_{size}B', [[1000,0,1,size]], rate=rate, event=1024)
    for rate in [400, 800]:
        for event in [1024, 8192, 65536]:
            run(f'permutation32_{rate}G_event{event}',
                [[1000,i,(i+1)%32,21053440] for i in range(32)], rate=rate, event=event)
    run('incast31_800G', [[1000,i,31,1048576] for i in range(31)])
    with (OUT/'network_summary.csv').open('w') as f:
        w=csv.DictWriter(f, fieldnames=rows[0].keys()); w.writeheader(); w.writerows(rows)

# Keep the supplied model exactly, including hidden=5140. Do not silently
# replace it with 5120. Report this as the supplied Calculon GPT-3-13B proxy.
c = pathlib.Path('/opt/calculon')
d = ROOT/'configs'; d.mkdir(exist_ok=True)
model = json.loads((c/'models/gpt3-13B.json').read_text())
(d/'model.json').write_text(json.dumps(model, indent=2))
exe = json.loads((c/'examples/3072_t4_p64_d12_mbs4_full.json').read_text())
exe.update(num_procs=32, tensor_par=1, pipeline_par=4, data_par=8,
    batch_size=128, microbatch_size=1, tensor_par_net=0,
    pipeline_par_net=0, data_par_net=0, optimizer_sharding=False,
    data_par_overlap=False, activation_recompute='full')
(d/'execution.json').write_text(json.dumps(exe, indent=2))
for rate in [400,800]:
    system=json.loads((c/'systems/a100_80g.json').read_text())
    net=system['networks'][1]
    net.update(bandwidth=rate/8, efficiency=1.0, size=32, latency=925e-9,
        must_be_filled=False)
    # Correct bytes for n-node ring: 2*(n-1)/n*S. Calculon still charges
    # only one alpha per operation, NOT 2*(n-1) alpha, so this remains a
    # screening approximation and is not the ring calibration result.
    net['ops'].update(all_reduce=[2.0,-1], reduce_scatter=[1.0,-1], all_gather=[1.0,-1])
    system['networks']=[net]
    sp=d/f'system_{rate}G.json'; sp.write_text(json.dumps(system, indent=2))
    cmd=['calculon','llm',str(d/'model.json'),str(d/'execution.json'),str(sp),str(OUT/f'calculon_{rate}G.json'),'-l']
    with (OUT/f'calculon_{rate}G.log').open('w') as log:
        subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,check=True,timeout=60)
    stats=json.loads((OUT/f'calculon_{rate}G.json').read_text())
    print('CALCULON',rate,json.dumps({k:stats[k] for k in ['total_time','proc_mem_tier1_cap_req','dp_comm_exposed_time','block_fw_pp_size','block_dp_size']}),flush=True)
