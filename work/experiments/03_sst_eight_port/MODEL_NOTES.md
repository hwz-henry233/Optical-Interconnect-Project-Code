# Eight-port comparison contract

## Shared inputs

All runs use the preserved 32-GPU, 8-DP by 4-PP training DAG generator and Calculon compute inputs. The C++ coordinator and serial GPU compute executor are copied unchanged. Ring and halving–doubling have different communication DAGs; each algorithm's graph is identical across network configurations. Transfer completion means receive tail. Frames are 64 KiB; rates are payload rates without protocol headers or FEC.

## Ports and topology

Every optical GPU has eight independent 100 Gb/s NICs, with no additional shared host-bus bottleneck. Two ports are reserved for adjacent PP neighbors (k=1); six carry DP. Boundary PP stages reserve an unused port. PP pairs are (0,1)/(2,3) on one lane and (1,2) on the other, repeated for all replicas. The latter lane's unused boundary endpoints are paired only to satisfy the course OCS handshake; software refuses traffic between them. Its static transparent switch emulates fixed wiring and introduces no reconfiguration events in the isolated case. No intermediate GPU routing is modeled.

For ring DP, three lanes carry each alternating reciprocal matching of the eight-replica ring. For halving–doubling, two lanes carry each XOR partner (1,2,4). Thus all collective partners are reachable even in the static topology. Dynamic DP planes rotate those matchings on a fixed periodic schedule; this is a test controller, not an optimized policy.

- **static:** all matchings preinstalled; no reconfiguration.
- **isolated:** DP planes reconfigure; reserved PP lanes remain available.
- **reservation:** identical PP bandwidth reservation, but PP lanes also drain and recover at each reconfiguration request. Their pairings remain fixed.

Reservation is an ACTINA-inspired ablation of bandwidth reservation versus outage isolation, NOT an ACTINA reproduction. Requests occur synchronously, but each plane drains independently; this does not model one monolithic switch with a global drain barrier. Both dynamic controls use the same DP schedule. This makes the PP interruption effect identifiable within this model.

## Timing and startup

Reconfiguration requests occur every 1 ms, beginning at 1 ms. Each affected plane closes injection, waits for admitted receive tails and safe OCS credit return, changes matching, then holds injection closed for 100 µs recovery. Drain polling is 100 ns (not the preceding mechanism checkpoint's 1 ns). The request interval is not a guaranteed minimum active holding time. Overlapping requests fail rather than being silently delayed.

All initial matchings are preinstalled without startup charge. Results are one training iteration from a configured network, NOT measured steady state. Future work must separately charge startup, carry network/controller state across iterations and report steady-state convergence. Controllers have a finite 7-second request horizon; the runner rejects iterations beyond it. Their primary-component lifetime can extend SST termination after training completes; the reported metric is the DAG's completion time, never SST termination time or wall-clock execution time.

## Queues and matched electrical reference

Each optical NIC has input/output queues and a two-port Merlin adapter with input/output queues per port: six queues per port, 48 per GPU. At 64 KiB per queue this is **3 MiB configured capacity/GPU**. Optical controls have identical queue counts, sizes, line rates and adapters. Fixed-PP versus reservation therefore changes outage exposure without changing buffer resources.

The electrical control is the preserved 800 Gb/s star with 825 ns router input latency, but its two NIC queues and two central-switch-port queues are set to 768 KiB each: also **3 MiB/GPU**. Its original checkpoint remains unchanged. Equal aggregate capacity does not equal queue placement or arbitration; optical has eight NICs, electrical one. Results must retain that architectural distinction. Electrical still has 100 ns access propagation, as does each optical path; optical adapter overhead is retained.

The new electrical runner loads the original electrical library explicitly. Optical runs load only the new library. All use the same frame size and workload. GPU-side pending flow descriptors remain unbounded logical requests in both models.

## Validation and remaining research

`validate.py` checks concurrent PP and DP from the SAME GPU, three DP lanes' aggregate throughput, unchanged PP timing under isolated DP reconfiguration, PP slowdown under reservation outages, per-packet conservation and drain-before-remap. This supplements, rather than replaces, the earlier extensive one-plane gate tests.

Still required before comparative publication claims: demand-aware controllers and holding-time sensitivity; k=0 and k=2; workload/compute-to-communication variation; buffer-size and frame-size sensitivity at full scale; startup versus steady state; critical-path stall attribution; physical loss/receiver/laser feasibility and complete total power. A short generic compute task in validation does not replace those analyses. No energy advantage is inferred from these timing runs.

The periodic DP rotations preserve aggregate partner capacity (three lanes per ring matching or two per XOR matching). They cannot provide a new connectivity advantage over the corresponding static allocation. These runs isolate interruption cost; any research claim about dynamic topology benefits requires a genuinely adaptive allocation and an appropriate static control.
