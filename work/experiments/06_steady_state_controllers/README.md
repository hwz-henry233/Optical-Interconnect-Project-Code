# Controllers, steady state, and related work (Project A, 30 Nov 2026)

This folder answers three questions raised after the power study:

1. How do our results compare with published reconfigurable-optics work for ML training?
2. Does our "isolation never wins" conclusion survive stronger controllers (Opus-style phase planning) and a fairer measurement (steady state)?
3. What do published "network power" savings mean for total energy?

Earlier folders were unchanged by this study (958 file hashes were checked; the hash list was removed in the 7 Dec cleanup). On 6 Dec, update notes were added to the top of the decision-map and power READMEs and to the top-level README; see `../../docs/review_2026-12-06.md`.

## Short answer

- **Our one-iteration measurement was biased toward sharing.** It never charged the cost of switching shared lanes back to the pipeline for the next iteration. In steady state (iteration 2 minus iteration 1), the greedy shared controller loses up to 680 ms per iteration at 10 ms switching. It is worse than plain fixed fibre in 46 of 126 cases.
- **There are three regimes, not two.** The best optical design depends on switching time τ (`figures/fig9_steady_decision_map.png`):
  - τ ≤ 100 µs: **greedy demand-aware sharing**. Matches the electrical switch (−0.4% to +2.2%).
  - 1–30 ms: **phase-planned sharing** (Opus-style: switch only at PP↔DP boundaries, issued as early as possible). 0–17% slower than electrical; the slowdown grows with GPU speed.
  - 100 ms (and 30 ms for interleaved on B200-class): **isolated PP on fixed fibre, no switch at all.** In most of these cells greedy sharing has stopped switching and ties with fixed fibre exactly; ties are credited to fixed fibre because it needs no switch. It wins outright in one cell (interleaved HD on B200-class at 100 ms, by 19 ms). The practical reading: at these switching times, not switching beats both switching controllers.
- **So isolation does win, but only for slow switches.** A Polatis-class OCS (≈25 ms, the switch Opus used) sits near that boundary on fast GPUs.
- **A two-window model predicts when phase planning stops paying.** A planned switch is free if τ fits in the idle window before the lanes are needed:
  - W_up = optimizer step + first-microbatch forward on stage 0
  - W_down = (pp−1) microbatch backward passes during the 1F1B drain
  - Phase planning beats isolation iff G > max(0, τ−W_up) + max(0, τ−W_down), where G is its bandwidth gain at small τ.
  - The model picks the right winner in **168 of 168** simulated cases (`fig10`).
  - For PP=4 ring on B200-class GPUs: W_up = 11.7 ms, W_down = 73.9 ms, G = 109 ms, so τ* ≈ 97 ms.
- **The energy story depends mostly on how big the electrical fabric is, not on the optical switch** (`fig7`). The break-even slowdown is x* = ΔP_net / (P_node + P_net,opt).
  - Opus's three-tier rail fabric uses about 258 W per GPU. Against whole-node power, its 15–24× network-power cut is a 12–16% energy cut at zero slowdown. Break-even is 13% (B200) to 19% (H200).
  - Applied to Opus's own reported slowdowns: the energy change ranges from −11.7% (128 H200, 100 ms) to −1.9% (2,048 B200). It turns into **+2.8%** for its 256-H200 MoE case at 10 ms.
  - Our 32-GPU single-tier star uses only 49 W per GPU, so break-even is just 1.5–3.6%. The fast SiPh switch saves 2–3.5% on A100/H100-class GPUs and at most 2% on B200-class (one case loses 0.6%). MEMS at 10 ms loses up to 11% on B200-class GPUs.

## How this compares with published work

