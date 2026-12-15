import argparse
import os
import sys
import sst
p=argparse.ArgumentParser()
p.add_argument('--nodes',type=int,default=32)
p.add_argument('--rate',type=float,default=800)
p.add_argument('--event-bytes',type=int,default=65536)
p.add_argument('--graph',required=True)
p.add_argument('--out',required=True)
p.add_argument('--latency',type=float,default=825)
p.add_argument('--propagation',type=float,default=50)
a=p.parse_args(sys.argv[1:]);os.makedirs(a.out,exist_ok=True)
bw=f'{a.rate:g}Gb/s'
r=sst.Component('switch','merlin.hr_router')
r.addParams(dict(id=0,num_ports=a.nodes,flit_size='8B',link_bw=bw,xbar_bw=bw,
 input_latency=f'{a.latency:g}ns',output_latency='0ns',input_buf_size='768KiB',
 output_buf_size='768KiB',num_vns=1,xbar_arb='merlin.xbar_arb_lru'))
r.setSubComponent('topology','merlin.singlerouter').addParams(dict(network_name='dag_star'))
for rank in range(a.nodes):
 e=sst.Component(f'gpu{rank}','project_a_dag.endpoint')
 e.addParams(dict(id=rank,rate=a.rate,event_bytes=a.event_bytes))
 nic=e.setSubComponent('networkIF','merlin.linkcontrol')
 nic.addParams(dict(link_bw=bw,input_buf_size='768KiB',output_buf_size='768KiB'))
 sst.Link(f'link{rank}').connect((nic,'rtr_port',f'{a.propagation:g}ns'),
                              (r,f'port{rank}',f'{a.propagation:g}ns'))
c=sst.Component('coordinator','project_a_dag.coordinator')
c.addParams(dict(nodes=a.nodes,graph=a.graph,out=a.out))
