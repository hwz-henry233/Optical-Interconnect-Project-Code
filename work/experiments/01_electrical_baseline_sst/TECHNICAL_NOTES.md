# Project A — technical notes and calibration details

Original checkpoint: 23 November. Documentation reviewed: 28 November. Start with [README.md](README.md) for the short project overview. **Status: dependency-driven electrical training baseline running; optical comparison and complete power budget still pending.**

The refined proposal is a sound experimental plan. Keep its 32-GPU pod, PP=4, DP=8, independent optical planes, fixed PP reservation, and single-stage electrical reference. This checkpoint makes the implementation assumptions explicit and supplies actual Docker calibration results. It does not establish a photonic advantage.

## 1. What is ready and what remains

| Weekly objective | Current evidence | Remaining work |
|---|---|---|
| Fix design | Candidate contract in `design_contract.json`; port counts below | Review optical control details; retain declared workload assumptions |
| Tabulate physical numbers | `physical_parameters.csv`, provenance and uncertainty; executable power ledger | Complete interface, module, idle and controller budgets; physical feasibility across channels |
| Run electrical baseline | Full 32-GPU 1F1B timing DAG at 400/800 Gb/s with ring and halving–doubling | Dual-400G electrical implementation and optical comparison |
| Obtain calibration | Course reproduction, 16 network checks, ring/halving–doubling and hand-checked PP/DP graph pass | Forced blackout/fixed-path test for the future optical model |

This supplies calibration evidence for the electrical model. The matched electrical/optical comparison, design-parameter sensitivities, and explanation of end-to-end gains/losses still require the optical model. Event-size checks are numerical validation, not a substitute for the required two design-parameter sweeps.

## 2. Candidate design freeze

Use `rank = 4*replica + stage`. The four DP groups each contain the eight replicas of one stage. All PP and DP communication goes through the modeled network; no NVLink shortcut.

| k | Fixed PP capacity per adjacent neighbor, each direction | OCS planes | OCS capacity/GPU | Installed but unused boundary ports, pod total |
|---:|---:|---:|---:|---:|
| 0 | 0; PP shares OCS | 8 | 800 Gb/s | 0 |
| 1 | 100 Gb/s | 6 | 600 Gb/s | 16 |
| 2 | 200 Gb/s | 4 | 400 Gb/s | 32 |

There are 24 adjacent-stage pairs across eight chains. Thus fixed wiring uses 24k full-duplex links, or 48k endpoint ports. Reserving 2k ports at all 32 GPUs allocates 64k ports; the 16k remainder stays installed and unavailable to DP. Do not give boundary GPUs extra DP ports without declaring a different architecture.

Start optical debugging at k=1, but retain k=0/1/2 as experiment variants; this is not a claim that k=1 wins. Each OCS plane has 32 GPU transmit inputs and 32 receive outputs. Reciprocal pairings permit both directions simultaneously. The course API parameter `ocs_radix` counts pairs, so it is **16** for 32 GPU-facing ports; do not accidentally build a 64-GPU plane by setting that field to 32.

Workload assumptions used in the implemented baseline:

- Keep the supplied Calculon `gpt3-13B.json` unchanged: 40 transformer blocks, hidden width 5140, sequence length 2048, 40 attention heads of width 128. Record this as the **course GPT-3-13B transformer-block proxy**, not a full executable GPT implementation. Width 5140 is present in both this file and the original paper's Table 2.1; do not silently change it to 5120. Embedding/output-head imbalance is not explicitly modeled by this block-only estimate.
- PP=4, DP=8, TP=1; FP16 communication; microbatch size 1; 16 microbatches per replica; global batch 128. Ten blocks per stage.
- Use an unsharded optimizer and full activation recomputation for the first implementation. These were unspecified in the proposal. The inherited course example enables optimizer sharding; copying that blindly would alter the intended DP algorithm. The selected configuration fits the supplied memory model: 54.405 GB, or about 50.67 GiB/GPU. The source system calls its capacity 80 GiB; retain that provenance rather than calling the estimate an exact hardware memory validation.
- Implemented non-interleaved 1F1B with one DP bucket per transformer block. PP payload is **21,053,440 B** per microbatch per stage boundary, in each forward/backward direction. Each block's FP16 gradient payload is **633,289,120 B**, giving 6,332,891,200 B per stage before collective traffic expansion. Bucket release must wait for the final contributing backward computation.
- A stage has both previous and next neighbors. A static optical DP ring needs ports to both neighbors; a reciprocal OCS matching is not itself a directed eight-node ring. Ring scheduling and per-plane allocations must obey that constraint.
- Define holding time as useful active time, excluding blackout. Charge interruption once for each actual change; stop injection and drain the old path before changing its mapping. Fixed PP paths remain available. Do not change this convention midway through the sweep.

