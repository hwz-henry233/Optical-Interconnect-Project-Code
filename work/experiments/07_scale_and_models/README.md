# 07 — Hundreds to thousands of GPUs, larger models, and the switch radix

**Question.** The 32-GPU study (06) found three regimes by switching time. Do they hold at 256–8,192 GPUs and for
larger models, where the electrical fabric needs more tiers and the optical switch has to span more ports?

**Short answer.** Scale adds a constraint that 32 GPUs never hit: **switch radix**. Lanes that carry both PP and
DP traffic must reach every GPU on the rail (N/8 ports), but with PP on its own fixed fibre each DP lane only has
to reach the DP group (N/64 ports for GPT-3 175B). Fast switches are small (32 ports at 10 µs), so from 512 GPUs
**isolating PP is the only way to keep using the fast switch**, and it becomes the best optical design:

- GPT-3 175B, halving-doubling: isolated PP + 10 µs SiPh is **1.0–1.4 % slower than an 800 Gb/s electrical rail
  Clos on H100-class GPUs and 2.8–4.1 % on B200-class at 512–2,048 GPUs**, and uses **5.6–5.9 % less energy** per
  iteration on H100-class at 1,024–2,048 GPUs (1.2–2.0 % less on B200-class).
- Past 2,048 GPUs the DP group outgrows the 32-port switch; on 10 ms MEMS the isolated design is +4.9 % / +13.6 %
  at 4,096 GPUs and +8.2 % / +21.1 % at 8,192. Shared designs have no switch at all beyond 3,072 GPUs (rail > 384).
- **At matched network power** (the electrical Clos throttled to the ~18.5 W per GPU the optics draws) the
  electrical fabric is 6–32 % slower (H100) and 18–82 % slower (B200) from 1,024 to 8,192 GPUs, so the optical
  fabric wins clearly whenever power, not bandwidth, is fixed.
- Megatron-1T (PP = 32) keeps its DP groups ≤ 32 up to 8,192 GPUs, so isolated PP on the fast switch stays at
  +2.0–2.1 % (H100) and +5.2–5.5 % (B200) across 4,096–8,192 GPUs, with −5.1 to +0.1 % energy.
- With ring all-reduce the DP partners never change, so isolated PP has nothing to switch and equals fixed fibre;
  there phase-planned sharing on 10 ms MEMS is best (+0.5 % H100, +1.4 % B200 at 1,024 GPUs).

## Method

**Rail symmetry.** With TP = 8 inside each 8-GPU node (NVLink), GPU *i* of every node only talks to GPU *i* of
other nodes: PP and DP traffic stays on rail *i*, and all 8 rails carry identical traffic at identical times. One
rail of N/8 GPUs therefore gives the cluster's iteration time exactly; this is what `sim/rail.py` simulates.
Rank = replica × PP + stage, as in the 32-GPU model.

**Workloads** (`calculon_models.py`, Calculon commit caa4b11, A100 system with an 800 Gb/s scale-out port):

| Model | TP × PP | Blocks per stage | Global batch | DP at 256 / 1,024 / 8,192 GPUs | Memory per GPU |
|---|---|---:|---:|---|---:|
| GPT-3 175B | 8 × 8 | 12 | 1,536 | 4 / 16 / 128 | 49.7 GB |
| Megatron-1T | 8 × 32 | 4 | 3,072 | — / 4 / 32 (2,048–8,192 GPUs) | 80.0 GB |

Strong scaling at a fixed global batch, 1F1B, full recompute, microbatch 1; per-block compute times are
Calculon's block time plus its tensor-parallel time (TP stays on NVLink), divided by s = 3 (H100-class) or
s = 8 (B200-class). Two back-to-back iterations; the metric is the second minus the first (steady state).

**Designs** (all on one 800G DR8 module = 8 × 100G lanes per GPU):

