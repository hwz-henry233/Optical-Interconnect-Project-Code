"""Two independent physical planes, one NIC per endpoint for mechanism tests.
Ranks 0..3 use plane0; ranks 4..7 use plane1. This is NOT eight ports/GPU.
"""
import sst,sys,argparse
p=argparse.ArgumentParser()
p.add_argument("--graph",required=True);p.add_argument("--out",required=True)
p.add_argument("--frame",type=int,default=8192);p.add_argument("--buffer",default="64KiB")
p.add_argument("--recovery-ns",type=int,default=100000)
p.add_argument("--gate",action="store_true")
a=p.parse_args(sys.argv[1:])
for plane in range(2):
 key=f"plane{plane}";base=4*plane
 sw=sst.Component(key,"project_a_dag.matching_switch")
 sw.addParams(dict(state_key=key,ocs_radix=2,port_count=4,link_bw="100Gb/s",
  initial_matching="1,0,3,2",peer_router_ids=",".join(str(base+i) for i in range(4)),
  peer_router_ports="0,0,0,0",credit_return_ns=50,audit_log=f"{a.out}/{key}.csv"))
 if a.gate and plane==0:
  gate=sst.Component("gate","project_a_dag.gate")
  gate.addParams(dict(plane=key,schedule=a.out+"/schedule.csv",recovery_ns=a.recovery_ns,poll_ps=1000))
 for local in range(4):
  rank=base+local
  r=sst.Component(f"router{rank}","merlin.hr_router")
  r.addParams(dict(id=rank,num_ports=2,flit_size="8B",link_bw="100Gb/s",xbar_bw="100Gb/s",
   input_latency="0ns",output_latency="0ns",input_buf_size=a.buffer,output_buf_size=a.buffer,
   num_vns=1,xbar_arb="merlin.xbar_arb_lru"))
  r.setSubComponent("topology","reconfig.matching_switch_endpoint").addParams({
   "custom.num_ports":2,"custom.num_endpoints":8,"custom.endpoint_port_start":1,
   "custom.local_endpoint_id_start":rank,"custom.switch_port":0})
  sst.Link(f"optical{rank}").connect((r,"port0","50ns"),(sw,f"p{local}","50ns"))
  ep=sst.Component(f"gpu{rank}","project_a_dag.endpoint")
  ep.addParams(dict(id=rank,rate=100,event_bytes=a.frame,plane=key,local=local,base=base))
  nic=ep.setSubComponent("networkIF","merlin.linkcontrol")
  nic.addParams(dict(link_bw="100Gb/s",input_buf_size=a.buffer,output_buf_size=a.buffer))
  sst.Link(f"host{rank}").connect((nic,"rtr_port","0ns"),(r,"port1","0ns"))
c=sst.Component("coordinator","project_a_dag.coordinator")
c.addParams(dict(nodes=8,graph=a.graph,out=a.out,timeout_ns=100000000))