For a static optical reference at k=1 or k=2, reserve the same PP ports and divide the remaining ports equally between the two DP-ring neighbors, without introducing intermediate GPU routing. Preserve full-rate electrical references regardless of future power caps.

## 3. Physical ledger and feasibility limits

`physical_parameters.csv` marks each value as design, measured/vendor anchor, scenario, sweep, or unresolved. `physical_budget.py` reproduces the derived numbers. Sources are linked at the end.

Suzuki et al. report 10.8 dB average fiber-to-fiber switch loss and 1.9 W on-chip consumption [1]. These are device anchors, not a complete optical network budget. The proposed four 100-GHz-spaced channels span approximately 2.4 nm around 1547 nm. That span does not by itself prove simultaneous multi-channel operation over every path; wavelength-dependent loss, polarization, crosstalk, receiver BER and recovery remain feasibility checks.

The Arista comparison uses these vendor anchors [2]:

| Electrical implementation | Capacity/GPU | Typical chassis power | Listed switch latency |
|---|---:|---:|---:|
| 7060DX5-32, 32×400G | 400 Gb/s | 289 W | 825 ns |
| 7060DX5-64E, 32×800G | 800 Gb/s | 548 W | 825 ns |
| 7060DX5-64S, 64×400G, two ports/GPU | 800 Gb/s aggregate | 489 W | 825 ns |

Those power figures are at 25 °C and 50% load and exclude transceivers. They cannot be used as measured full-load system power. The two-port implementation also needs a fair striping policy and both links explicitly represented; it has not yet been run.

With the proposal's assumed sensitivity −10 dBm, 3 dB other path loss and 3 dB margin, the OCS launch requirement is **6.8 dBm = 4.786 mW per wavelength**. At 20% efficiency, the laser electrical requirement is 23.931 mW/channel. A fixed path without OCS loss requires −4 dBm = 0.398 mW/channel, or 1.991 mW electrical. The 10.8 dB figure already includes switch fiber coupling; the separate 3 dB must cover other losses only.

| k | Laser electrical subtotal | Tx+Rx at full connected-port activity | OCS chip subtotal | Modeled subtotal, not system power |
|---:|---:|---:|---:|---:|
| 0 | 24.506 W | 38.400 W | 15.200 W | 78.106 W + unresolved overhead |
| 1 | 18.762 W | 36.000 W | 11.400 W | 66.162 W + unresolved overhead |
| 2 | 13.017 W | 33.600 W | 7.600 W | 54.217 W + unresolved overhead |

These are scenario subtotals, not comparable total-power measurements and not iteration averages. Tx/Rx uses the assumed 0.5/1 pJ/bit and counts each connected endpoint once. Installed unused ports still require idle overhead. Keep total power **null** until host interfaces, SerDes boundaries, controller, packaging, remaining tuning and idle consumption are included; avoid counting the measured on-chip heater power twice. Electrical accounting must include both ends of every module link, without duplicating circuitry already in chassis power. Do not select a power cap or claim energy savings from the subtotal table.

## 4. Actual Docker calibration results

### Course reproduction

Ran the unmodified course OCS starter with 8 nodes, 100 Gb/s links, 32,768-byte messages, a 1,000 ns guard and zero modeled reconfiguration latency [3].