| Family | Designs | Switch radix needed per plane |
|---|---|---|
| Electrical | rail-optimized nonblocking Clos of 64-port 800G switches: 1 tier for a rail ≤ 64 GPUs, 2 tiers ≤ 2,048 | — |
| Fixed fibre | `static_k1`, `static_k2`: k lanes per PP direction, DP wired to its halving-doubling partners | none, but halving-doubling needs 8 − 2k ≥ log2(DP) lanes |
| Isolated PP + switched DP | `isolated_k1`, `isolated_k2`: PP on fixed fibre, the other lanes switched on demand among the DP group | DP |
| Shared, phase-planned | `phase_q1`, `phase_q2`: PP lanes join the all-reduce at PP↔DP phase boundaries | N/8 |
| Shared, greedy | `shared_k0_preempt`: any lane on demand, PP preempts | N/8 |

Each design is given the **fastest real switch whose radix fits** (single stage; a second MEMS stage would
exceed the DR8 loss budget): SiPh thermo-optic 32 ports at 10 µs, MEMS 136 ports at 10 ms (Google Palomar),
MEMS 384 ports at 50 ms (Polatis / Calient class). The τ-sensitivity runs drop this rule and give every design
every switching time, to show what a faster large-radix switch would be worth.

**Power and energy** (`analyze.py`, inputs in `sim/inputs/power_parameters.csv`): electrical Clos with t tiers =
2t modules + (2t − 1) switch ports = 49.1 W per GPU (1 tier) or 115.4 W (2 tiers); optical = one module plus the
switched lanes' share of switch power (16–22 W per GPU). Energy per iteration = T × (node power + network power)
per GPU, node power = DGX maximum / 8 (1,275 W H100-class, 1,787.5 W B200-class). Matched power: the electrical
Clos at the per-GPU rate that ~18.5 W buys (300 Gb/s with 1 tier, 128 Gb/s with 2 tiers).

## Validation

- **Against Calculon's own iteration time** (A100-class, the exact configuration Calculon was run with,
  `results/calculon_crosscheck.csv`): GPT-3 175B on 1,024 GPUs 26.81 s vs 26.76 s (+0.17 %); Megatron-1T on
  2,048 GPUs 122.70 s vs 122.65 s (+0.04 %). Our model overlaps gradient buckets with the backward pass, Calculon
  does not; both are within 0.2 % of the zero-network bound.
- **Coarsening** (`results/convergence.csv`): to keep 8,192-GPU runs tractable, g = 4 blocks (175B) or 2 (1T) are
  simulated as one compute task and DP bucket, with 4 MiB frames. Against g = 1 at 1,024 GPUs the iteration time
  changes by 0.14–0.17 % (electrical, isolated, phase-planned) and 0.5 % (fixed fibre); frame size 1 vs 4 MiB makes
  no difference.
- `calculon_models.py --check` regenerates `inputs/*/rail_stats.json` byte-identical.
- All 245 runs pass the dependency, serial-GPU and byte-conservation checks.

## Results

### GPT-3 175B, halving-doubling (figures 11 and 12, `results/scale_feasible_best.csv`)

Slowdown of the best radix-feasible design per family vs the 800 Gb/s electrical rail Clos (H100-class / B200-class):