| Work | Reconfiguration scheme | Pipeline (PP) traffic | Switching-time sweep | Steady state | Energy incl. GPUs/nodes |
|---|---|---|---|---|---|
| TopoOpt (NSDI'23) | one-shot topology per job | carried on the topology | no | n/a | no |
| SiP-ML (SIGCOMM'21, Bergman co-author) | SiP switches/rings, strategy fit to topology | via parallelization choice | partly | n/a | no |
| TPU v4 (ISCA'23) | OCS reconfigures slices (not within iterations) | n/a | no | n/a | system-level only |
| Opus (arXiv 2602.12521) | phase-boundary provisioning on photonic rails | time-multiplexed per Send/Recv | 0–1000 ms | not stated | network power only (23.9× / 15.4×) |
| ACOS (arXiv 2602.17449) | low-radix OCS arrays per parallelism | static chain (isolated) in rack design | no (8 ms fixed) | no | no |
| SWOT (arXiv 2510.19322) | intra-collective overlap (MILP) | not considered | no (200 µs fixed) | n/a | no |
| Flux (arXiv 2609.25949) | MILP-optimal OCS schedule from the DAG | not evaluated | 1 µs–1 ms | no | no |
| DELTA (arXiv 2603.28096) | static per-iteration topology from DAG (MILP) | circuits allocated jointly | no | n/a | no |
| MixNet (SIGCOMM'25) | regional OCS for MoE | n/a | no | n/a | cost only |
| **This project** | greedy vs phase-planned vs isolated, same hardware | **isolated vs shared, compared directly** | **10 µs–100 ms × 3 GPU speeds** | **yes (2-iteration)** | **yes, node + network, with closed-form break-even** |

What we add that none of these report:
1. A head-to-head of **isolated vs shared pipeline links**. ACOS (isolated chain) and Opus (time-multiplexed) made opposite choices without comparing them. The answer here depends on τ, with a closed-form boundary.
2. **Steady-state measurement**: single-iteration results can overstate shared designs by up to 680 ms per iteration.
3. **Energy per iteration with node power**, plus an audit of Opus's published slowdowns with Opus's own power numbers.
4. A **switching-time × GPU-speed** decision map across three pipeline schedules.

What we do not do that others do: real hardware (Opus, MixNet, TopoOpt), MoE all-to-all (Opus, ACOS, MixNet), thousands of GPUs (Opus, ACOS), or MILP-optimal schedules (SWOT, Flux, DELTA).

## Figure colours

Figures 8–9 use the same colour per design as figures 1–6: electrical blue, greedy/shared sharing orange, static fixed fibre aqua (dashed). Phase-planned sharing is new and is violet. (Recoloured 6 Dec; numbers unchanged.)

## Designs compared (all on the same 8 × 100G lanes per GPU)

| Family | Designs | What moves |
|---|---|---|
| Isolation | `static_k1`, `static_k2` | nothing: k fixed lanes per pipeline direction, DP circuits fixed (fibre only, no switch) |
| Phase-planned | `phase_q1`, `phase_q2` (`fabric3.PhaseFabric`) | 2q pipeline lanes join the all-reduce when a GPU's last pipeline send is out, and return as soon as its last DP send is out |
| Greedy | `shared_k0_preempt`, `shared2_k0_preempt` | any lane, on demand, with pipeline preemption (unchanged from the decision-map study) |

## Validation

- **Steady-state definition:** finish(iteration 1) − finish(iteration 0) in one run. Three-iteration runs give the same value to 0.01 ms (`phase_q1` 799.27 vs 799.26 ms; greedy 827.63 vs 827.64 ms).
- **SST (Docker), two-iteration graphs** (`results/sst_spotcheck3.json`):

| Case | SST steady (ms) | Python (ms) | Difference |
|---|---:|---:|---:|
| electrical, PP=4 ring, B200-class | 744.92 | 744.87 | −0.008% |
| electrical, PP=8 HD, B200-class | 714.07 | 713.96 | −0.015% |
| static optics (eight-port SST), PP=4 ring | 960.05 | 960.24 | +0.020% |

- **ASTRA-sim (Docker, the simulator Opus, ACOS and Flux use)**, one all-reduce on 8 NPUs behind one 800 Gb/s switch (`astra_check/`):

| Size | Algorithm | ASTRA-sim congestion-unaware (µs) | Python (µs) | Difference |
|---|---|---:|---:|---:|
| 8 MiB | ring | 176.5 | 159.8 | +10% (fixed latency terms) |
| 79 MB | ring | 1446.1 | 1398.3 | +3.4% |
| 633 MB (one gradient bucket) | ring | 11386.5 | 11095.5 | +2.6% |
| 633 MB | halving-doubling | 10777.9 | 11088.1 | −2.8% |

  The congestion-aware backend reports about 2× these times. Chunking (16, 64 splits) does not change that. At double the configured bandwidth it reproduces the unaware numbers almost exactly (11,386,441 vs 11,386,455 ns). So that backend charges both switch hops at the configured link rate. We read it as a configuration convention, not a disagreement.
- **Phase controller invariants:** no Rx port ever has two senders (single `rx_src` per plane); drain is asserted on every activation; all 576 runs pass the dependency, serial-GPU and byte-conservation checks.

## Energy at matched steady-state performance (`results/energy_steady.csv`)

Lowest-energy optical design per technology (fixed fibre always allowed) vs the electrical star; 6 cases each (3 workloads × 2 collectives). Negative = saves energy.

| Technology | A100-class (node power) | H100-class | B200-class |
|---|---|---|---|
| SiPh thermo-optic, 10 µs | −3.5 to −3.4% (6/6 save) | −2.3 to −1.9% (6/6) | −2.0 to +0.6% (5/6) |
| MEMS, 10 ms | −3.2 to −2.4% (6/6) | −1.9 to +1.4% (4/6) | −0.1 to +11.3% (1/6) |
| Slow MEMS / Polatis-class, 30 ms | −3.2 to −2.4% (6/6) | −1.5 to +1.8% (2/6) | +3.0 to +15.3% (0/6) |

GPU-TDP-only accounting (the earlier study's basis) roughly doubles the savings; see `results/energy_steady_summary.json`.

## Limits

- 32 GPUs and one model (GPT-3-13B proxy from Calculon); no MoE or tensor-parallel traffic on the optical fabric.
- The phase controller is Opus-*style*, not a reproduction: it uses our lane model and our phase boundaries.
- No MILP-optimal schedule (Flux/SWOT). The window model bounds what phase planning can hide but is not an optimality proof.
- Node power uses DGX maximum ratings, not measured averages. The electrical fabric is one switch tier: a generous baseline for electrical cost, a stingy one for optical savings.
- ASTRA-sim was used for a collective-level cross-check, not to re-run whole iterations.

## Files

| File | What it is |
|---|---|
| `fabric3.py` | Phase-planned controller (subclass of the unchanged `fabric.py`) |
| `workload_multi.py` | Back-to-back iterations for steady state |
| `sim3.py`, `sweep3.py`, `batch_runner*.py` | Runner, 576-case sweep, time-boxed batches for the Mac shell |
| `analyze3.py` | Winners, window model, figs 8–10 |
| `energy3.py` | Energy at matched steady-state performance |
| `audit.py` | Energy audit of Opus's results, fig 7 |
| `sst_spotcheck3.py` | SST check of two-iteration graphs |
| `astra_check/` | ASTRA-sim cross-check (`run_astra_v4.sh`, `_v5` chunking, `_v6` bandwidth test; `unused_*` are failed early versions kept for the record) |
| `go`, `go_astra`, `log/` | Leftovers from the container runs: first launcher versions (superseded by `container_launchers/`) and an ASTRA-sim console log; not used by any result |
| `container_launchers/` | One-line scripts used to start the container jobs (typed as `sh go…`); they briefly sat in `../05_power_and_pp_workloads/` and were moved here |
| `docker_checks.py`, `ctl_docker_checks.xml` | An unused PyCharm route to the same container jobs (the run configuration was moved here from `.idea/runConfigurations/`) |
| `results/steady_all.jsonl` | All 576 steady-state runs |
| `results/steady_winners.csv`, `phase_window_model.csv`, `energy_steady.csv`, `energy_audit_opus.csv`, `energy_breakeven_by_fabric.csv` | Tables behind the figures |

## Reproduce

```bash
python3 sweep3.py 4                      # or: python3 batch_runner.py <workload> 4 100 (time-boxed)
python3 analyze3.py && python3 energy3.py && python3 audit.py
# inside the course container:
python3 sst_spotcheck3.py
bash astra_check/run_astra_v4.sh && bash astra_check/run_astra_v5.sh && bash astra_check/run_astra_v6.sh
```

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
- DGX H200 (10.2 kW max): https://docs.nvidia.com/dgx/dgxh100-user-guide/introduction-to-dgxh100.html
- DGX B200 (14.3 kW max): https://docs.nvidia.com/dgx/dgxb200-user-guide/introduction-to-dgxb200.html