| Slot duration | Completed flows | Mean FCT | Last finish |
|---:|---:|---:|---:|
| 10,000 ns | 56/56 | 2,869 ns | 63,869 ns |
| 5,000 ns | 56/56 | 2,869 ns | 33,869 ns |

Matches the course guide's rounded reference. The guard delays generated traffic; it does not enforce an outage. This is installation/model reproduction, not blackout validation.

### Electrical star and receive-tail correction

The first raw endpoint runs undercounted a complete message's last serialization interval. For an 8 KiB isolated transfer at 100 Gb/s, the recorded time was 1,499.92 ns versus the analytical 1,580.36 ns, a −5.09% difference. Source inspection confirms that Merlin delivers packet events at their leading edge while enforcing bandwidth through subsequent send scheduling [4]. A dependency must be released after reception of the tail.

`prepare_endpoint.py` creates an isolated `project_a_trace` component derived from the course endpoint. Each raw receive event schedules completion after its 8-byte-flit serialization time at the actual receiver rate. Flow completion and simulation termination wait for these tail events. The installed `reconfig` library remains unchanged. The extension is tested with 8-byte flits and equal configured/negotiated endpoint rates; it is not yet a general multi-rate network adapter. Credit accounting is inherited from Merlin, and this patch changes receive-completion semantics only. Use one SST process; inherited global flow accounting is not MPI-distributed.

Electrical calibration configuration: one 32-port nonblocking Merlin router; 825 ns router delay charged once; 50 ns propagation per access link (10 m scenario); 1 MB input and output buffers per port; raw payload without protocol headers/FEC; 8-byte flits. The model does not reproduce an Arista ASIC's internal shared-buffer design or MPI/NIC software stack.

For an isolated transfer, compare with `T = 825 ns + 2×50 ns + 8S/R`, where S is bytes and R is Gb/s. For 31-to-1 incast, replace S by 31S for the last completion. The latter checks the shared destination bottleneck rather than incorrectly giving every sender an independent full-rate receive path.

**All 16 checks pass a prespecified 0.5% timing tolerance; maximum error is 0.09365%.** Nine cases span 100/400/800 Gb/s and 8 KiB/1 MiB/21,053,440 B. Six test 32 simultaneous permutation transfers at 400/800 Gb/s with 1/8/64 KiB events. One tests 31-to-1 incast.

| Test | SST completion/FCT | Analytical reference |
|---|---:|---:|
| Isolated 8 KiB, 100G | 1,581.84 ns | 1,580.36 ns |
| 32 simultaneous 21,053,440 B transfers, 400G | 421,994 ns | 421,993.8 ns |
| Same, 800G | 211,460 ns | 211,459.4 ns |
| 31 senders × 1 MiB to one receiver, 800G; last flow | 325,984 ns | 325,983.56 ns |

All 32 permutation flows finish. Their printed FCT is unchanged across the three event sizes after the fix. This convergence evidence covers these tests, not future optical switching and mixed-workload cases. Raw logs and before/after summaries are retained.

### Workload screening, not final training simulation

`configs/execution.json` configures the Calculon screening run, including `data_par_overlap=false`. The SST generator uses Calculon block compute times and payload sizes, but implements its own dependencies and permits DP/network overlap with ready compute. Therefore Calculon and SST iteration estimates are not expected to match. Both SST link rates deliberately use the same `calculon_800G.json` block inputs; compute is held fixed while network bandwidth changes.

Calculon runs successfully at 400 and 800 Gb/s using the contract's workload and one modeled network, with no hidden NVLink tier. Ring byte volume is configured as `2(n−1)S/n` (1.75S for n=8), replacing the inherited generic S-byte collective estimate. Calculon still charges one startup latency per collective; it does not implement 14 dependency-ordered ring rounds here, nor reduction arithmetic, bucket overlap or fabric contention. Therefore these estimates must not be presented as the promised ring calibration or final SST iteration times.

| Per-GPU bandwidth | Calculon batch estimate | DP communication component |
|---:|---:|---:|
| 400 Gb/s | 5.349091 s | 0.221660 s |
| 800 Gb/s | 5.230265 s | 0.110835 s |