| GPUs | Rail / DP | Electrical's own network time | Fixed fibre | Isolated PP + switched DP | Shared, phase-planned | Shared, greedy | Electrical at optical power |
|---:|---|---|---|---|---|---|---|
| 256 | 32 / 4 | 0.3 / 0.9 % | +0.9 / +2.5 % | +0.7 / +2.1 % (SiPh) | +0.6 / +1.7 % (SiPh) | **+0.6 / +1.5 %** (SiPh) | +0.6 / +1.7 % |
| 512 | 64 / 8 | 0.5 / 1.6 % | +1.5 / +4.2 % | +1.0 / +2.8 % (SiPh) | **+0.8 / +2.2 %** (MEMS 10 ms) | no switch | +1.0 / +3.0 % |
| 1,024 | 128 / 16 | 1.0 / 2.9 % | +2.3 / +6.7 % | **+1.2 / +3.3 %** (SiPh) | +1.6 / +4.8 % (MEMS 10 ms) | no switch | +6.5 / +17.6 % |
| 2,048 | 256 / 32 | 1.8 / 5.3 % | +4.3 / +12.0 % | **+1.4 / +4.1 %** (SiPh) | +3.5 / +11.8 % (MEMS 50 ms) | no switch | +11.8 / +31.6 % |
| 4,096 | 512 / 64 | 3.2 / 9.3 % | +11.9 / +31.8 % | **+4.9 / +13.6 %** (MEMS 10 ms) | no switch | no switch | +20.4 / +53.4 % |
| 8,192 | 1,024 / 128 | 5.1 / 15.0 % | too few lanes | **+8.2 / +21.1 %** (MEMS 10 ms) | no switch | no switch | +32.4 / +82.2 % |

Energy per iteration vs the electrical Clos, best design per row (H100-class / B200-class): −1.7 / −0.1 % (256),
−1.4 / +0.7 % (512), **−5.9 / −2.0 %** (1,024), **−5.6 / −1.2 %** (2,048), −2.2 / +7.9 % (4,096), +0.8 / +15.1 % (8,192).

### Switching time × cluster size (`results/scale_tau_sensitivity.csv`)

Winner among the optical families when every design gets every switching time (175B, halving-doubling):

| τ | 256 GPUs | 1,024 GPUs | 4,096 GPUs |
|---|---|---|---|
| 10 µs | shared greedy (+0.6 / +1.5 %) | shared greedy +0.6 % (H100, needs a 128-port 10 µs switch); isolated +3.3 % (B200) | isolated +1.9 / +5.3 % (needs a 64-port 10 µs switch) |
| 1 ms | phase-planned (+0.6 %) | isolated +1.3 / +3.4 % | isolated +2.3 / +6.2 % |
| 10 ms | phase-planned (+0.6 %) | phase-planned +1.6 / +4.8 % | isolated +4.9 / +13.6 % |
| 50 ms | phase-planned (+0.6 %) | phase-planned +1.8 % (H100); fixed fibre +6.7 % (B200) | phase-planned +6.1 / +19.7 % |

Two flip points: along τ, the winner moves from greedy (≤ 10 µs) to isolated (≤ 1 ms at ≥ 1,024 GPUs) to
phase-planned (10–50 ms) to fixed fibre (50 ms on B200-class at 1,024 GPUs). Along N at τ = 10 ms, phase planning
wins up to 1,024 GPUs and isolation from 2,048 (+3.1 % against +3.5 % for phase planning at both 10 µs and 50 ms)
and at 4,096, where DP time grows faster than the phase windows.

### Megatron-1T, halving-doubling

| GPUs | Rail / DP | Electrical's network time | Fixed fibre | Isolated PP (SiPh) | Phase-planned | Energy, best design |
|---:|---|---|---|---|---|---|
| 2,048 | 256 / 8 | 0.6 / 1.6 % | +1.8 / +4.9 % | +1.9 / +5.0 % | **+1.4 / +3.9 %** (MEMS 50 ms) | −5.8 / −1.5 % |
| 4,096 | 512 / 16 | 0.8 / 2.4 % | +3.2 / +8.4 % | **+2.0 / +5.2 %** | no switch | −5.1 / −0.2 % |
| 8,192 | 1,024 / 32 | 1.3 / 3.8 % | +4.8 / +12.6 % | **+2.1 / +5.5 %** | no switch | −5.0 / +0.1 % |

### Ring all-reduce (175B, 256–1,024 GPUs)

Ring partners are fixed, so switched DP lanes buy nothing: at 512–1,024 GPUs isolated PP equals fixed fibre
(+1.0–1.2 % H100, +2.8–3.2 % B200). Phase-planned sharing adds the PP lanes to the ring twice per iteration and is best even on
10 ms MEMS: +0.5 % / +1.4–1.5 % at 512–1,024 GPUs, energy −6.2 % / −3.5 % at 1,024 GPUs.

