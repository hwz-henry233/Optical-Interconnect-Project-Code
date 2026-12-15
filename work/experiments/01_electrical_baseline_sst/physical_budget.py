"""Auditable power ledger: known subtotals are NOT complete system budgets."""
import csv
import json
from pathlib import Path
root=Path(__file__).resolve().parent
S='https://opg.optica.org/jlt/abstract.cfm?uri=jlt-37-1-116'
A='https://www.arista.com/assets/data/pdf/Datasheets/7060X5-Datasheet.pdf'
P='Uploaded refined proposal, 9 November 2026, section 2'
rows=[
 ('gpu_count',32,'GPUs','design',P,'8 replicas x 4 stages'),
 ('ports_per_gpu',8,'full-duplex ports','design',P,'100 Gb/s each direction per port'),
 ('channels_per_port',4,'wavelengths','design',P,'Same destination for every wavelength in a port'),
 ('channel_rate',25,'Gb/s','scenario',P,'No measured end-to-end WDM link validation'),
 ('channel_spacing',100,'GHz','scenario',P,'Four channels span about 2.4 nm near 1547 nm'),
 ('ocs_loss',10.8,'dB','measured anchor',S,'Average fiber-to-fiber; not worst path or whole C-band guarantee'),
 ('ocs_loss_std',0.54,'dB','measured anchor',S,'Path variation; no independence assumption'),
 ('ocs_chip_power',1.9,'W/plane','measured anchor',S,'On-chip only; controller and packaging excluded'),
 ('tx_energy',0.5,'pJ/bit','scenario',P,'Not a complete module/SerDes power figure'),
 ('rx_energy',1,'pJ/bit','scenario',P,'Not a complete module/SerDes power figure'),
 ('rx_sensitivity',-10,'dBm/channel','scenario',P,'BER, modulation and receiver recovery unspecified'),
 ('other_loss',3,'dB','scenario',P,'Non-OCS end-to-end path loss; avoid counting OCS fiber coupling twice'),
 ('margin',3,'dB','scenario',P,'Engineering margin, not a measured impairment penalty'),
 ('laser_efficiency',0.2,'ratio','scenario',P,'Wall-plug efficiency'),
 ('access_fiber_length',10,'m','calibration scenario','Checkpoint decision','50 ns propagation per access segment; electrical path has two'),
 ('electrical_latency',825,'ns','vendor anchor',A,'Charged once per star traversal; not software/MPI latency'),
 ('electrical_32x400_chassis',289,'W','vendor anchor',A,'7060DX5-32; 50% load; excludes transceivers; not full-rate measured power'),
 ('electrical_32x800_chassis',548,'W','vendor anchor',A,'7060DX5-64E; 50% load; excludes transceivers'),
 ('electrical_64x400_chassis',489,'W','vendor anchor',A,'7060DX5-64S; 50% load; excludes transceivers'),
 ('optical_auxiliary_power','TBD','W','unresolved',P,'SerDes/host interface; idle ports; control; tuning not included in chip anchor; packaging'),
 ('electrical_module_and_host_power','TBD','W','unresolved',P,'Both ends of every link; avoid double counting chassis SerDes'),
 ('switch_interruption','1,10,100,1000,10000','us','sweep',P,'Total blackout; not measured Suzuki switching values'),
 ('holding_time','10 to 10000','us','sweep',P,'Useful active hold excludes blackout in proposed implementation'),
]
with (root/'physical_parameters.csv').open('w') as f:
 w=csv.writer(f); w.writerow(['parameter','value','unit','status','source','scope']); w.writerows(rows)
derived=[]
for k in [0,1,2]:
 ocs_ports=32*(8-2*k); fixed_ports=48*k; unused=16*k
 ocs_channel_w=10**((-10+10.8+3+3)/10)*1e-3
 fixed_channel_w=10**((-10+3+3)/10)*1e-3
 laser=4*(ocs_ports*ocs_channel_w+fixed_ports*fixed_channel_w)/.2
 txrx=(ocs_ports+fixed_ports)*100e9*1.5e-12
 chip=(8-2*k)*1.9
 derived.append(dict(k=k,ocs_planes=8-2*k,fixed_duplex_links=24*k,
  ocs_endpoint_ports=ocs_ports,fixed_endpoint_ports=fixed_ports,unused_installed_ports=unused,
  pp_per_neighbor_Gbps=100*k,dp_port_capacity_Gbps=100*(8-2*k),
  laser_electric_W=laser,txrx_full_connected_activity_W=txrx,ocs_chip_W=chip,
  modeled_subtotal_W=laser+txrx+chip,unresolved_auxiliary_W=None,
  system_total_W=None))
(root/'power_ledger.json').write_text(json.dumps(derived,indent=2))
with (root/'power_ledger.csv').open('w') as f:
 w=csv.DictWriter(f,fieldnames=derived[0].keys());w.writeheader();w.writerows(derived)
print(json.dumps(derived,indent=2))