Doubling bandwidth reduces the estimate by **2.22%**. This suggests modest speedup headroom for the present workload, but the dependency-correct simulation must decide. Keep compute-bound and electrical-winning results; do not manipulate the baseline to produce an optical win. The earlier 5.254/5.183 s screening values used the inherited collective factor and are superseded.

## 5. Dependency-driven SST training baseline

The new `dag/` SST element executes a timing dependency graph through Merlin, not a trace with predetermined send times. Each GPU has one serial compute resource. Forward, backward, reduction and optimizer tasks compete for that resource. A transfer becomes complete only after its final byte arrives; ready transfers share the finite-buffer endpoint in round-robin order. Pipeline stages use warmup, alternating forward/backward, and cooldown phases. Every DP bucket waits for the final contributing local backward operation, and the optimizer waits for all local buckets to complete their collectives. Overlap therefore follows dependencies.

Reduction is explicitly modeled as two HBM reads plus one write at 90% of 2048 GB/s, using the same serial GPU resource. This is a declared cost assumption, not a measured reduction kernel. The component models timing and traffic, not numerical tensor values.

### Collective and dependency calibration

All seven DAG checks pass a 0.5% tolerance. The largest error is 0.08722%, in the simple transfer-dependent computation. The eight-node collective uses 8 MiB/rank, 100 Gb/s, 925 ns path latency and 64 KiB events. Reduction-free ring timing is checked against `14α + 1.75S/R`; halving–doubling against `6α + 1.75S/R`, with S in bits. Additional runs charge 100 ns per reduction round.

| Check | SST result | Independent reference | Relative error |
|---|---:|---:|---:|
| Eight-node ring, no reduction cost | 1,187,379.28 ns | 1,187,355.12 ns | 0.002035% |
| Halving–doubling, no reduction cost | 1,179,965.52 ns | 1,179,955.12 ns | 0.000881% |
| Tiny PP=2, DP=2, two-microbatch iteration | 13,085.60 ns | 13,079.35 ns | 0.047811% |
| Two independent compute tasks on one GPU | 300 ns | 300 ns | 0% |

The tiny PP/DP reference is hand-derived: the last stage-0 backward finishes at 11,013.84 ns; its two-rank ring adds 2,013.84 ns, reduction adds 1.667 ns, and the optimizer adds 50 ns. The graph generator rejects cycles; the result checker verifies every dependency, every compute duration, every flow byte count and non-overlap of GPU compute tasks.

### Complete electrical iterations

| Collective | 400 Gb/s/GPU | 800 Gb/s/GPU | Reduction in iteration time |
|---|---:|---:|---:|
| Ring | 5.286419 s | 5.203283 s | 1.57% |
| Halving–doubling | 5.223891 s | 5.176057 s | 0.92% |

These are **SST model results**, not measurements of real GPU training. Each iteration includes 16 microbatches per replica, every PP transfer, every DP collective and all 32 optimizer steps. The ring graph completes 20,000 tasks; halving–doubling completes 14,880. Both carry exactly 16,169,041,920 PP bytes and 354,641,907,200 DP bytes across the pod. Identical workload and compute assumptions apply at both bandwidths.

The DAG network uses 2 MB input/output buffers per port (the earlier isolated tests used 1 MB). It retains 825 ns switch latency, 50 ns access propagation and 8-byte flits. It models a single nonblocking packet star with payload-only credit flow control, not protocol-complete Ethernet/RDMA, an Arista shared-buffer implementation or actual GPU NIC hardware.

Repeated all four workloads at 512, 128 and 32 KiB event sizes. Across those settings the largest iteration-time spread is below 0.0012%. Use the 32 KiB results in the table as the checkpoint reference. This convergence does not validate future optical drain/reconfiguration behavior.

Halving–doubling is faster in this scenario. Its exchange schedule differs from the ring, but the contribution of round count, contention and overlap has not yet been isolated. The modest benefit from doubling electrical bandwidth supports the proposal's warning that compute may dominate. Use the faster feasible electrical collective when comparing optics; do not select a deliberately slower reference. Full causal stall attribution remains work for the comparative evaluation.