## Mechanisms

- **Radix decides which switch a design can use.** Isolation shrinks the radix each DP plane needs by a factor of
  PP (8 for 175B, 32 for 1T). That keeps the 10 µs switch usable up to 2,048 GPUs (175B) and 8,192 GPUs (1T).
  The price of isolation is small where a rail-sized fast switch would exist: 0.6 points at 1,024 H100-class GPUs
  (+1.2 % isolated vs +0.6 % for an imaginary 128-port 10 µs greedy switch).
- **Fixed fibre runs out of lanes.** Halving-doubling with DP = 128 needs 7 partners; 8 − 2 = 6 lanes are left.
  Below that limit, fixed DP circuits give each halving-doubling step only the lanes wired to that partner, while
  switched lanes give every step all of them; that makes fixed fibre 2–3× slower than isolated PP at 1,024–2,048 GPUs.
- **Phase planning is limited by the windows, not by τ alone.** With deeper pipelines the 1F1B drain is longer
  (W_down = (PP − 1) backward passes), which is why phase planning still wins on a 50 ms switch for 1T at
  2,048 GPUs and for 175B at 256–512 GPUs (H100-class), but falls behind from 2,048 GPUs where DP time grows.
- **Network time grows with scale even for electrical.** At a fixed global batch, each GPU computes less per
  iteration as N grows, so the network share rises (to 5 % H100-class, 15 % B200-class at 8,192 GPUs) and every
  optical shortfall weighs more.
- **Energy follows x* = ΔP_net / (P_node + P_net,opt).** Against a 1-tier Clos the break-even slowdown is only 2.4 %
  (H100) / 1.7 % (B200); against 2 tiers it is 7.3–7.5 % / 5.2–5.4 %. Every energy sign in the tables follows from
  comparing the slowdown with x*.

## Limits

- Single-stage optical switches only; no multi-stage or Clos-of-OCS designs (two MEMS stages exceed the DR8 loss
  budget; custom optics could change that).
- Strong scaling at a fixed batch. Weak scaling (batch growing with N) would keep compute per GPU constant and
  make every design look better.
- Rail symmetry assumes TP = 8 inside the node and no cross-rail traffic; MoE expert traffic would break it (08).
- The 3-tier electrical case (rails > 2,048 GPUs, N > 16,384) is not reached.
- Calculon A100 block times divided by s for faster GPUs, as in the 32-GPU study; no per-GPU-generation Calculon
  system files.

## Files

| File | What it is |
|---|---|
| `calculon_models.py` | Runs Calculon for both models; writes `inputs/<model>/rail_stats.json` and the Calculon configs used |
| `calculon_check.py` | Our model vs Calculon's own iteration time (`results/calculon_crosscheck.csv`) |
| `sweep.py` | 245 cases in priority order (convergence, 175B scale, matched power, 1T, τ sensitivity, ring, extras); resumable |
| `analyze.py` | Best feasible design per family, τ sensitivity, figures 11–12 |
| `results/scale_all.jsonl` | every run (steady state, first iteration, reconfigurations, PP stall statistics, checks) |
| `results/scale_feasible_best.csv`, `scale_tau_sensitivity.csv`, `convergence.csv`, `calculon_crosscheck.csv` | tables above |
| `inputs/<model>/` | `rail_stats.json` (what the simulator reads) and the Calculon execution and system configs |
| `logs/` | console logs of the sweep runs (the sweep was restarted several times; results are deduplicated) |

## Reproduce

```bash
CALCULON=~/calculon python3 calculon_models.py --check   # optional: Calculon inputs (needs the Calculon repo)
python3 sweep.py 2          # 2 worker processes; about 3 CPU-hours (1.5 h on 2 cores), resumable
python3 calculon_check.py   # about 10 min
python3 analyze.py
```
