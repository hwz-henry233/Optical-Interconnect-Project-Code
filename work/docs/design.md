# Design specification (three layers)

The design is a reconfigurable optical scale-out fabric for LLM training, compared with an 800 Gb/s
electrical packet-switched fabric. **Focus layer: network** (topology, lane allocation and the
reconfiguration policy that decides when shared lanes serve pipeline (PP) or data-parallel (DP) traffic).

## Physical layer

| Item | Value | Source / status |
|---|---|---|
| GPU optical interface | one 800G DR8 module per GPU: 8 lanes × 100 Gb/s PAM4, one wavelength (~1310 nm) per lane on 8 parallel fibre pairs | vendor datasheets (`sim/inputs/power_parameters.csv`) |
| Channel plan | no WDM: lanes are spatially parallel; each lane is one circuit (one destination) | design choice: lanes, not wavelengths, are the unit the switch steers |
| Module power / energy per bit | 16 W per 800G module (14–17 W range) → 20 pJ/bit for transmit + receive | vendor max |
| Link budget | DR8 tolerates 3 dB channel loss; launch −2.9 to +4 dBm per lane (nominal +1 dBm) | vendor |
| Connectors at a switch | +1 dB (0.5–1.5) | scenario |
| Laser wall-plug efficiency | 0.2 (0.1–0.3), used only for extra launch power | scenario |
| Fixed PP links | fibre, no switch, no loss beyond the module budget | — |

Switch classes (single stage, one switch per plane, duplex ports):

| Switch | Radix | Switching time τ | Insertion loss | Power | Fits DR8 budget? |
|---|---:|---:|---:|---|---|
| Thermo-optic SiPh (Suzuki et al., 32×32 PILOSS) | 32 | ~10 µs | 10.8 dB | 1.9 W chip + 2–30 W drivers per plane | no: 8.8 dB short; needs custom high-launch optics (~0.04 W extra laser per lane) |
| 3D MEMS (Google Palomar) | 136 | ms-scale (10 ms used) | 2 dB worst case | 108 W per switch | yes, with no margin |
| Large-radix MEMS / piezo (Calient S320, Polatis 7000) | 320–384 | <50 ms channel setup | 1.5 dB typ, 3 dB max | 45 W (S320 max) | marginal |

Electrical baseline: 64 × 800G packet switches (51.2 Tb/s class), 548 W per 32 ports typical at 50 % load
(17.1 W per port), two 800G modules per link. Path latency 925 ns per switch (50 ns access each side +
825 ns switch), plus 1650 ns per extra Clos tier.

## Network layer

| Item | Optical design | Electrical baseline |
|---|---|---|
| Topology | 8 lanes per GPU; lane *p* of every GPU on a rail attaches to switch plane *p* (8 planes per rail). Optionally *k* lanes per PP direction are fixed fibre to the pipeline neighbour ("isolated PP"). | one 800G port per GPU; single switch (32 GPUs) or rail-optimized nonblocking Clos (1–3 tiers) |
| Routing | direct circuits; MoE traffic on fixed wiring relays over the hypercube of halving-doubling partners | shortest path, full bisection |
| Switching | optical circuit switching per lane; a reconfiguration drains the lane, then holds Tx and Rx dark for τ | packet switching |
| Flow control | Python model: frame-level transmission, no switch buffers (circuits are contention-free); SST eight-port model: 64 KiB credit-based queues (spot-checked) | Python: per-port serialisation; SST: Merlin credit flow control |
| Reconfiguration policy | static (fixed wiring); greedy demand-aware with PP priority; phase-planned (switch only at PP↔DP boundaries, issued early, Opus-style) | — |

How the device limits shape these choices (each is an experiment):
- **Switching time → policy** (experiment 06): greedy works only below ~100 µs; phase planning hides τ up to the
  idle windows W_up (optimizer + first forward) and W_down ((pp−1) backward passes); beyond that, fixed fibre.
- **Radix → isolation at scale** (experiment 07): lanes shared between PP and DP must reach the whole rail
  (N/8 ports per plane); isolated PP lets each DP plane span only the DP group (DP ports), so a 32-port fast
  switch serves rails up to 32 × PP GPUs.
- **Lane budget → collective and wiring** (experiments 07, 08): fixed wiring for halving-doubling needs
  8 − 2k ≥ log2(DP) lanes; an MoE all-to-all over 7 peers cannot be wired statically next to PP links.
- **Loss → which switch is usable with standard optics** (experiment 05): MEMS fits the DR8 budget, SiPh does not.

## System layer

| Item | Value |
|---|---|
| Workloads | GPT-3 13B (Calculon proxy), PP = 4 × DP = 8 on 32 GPUs, 16 microbatches, 1F1B, full recompute; PP = 8 × DP = 4 and interleaved 1F1B variants; GPT-3 175B (TP 8 × PP 8) at 256–8192 GPUs; Megatron-1T (TP 8 × PP 32) at 2048–8192 GPUs; MoE (13B backbone, 8 experts, top-2, EP = DP = 8) |
| Collectives | ring and halving-doubling all-reduce of per-block gradient buckets, released after each block's last backward |
| Mapping | rail-optimized: TP inside the 8-GPU node over NVLink (not on the modelled fabric); PP and DP across nodes on the GPU's rail; rank = replica × PP + stage |
| GPU speed | Calculon A100 inputs divided by s = 1, 3, 8 (A100-, H100-, B200-class) |
| Metric | steady-state training-iteration time (iteration 2 − iteration 1); secondary: energy per iteration = time × (node power + network power) per GPU, node power = DGX max / 8 |