## 6. Review gate and next work

The baseline implements **unsharded optimizer, full activation recomputation, one block per DP bucket and the unchanged course model**. These make the proposal concrete without changing its architecture or primary metric. Review this checkpoint before interpreting any optical speedup.

Next implement:

1. Independent optical ports, per-plane drain/gating and demand-driven matching; force an outage while a fixed PP transfer continues. Reconfiguration delay alone must not leave old traffic flowing.
2. The explicit 64×400G/two-ports-per-GPU electrical case, then shared OCS and static optical references using the same workload.
3. Complete physical/interface power and wavelength feasibility, then matched power/performance comparisons and k–τ–holding-time sweeps.

The weekly milestone is **partially complete**: electrical baseline and its calibration are in hand; the architecture and workload are documented; the physical table still contains explicitly unresolved entries. No optical advantage or total network energy is claimed.

## 7. Reproduce

Work is under `work/01_electrical_baseline_sst` in the private project repository. It was run on the user's Mac through Docker, using amd64 emulation, SST 16.0.0 and the installed course image. The container is named `e6488-project-a-review`.

Image ID: `sha256:6053cf523b113b72c5db42401ea90165b7240df7e5a0b40a8770c0a2529e9c3d`.
Course repository starting commit: `9b3a898c81b7643c6e469f9b91cecce93258c96f`.

Inside the course container:

```bash
cd /work/experiments/01_electrical_baseline_sst
python3 prepare_endpoint.py
make -C endpoint -j2
python3 run_checkpoint.py
python3 physical_budget.py
OUT=/work/experiments/01_electrical_baseline_sst/results/course-ocs bash /opt/e6488/starters/sst-ocs/run.sh
```

For the dependency-driven baseline, also run:

```bash
cd /work/experiments/01_electrical_baseline_sst/dag
make
python3 run.py
python3 run.py --training --algorithm ring --rate 400 --event-bytes 32768
python3 run.py --training --algorithm ring --rate 800 --event-bytes 32768
python3 run.py --training --algorithm halving_doubling --rate 400 --event-bytes 32768
python3 run.py --training --algorithm halving_doubling --rate 800 --event-bytes 32768
```

Each DAG run saves `graph.csv`, `task_stats.csv`, `command.json`, `summary.json` and `sst.log` under `results/dag/`. Task files expose all actual start/finish times. The full 32 KiB runs took approximately 16 seconds each on this host.

Use `python3 run_checkpoint.py --compute-only` to repeat just the analytical screen. Repeated runs replace results in the checkpoint folder. Every electrical case saves its command, input trace, flow results and simulator log. Source hashes are in `endpoint/upstream_sha256.json`; build products are ignored by Git. Course-derived code stays in the private course fork and is subject to the course's usage restrictions.

## Sources

1. [Suzuki et al., JLT 37, 116–122 (2019)](https://opg.optica.org/jlt/abstract.cfm?uri=jlt-37-1-116), abstract/device measurements.
2. [Arista 7060X5 datasheet](https://www.arista.com/assets/data/pdf/Datasheets/7060X5-Datasheet.pdf), technical-specification tables and power footnotes, PDF pp. 6–7 in the version checked.
3. [Course OCS starter and recorded reference](https://github.com/hwz-henry233/Optical-Interconnect-Project/blob/main/starters/sst-ocs/README.md).
4. [SST Elements v16.0.0 LinkControl source](https://github.com/sstsimulator/sst-elements/blob/v16.0.0_Final/src/sst/elements/merlin/interfaces/linkControl.cc), `handle_output` and `handle_input`.
5. [Brown et al., Language Models are Few-Shot Learners](https://arxiv.org/html/2005.14165v4), Table 2.1; model dimensions are recorded exactly as supplied, without asserting an undocumented correction.
6. Uploaded refined proposal (9 November 2026) and uploaded `E6488_Sim_Tools(1).pdf`; the guide's tool roles are followed: Calculon for analytical compute estimates, SST for detailed network events.
