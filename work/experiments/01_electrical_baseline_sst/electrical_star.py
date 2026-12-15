"""Electrical network calibration only: one nonblocking Merlin router, raw traces.

No MPI, reduction arithmetic, GPU compute or training dependencies are claimed.
Latency 825 ns is charged once as router input latency. Equal 10 m access
links use 50 ns propagation each. Parameters are scenario inputs, not a
cycle-accurate emulation of an Arista ASIC.
"""
import argparse
import os
import sys
import sst

p = argparse.ArgumentParser()
p.add_argument('--nodes', type=int, default=32)
p.add_argument('--rate', type=float, default=800)
p.add_argument('--latency', type=float, default=825)
p.add_argument('--propagation', type=float, default=50)
p.add_argument('--event-bytes', type=int, default=8192)
p.add_argument('--buffer', default='1MB')
p.add_argument('--trace', required=True)
p.add_argument('--out', required=True)
a = p.parse_args(sys.argv[1:])
os.makedirs(a.out, exist_ok=True)
bw = f'{a.rate:g}Gb/s'
r = sst.Component('electrical_switch', 'merlin.hr_router')
r.addParams(dict(id=0, num_ports=a.nodes, flit_size='8B', link_bw=bw,
    xbar_bw=bw, input_latency=f'{a.latency:g}ns', output_latency='0ns',
    input_buf_size=a.buffer, output_buf_size=a.buffer, num_vns=1,
    xbar_arb='merlin.xbar_arb_lru'))
t = r.setSubComponent('topology', 'merlin.singlerouter')
t.addParams({'network_name': 'project_a_electrical'})
for i in range(a.nodes):
    ep = sst.Component(f'gpu{i}', 'project_a_trace.segmented_trace_endpoint')
    ep.addParams(dict(id=i, num_peers=a.nodes, trace_file=os.path.abspath(a.trace),
        link_bw=bw, buffer_size=a.buffer, transport_mode='raw',
        raw_event_size=f'{a.event_bytes}B', rx_tail_rate_gbps=a.rate,
        end_when_all_flows_complete='true',
        end_time='1s', flow_stats=os.path.join(a.out, 'flow_stats.csv'),
        flow_stats_writer_id=0))
    nic = ep.setSubComponent('networkIF', 'merlin.linkcontrol')
    nic.addParams(dict(link_bw=bw, input_buf_size=a.buffer,
        output_buf_size=a.buffer, port_name='rtr', vn_remap=0))
    sst.Link(f'access{i}').connect((nic, 'rtr_port', f'{a.propagation:g}ns'),
                                 (r, f'port{i}', f'{a.propagation:g}ns'))
sst.setStatisticLoadLevel(7)
sst.setStatisticOutput('sst.statOutputCSV', dict(filepath=os.path.join(a.out, 'router_stats.csv')))
sst.enableStatisticForComponentType('merlin.hr_router', 'send_bit_count',
    dict(type='sst.AccumulatorStatistic', rate='0ns'))
print(f'Electrical star: N={a.nodes}, {bw}/GPU, latency={a.latency} ns, raw event={a.event_bytes} B')
