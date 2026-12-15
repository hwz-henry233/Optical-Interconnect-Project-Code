import sst,sys,argparse
from pathlib import Path
p=argparse.ArgumentParser()
p.add_argument("--graph",required=True);p.add_argument("--out",required=True)
p.add_argument("--frame",type=int,default=65536);p.add_argument("--buffer",default="64KiB")
p.add_argument("--mode",choices=["static","isolated","reservation"],default="static")
p.add_argument("--algorithm",choices=["ring","halving_doubling"],default="ring")
p.add_argument("--hold-ns",type=int,default=1000000);p.add_argument("--recovery-ns",type=int,default=100000)
p.add_argument("--until-ns",type=int,default=10000000);p.add_argument("--trace",action="store_true")
a=p.parse_args(sys.argv[1:]);n=32
def matching(lane,step=0):
 if lane==0:return [r^1 for r in range(n)]
 if lane==1:return [4*(r//4)+(3-r%4) for r in range(n)]
 if a.algorithm=="halving_doubling":
  bit=[1,2,4][((lane-2)%3+step)%3];return [r^(4*bit) for r in range(n)]
 parity=((lane-2)%2+step)%2
 return [4*((r//4+(1 if (r//4)%2==parity else -1))%8)+r%4 for r in range(n)]
eps=[]
for rank in range(n):
 ep=sst.Component(f"gpu{rank}","project_a_dag.endpoint");ep.addParams(dict(id=rank,event_bytes=a.frame));eps.append(ep)
for lane in range(8):
 key=f"plane{lane}"
 sw=sst.Component(key,"project_a_dag.matching_switch")
 sw.addParams(dict(state_key=key,ocs_radix=16,port_count=n,link_bw="100Gb/s",
 initial_matching=",".join(map(str,matching(lane))),peer_router_ids=",".join(map(str,range(n))),
 peer_router_ports=",".join(["0"]*n),credit_return_ns=50,
 audit_log=f"{a.out}/{key}.csv" if a.trace else ""))
 if a.mode!="static" and (lane>=2 or a.mode=="reservation"):
  schedule=Path(a.out)/f"schedule{lane}.csv"
  schedule.write_text("".join(str(t)+","+",".join(map(str,matching(lane,j+1)))+"\n"
   for j,t in enumerate(range(a.hold_ns,a.until_ns,a.hold_ns))))
  gate=sst.Component(f"gate{lane}","project_a_dag.gate")
  gate.addParams(dict(plane=key,schedule=str(schedule),recovery_ns=a.recovery_ns,poll_ps=100000))
 for rank in range(n):
  ep=eps[rank]
  r=sst.Component(f"r{rank}_{lane}","merlin.hr_router")
  r.addParams(dict(id=rank,num_ports=2,flit_size="8B",link_bw="100Gb/s",xbar_bw="100Gb/s",
   input_latency="0ns",output_latency="0ns",input_buf_size=a.buffer,output_buf_size=a.buffer,
   num_vns=1,xbar_arb="merlin.xbar_arb_lru"))
  r.setSubComponent("topology","reconfig.matching_switch_endpoint").addParams({
   "custom.num_ports":2,"custom.num_endpoints":n,"custom.endpoint_port_start":1,
   "custom.local_endpoint_id_start":rank,"custom.switch_port":0})
  sst.Link(f"optical{rank}_{lane}").connect((r,"port0","50ns"),(sw,f"p{rank}","50ns"))
  nic=ep.setSubComponent(f"network{lane}","merlin.linkcontrol")
  nic.addParams(dict(link_bw="100Gb/s",input_buf_size=a.buffer,output_buf_size=a.buffer))
  sst.Link(f"host{rank}_{lane}").connect((nic,"rtr_port","0ns"),(r,"port1","0ns"))
c=sst.Component("coordinator","project_a_dag.coordinator")
c.addParams(dict(nodes=n,graph=a.graph,out=a.out,timeout_ns=100000000000))
