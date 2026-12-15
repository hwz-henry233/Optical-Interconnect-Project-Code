# Related work and what this project adds

Collected 30 Nov 2026 (from `experiments/06_steady_state_controllers`); updated 7 Dec 2026 after the scale (07)
and MoE (08) experiments.

| Work | Reconfiguration scheme | Pipeline (PP) traffic | Switching-time sweep | Steady state | Energy incl. nodes | Scale | MoE |
|---|---|---|---|---|---|---|---|
| TopoOpt (NSDI'23) | one-shot topology per job | carried on the topology | no | n/a | no | ≤ 1k servers (sim) | no |
| SiP-ML (SIGCOMM'21) | SiP switches / rings, strategy fit to topology | via parallelization choice | partly | n/a | no | 1k GPUs (sim) | no |
| TPU v4 (ISCA'23) | OCS reconfigures slices, not within iterations | n/a | no | n/a | system level | 4,096 chips (hw) | no |
| Opus (arXiv 2602.12521) | phase-boundary provisioning on photonic rails | time-multiplexed per Send/Recv | 0–1000 ms | not stated | network only (23.9× / 15.4×) | up to 2,048 GPUs | yes |
| ACOS (arXiv 2602.17449) | low-radix OCS arrays per parallelism | static chain (isolated) | no (8 ms) | no | no | thousands | yes |
| SWOT (arXiv 2510.19322) | intra-collective overlap (MILP) | not considered | no (200 µs) | n/a | no | — | no |
| Flux (arXiv 2609.25949) | MILP-optimal OCS schedule from the DAG | not evaluated | 1 µs–1 ms | no | no | — | — |
| DELTA (arXiv 2603.28096) | static per-iteration topology (MILP) | circuits allocated jointly | no | n/a | no | — | — |
| MixNet (SIGCOMM'25) | regional OCS for MoE | n/a | no | n/a | cost only | — | yes |
| **This project** | greedy vs phase-planned vs isolated, same hardware | **isolated vs shared, compared directly** | **10 µs–100 ms × 3 GPU speeds** | **yes** | **node + network, closed-form break-even** | **32 GPUs in detail; 256–8,192 by rail symmetry, radix-limited** | **yes (32 GPUs, 8 experts)** |

## What we add

1. **Isolated vs shared pipeline links, head to head.** ACOS (isolated chain) and Opus (time-multiplexed) made opposite
   choices without comparing them. Here the answer depends on switching time (06, closed-form window model) and, at
   scale, on switch radix (07): isolated PP only needs a DP-group-sized switch, shared lanes need a rail-sized one.
2. **Steady-state measurement.** One-iteration results overstate shared designs by up to 680 ms per iteration (06).
3. **Energy per iteration including node power,** plus an audit of Opus's published slowdowns with its own power
   numbers (06), and the same accounting against 1-, 2- and 3-tier electrical rail fabrics (07).
4. **A switching-time × GPU-speed decision map** across three pipeline schedules (04, 06), and a switching-time ×
   cluster-size map with physically available switch classes (07).
5. **A negative result for MoE** on lane-per-peer optics: expert all-to-all every layer needs permutations that greedy
   circuit assignment does not find, and relaying over fixed wiring doubles network time (08).

## What we do not do

Real hardware (Opus, MixNet, TopoOpt); MILP-optimal schedules (SWOT, Flux, DELTA); multi-stage optical switching;
congestion between jobs; token imbalance in MoE routing.

## Sources

- Opus / Photonic Rails: https://arxiv.org/abs/2602.12521
- ACOS: https://arxiv.org/abs/2602.17449
- SWOT: https://arxiv.org/abs/2510.19322
- Flux: https://arxiv.org/abs/2609.25949
- DELTA: https://arxiv.org/abs/2603.28096
- MixNet: https://arxiv.org/abs/2501.03905
- TopoOpt: https://www.usenix.org/conference/nsdi23/presentation/wang-weiyang
- SiP-ML: https://people.csail.mit.edu/ghobadi/papers/sipml_sigcomm_2021.pdf
- TPU v4: https://arxiv.org/abs/2304.01433
- Zhu et al., SiP-switched DDL (Bergman group): https://doi.org/10.1063/5.0070711
- Google Apollo / Palomar OCS: https://arxiv.org/abs/2208.10041
- DGX H200 (10.2 kW max): https://docs.nvidia.com/dgx/dgxh100-user-guide/introduction-to-dgxh100.html
- DGX B200 (14.3 kW max): https://docs.nvidia.com/dgx/dgxb200-user-guide/introduction-to-dgxb200.html
