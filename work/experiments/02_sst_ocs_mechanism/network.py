"""One-plane SST integration gate; same DAG endpoint as electrical checkpoint."""
import sst,sys,argparse
p=argparse.ArgumentParser();p.add_argument("--graph",required=True);p.add_argument("--out",required=True)
p.add_argument("--rate",type=int,default=100);p.add_argument("--frame",type=int,default=8192)
p.add_argument("--blackout-probe",action="store_true")
a=p.parse_args(sys.argv[1:]);bw=f"{a.rate}Gb/s"
n=4 if a.blackout_probe else 2
ocs=sst.Component("ocs","reconfig.matching_switch")
ocs.addParams(dict(state_key="plane0",ocs_radix=n//2,port_count=n,link_bw=bw,
 total_throughput=f"{a.rate*n//2}Gb/s",initial_matching="1,0,3,2" if n==4 else "1,0",peer_router_ids=",".join(map(str,range(n))),peer_router_ports=",".join(["0"]*n)))
if a.blackout_probe:
 ctrl=sst.Component("controller","reconfig.matching_schedule_controller")
 ctrl.addParams(dict(state_key="plane0",schedule_file=a.out+"/schedule.csv",ocs_radix=2,port_count=4,reconfiguration_latency_ns=100000))
for i in range(n):
 r=sst.Component(f"router{i}","merlin.hr_router")
 r.addParams(dict(id=i,num_ports=2,flit_size="8B",link_bw=bw,xbar_bw=bw,
 input_latency="0ns",output_latency="0ns",input_buf_size="2MB",output_buf_size="2MB",num_vns=1,
 xbar_arb="merlin.xbar_arb_lru"))
 r.setSubComponent("topology","reconfig.matching_switch_endpoint").addParams({
 "custom.num_ports":2,"custom.num_endpoints":n,"custom.endpoint_port_start":1,
 "custom.local_endpoint_id_start":i,"custom.switch_port":0})
 sst.Link(f"optical{i}").connect((r,"port0","50ns"),(ocs,f"p{i}","50ns"))
 ep=sst.Component(f"gpu{i}","project_a_dag.endpoint");ep.addParams(dict(id=i,rate=a.rate,event_bytes=a.frame))
 nic=ep.setSubComponent("networkIF","merlin.linkcontrol")
 nic.addParams(dict(link_bw=bw,input_buf_size="2MB",output_buf_size="2MB"))
 sst.Link(f"host{i}").connect((nic,"rtr_port","0ns"),(r,"port1","0ns"))
c=sst.Component("coordinator","project_a_dag.coordinator")
c.addParams(dict(nodes=n,graph=a.graph,out=a.out))
