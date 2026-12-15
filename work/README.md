# Reconfigurable optical interconnects for LLM training — ELEN E6488 Project A

Hongwei Zhang and Gary Guan. Presentation 14 Dec 2026; paper 18 Dec 2026.

**Question.** When does adapting data-parallel (DP) connectivity with optical circuit switches give enough benefit
to outweigh the reconfiguration cost, and when does keeping pipeline-parallel (PP) traffic on physically isolated
links improve that trade-off?

## Answer

| Regime | Best optical design | vs 800 Gb/s electrical | Where |
|---|---|---|---|
| Switching ≤ 100 µs, switch spans the whole rail | share all lanes, greedy, PP priority | −0.4 to +2.2 % (32 GPUs) | 06 |
| Switching 1–30 ms | share lanes, switch only at PP↔DP phase boundaries (phase planning) | 0–17 % slower; worse on faster GPUs | 06 |
| Switching ≥ 100 ms (≥ 30 ms for interleaved 1F1B on B200-class) | isolated PP on fixed fibre, no switch | — | 06 |
| 512–8,192 GPUs | **isolated PP + switched DP**: the DP switch only has to span the DP group, so the 32-port 10 µs switch stays usable | +1.0–1.4 % (H100-class), +2.8–4.1 % (B200-class) at 512–2,048 GPUs, 5.6–5.9 % less energy (H100-class) | 07 |
| Mixture of experts (all-to-all every layer) | none: keep the packet switch | +5.5 to +61 % | 08 |

- Isolation wins in two ways: when switching is too slow for the idle windows of the 1F1B schedule (a closed-form
  window model predicts the winner in 168/168 cases), and at scale, where it is the only design whose switch radix
  is available at microsecond speed.
- Energy depends mostly on the size of the electrical fabric: the break-even slowdown is 1.5–3.6 % against one
  switch tier and 5–7.5 % against two, so optics saves energy at scale and barely at all in a 32-GPU pod.
- At matched network power (electrical throttled to the ~18.5 W per GPU the optics draws) the optical fabric wins
  by 5–61 points from 1,024 GPUs (07).

Requirement-by-requirement status: `docs/requirements_checklist.md`. Presentation plan: `docs/presentation_outline.md`.

## Layout

```
work/
  sim/                         the one simulator everything shares
    fabric.py                  event-driven fabric: electrical star / Clos, fixed fibre, switched lanes, greedy controller
    phase_controller.py        phase-planned (Opus-style) controller
    workload*.py               training DAGs: 13B pod, PP = 8 / interleaved, multi-iteration, MoE
    rail.py                    one rail of a large cluster (rail symmetry), radix-aware designs, Clos model
    single_iteration.py, steady_state.py   runners for one and two iterations
    inputs/                    Calculon GPT-3 13B output, power and loss parameters
  experiments/
    01_electrical_baseline_sst SST baseline and calibration (L + S/R, ring all-reduce formula)
    02_sst_ocs_mechanism       SST optical switch: admission gating, drain, recovery
    03_sst_eight_port          SST with 8 × 100G NICs per GPU; fixed-PP controls
    04_decision_map            first τ × GPU-speed map (single iteration); fig 1–3
    05_power_and_pp_workloads  power ledger, link budget, PP = 8 and interleaved workloads; fig 4–6
    06_steady_state_controllers steady state, phase planning, window model, energy with node power, Opus audit,
                               SST and ASTRA-sim checks; fig 7–10
    07_scale_and_models        256–8,192 GPUs, GPT-3 175B and Megatron-1T, switch radix, matched power; fig 11–12
    08_moe                     mixture-of-experts all-to-all; fig 13
  docs/                        design spec (three layers), related work, requirements checklist, presentation
                               outline, review of 6 Dec, history of the folders
```

Each experiment folder has a README (question, method, results, limits, how to reproduce), its scripts, a
`results/` folder with raw runs (`*.jsonl`) and tables (`*.csv`), and a `figures/` folder.

## Figures

| Fig | File | Shows | Status |
|---|---|---|---|
| 1 | `04_decision_map/figures/fig1_exposed_communication.png` | exposed communication vs GPU speed, electrical | current |
| 2–3 | `04_decision_map/figures/fig2_*`, `fig3_decision_map.png` | single-iteration τ sweeps and decision map | superseded by 8–9 |
| 4 | `05_power_and_pp_workloads/figures/fig4_network_power.png` | network power per GPU and link budget | current |
| 5–6 | `05_power_and_pp_workloads/figures/fig5_*`, `fig6_*` | GPU-only energy; single-iteration isolation vs sharing | superseded by 7–9 |
| 7 | `06_steady_state_controllers/figures/fig7_*` | energy break-even by electrical fabric size; Opus audit | current |
| 8 | `06_steady_state_controllers/figures/fig8_*` (3 panels) | steady-state iteration time vs τ per workload | current |
| 9 | `06_steady_state_controllers/figures/fig9_steady_decision_map.png` | best optical design by τ × GPU speed | current |
| 10 | `06_steady_state_controllers/figures/fig10_*` | window model vs simulation | current |
| 11 | `07_scale_and_models/figures/fig11_scale_slowdown.png` | slowdown of the best radix-feasible design, 256–8,192 GPUs | current |
| 12 | `07_scale_and_models/figures/fig12_scale_energy.png` | energy per iteration at scale | current |
| 13 | `08_moe/figures/fig13_moe.png` | MoE: network-induced time per design | current |

Copies of the current figures are in `Claude outputs/` at the top of the PyCharm project.

## Reproduce

Python 3 with matplotlib; nothing else for `sim/` and experiments 04–08. Run each experiment from its own
folder (`python3 sweep.py`, then `python3 analyze.py`; details in each README). SST, ASTRA-sim and Calculon checks
run in the course Docker image with `work/` mounted at `/work` (container `e6488-project-a-review`); Calculon
inputs for 07 need a Calculon checkout at commit caa4b11 (`CALCULON=~/calculon`).

Run times: 07 about 3 CPU-hours (245 runs), 08 about 25 CPU-minutes (16 runs); all sweeps are resumable.

## Notes

- The Python model is the team's own code, calibrated against SST (0.02 %), ASTRA-sim (3 %) and Calculon (0.2 %).
  The course asks for TA approval of team code: confirm before the paper is submitted.
- Earlier folders' conclusions that were later revised are listed in `docs/history.md` ("Superseded statements").
