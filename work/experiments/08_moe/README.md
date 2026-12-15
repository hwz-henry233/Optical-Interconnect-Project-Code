# 08 — Mixture-of-experts traffic: where the optical design loses

**Question.** Expert parallelism adds an all-to-all among the 8 GPUs of each stage in every layer, forward and
backward. Can reconfigurable optics carry it, and does isolating PP still make sense when lanes are scarce?

**Workload** (`sim/workload_moe.py`). GPT-3 13B backbone (hidden 5140, sequence 2048, 40 blocks) with every
feed-forward layer replaced by 8 experts, top-2 routing. PP = 4, DP = 8, EP = DP (one expert per GPU per block,
DeepSpeed-MoE style), 16 microbatches, 1F1B, halving-doubling all-reduce of the attention weights only. Each
all-to-all sends 5.3 MB to each of 7 peers; four per block per microbatch. Calculon has no MoE model: dense block
times come from Calculon and the expert share is scaled analytically (attention 8h² + 4sh, FFN 16h² per token,
expert work × top-k). Two back-to-back iterations, steady state.

**Designs.** Electrical star; fixed hypercube wiring with relaying over the halving-doubling partners (no switch);
phase-planned sharing on 10 ms MEMS (relay); greedy on-demand circuits at τ = 1, 10, 100 µs (direct); isolated PP
with on-demand circuits on the other 6 lanes at 10 µs.

## Results (`results/moe_summary.csv`, `figures/fig13_moe.png`)

| Design | H100-class slowdown | B200-class slowdown | Energy vs electrical (B200) |
|---|---:|---:|---:|
| Electrical 800G | 0 (network adds 11 %) | 0 (network adds 30 %) | 0 |
| Shared, greedy, τ = 1 µs | +5.5 % | +16.8 % | +14.9 % |
| Shared, greedy, τ = 10 µs | +7.2 % | +19.6 % | +17.7 % |
| Shared, greedy, τ = 100 µs | +15.3 % | +36.8 % | +34.6 % |
| Isolated PP + on-demand, 10 µs | +13.8 % | +22.1 % | +20.1 % |
| Phase-planned, 10 ms MEMS (relay) | +23.2 % | +57.7 % | +55.4 % |
| Fixed hypercube wiring (relay) | +24.0 % | +61.2 % | +58.3 % |

## What limits the optical design

- **All-to-all needs a permutation per lane.** Seven peers must each get a circuit, and on every plane each receive
  port takes one sender. The greedy controller fills lanes destination by destination and does not find the
  perfect 7-permutation (Latin-square) schedule; it reconfigured 2.3 million times per two iterations. Even at
  1 µs switching the fabric is 5–17 % slower than the packet switch, which multiplexes all destinations on one port.
- **Slow switches must relay.** With fixed circuits, a message to a non-neighbour crosses up to 3 GPUs
  (hypercube), so the average message is carried 1.7 times and waits store-and-forward at each relay.
- **Isolation costs lanes MoE needs.** Fixing 2 of 8 lanes for PP leaves 6 for the all-to-all and DP; isolated PP is
  worse than sharing at the same 10 µs switching (+22 % vs +20 % on B200-class, +14 % vs +7 % on H100-class).
- **Energy.** On the 32-GPU single-switch pod the network is only ~3 % of node power, so every slowdown above
  ~1.5–3.6 % costs energy; all optical designs here use more energy than the electrical switch.

## Limits

Store-and-forward relaying is conservative (cut-through relaying would shorten paths). No token-imbalance or
capacity-factor model: every expert receives exactly top-k × tokens. A schedule-aware all-to-all (fixed
Latin-square circuits during MoE layers) was not implemented; it is the obvious next design to test.

## Reproduce

```bash
python3 sweep.py 2      # 16 runs (two iterations each), about 25 CPU-minutes; resumable (console log in logs/)
python3 analyze.py      # table and figure 13
```
