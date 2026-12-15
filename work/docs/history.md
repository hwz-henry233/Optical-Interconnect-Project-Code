# Project history and reorganization record

## Where each checkpoint went

| Date | Old folder | New location | What it established | Still current? |
|---|---|---|---|---|
| 22 Nov | `project-a-checkpoint-20261122` | `experiments/01_electrical_baseline_sst` | SST electrical baseline (dependency-driven training DAG), calibration against L + S/R and the ring all-reduce formula, Calculon GPT-3 13B inputs, physical-parameter ledger | Yes (calibration, baseline) |
| 29 Nov | `project-a-optical-20261129` | `archive/optical_screening_20261129` | First Python optical screening model (reciprocal circuits) | No; superseded by the decision map (its reciprocal-ring result is reproduced exactly there) |
| 30 Nov | `project-a-sst-optical-20261130` | `experiments/02_sst_ocs_mechanism` | Native SST admission gating, drain and recovery for the optical switch | Yes (mechanism validation) |
| 30 Nov | `project-a-eight-port-20261130` | `experiments/03_sst_eight_port` | Eight 100G NICs per GPU in SST; fixed-PP and reservation controls; the SST model used to spot-check optical designs | Yes (cross-check) |
| 30 Nov | `project-a-decision-map-20261130` | `experiments/04_decision_map` | Exposed communication vs GPU speed (fig 1), directed circuits, greedy controller, break-even formula (figs 2–3) | Fig 1, formula and τ ≤ 100 µs results; the 1–100 ms and "isolation never wins" conclusions were single-iteration and are superseded by 06 |
| 30 Nov | `project-a-power-pp-20261130` | `experiments/05_power_and_pp_workloads` | Power ledger and link budget (fig 4), PP = 8 and interleaved workloads, GPU-only energy (figs 5–6) | Ledger and link budget; isolation and GPU-only energy results superseded by 06 |
| 30 Nov | `project-a-controllers-20261130` | `experiments/06_steady_state_controllers` | Steady state, phase-planned controller, window model, energy with node power, Opus audit, SST + ASTRA-sim checks (figs 7–10) | Yes |
| 6 Dec | `project-a-review-20261206` | `docs/review_2026-12-06.md` | Reproducibility review | Yes |
| 7 Dec | — | `experiments/07_scale_and_models`, `experiments/08_moe` | Scale and radix (256–8192 GPUs, GPT-3 175B, Megatron-1T), matched power, MoE all-to-all | Yes |

## Reorganization of 7 Dec 2026

**One simulator.** The Python model existed as six copies of `workload.py`, three copies of `fabric.py` in two
versions, and several copies of the Calculon inputs and run scripts. It is now one package, `sim/`:

| `sim/` module | Was |
|---|---|
| `fabric.py` | `project-a-power-pp-20261130/fabric.py` (superset of the decision-map version) |
| `workload.py`, `workload_scaled.py`, `workload_pp.py` | identical copies in every folder |
| `single_iteration.py` | `project-a-power-pp-20261130/sim2.py` |
| `phase_controller.py` | `project-a-controllers-20261130/fabric3.py` |
| `workload_multi.py` | `project-a-controllers-20261130/workload_multi.py` |
| `steady_state.py` | `project-a-controllers-20261130/sim3.py` |
| `rail.py`, `workload_moe.py` | new (experiments 07, 08) |
| `inputs/calculon_gpt3_13b_800G.json`, `inputs/power_parameters.csv` | copies in three folders |

Experiment scripts find `sim/` through a two-line header (`SIM = ...; sys.path.insert(0, ...)`). Scripts in 06 were renamed
for readability (`sweep3.py` → `sweep.py`, `analyze3.py` → `analyze.py`, `energy3.py` → `energy.py`,
`audit.py` → `energy_audit.py`, `sst_spotcheck3.py` → `sst_spotcheck.py`; in 05 `sweep2.py` → `sweep.py`,
`sst_spotcheck2.py` → `sst_spotcheck.py`). Result file names were kept.

**Checks that the move changed nothing:**
- The decision map used the older `fabric.py`. All 432 of its runs were re-simulated with the shared
  `sim/fabric.py`: 432/432 identical to the last digit.
- All 16 result tables of experiments 04–06 regenerate byte-identical in the new layout.
- `experiments/04_decision_map/validate.py`: 10/10 mechanism checks pass on the shared model.
- Every script that imports the simulator resolves its imports from `sim/` (checked by import).

**Removed** (unused or duplicated; nothing that produced a reported result):
- duplicate copies of the shared modules and inputs listed above, and an unused `optical.py` copy in the decision map;
- `__pycache__/`, `.DS_Store`, and the build object `endpoint/segmented_trace_endpoint.o` (the `.so` is kept);
- per-folder `prior_sha256.json` hash snapshots (they referred to the old paths);
- leftovers of the 30 Nov container runs: `go`, `go_astra`, `log/`, `container_launchers/`, `docker_checks.py`,
  `ctl_docker_checks.xml`, the first `batch_runner.py`, failed early ASTRA-sim scripts and their logs
  (`unused_*`, `run_astra_v1_unused.sh`, `astra.log`, `astra_v2.log`, `astra_v3.log`, `out/failed_v3_summary.tsv`);
- the partial steady-state result files `sweep_steady*.jsonl` (merged in `steady_all.jsonl`);
- the review folder's backup copies of old READMEs and its file-hash list.
ASTRA-sim scripts were renamed: `run_astra_v4.sh` → `run_astra.sh`, `_v5` → `run_astra_splits.sh`,
`_v6` → `run_astra_bandwidth_x2.sh` (configs `sysv4_*`, `sysv5_*` → `system_*`).

**Also on 7 Dec:** the top-level README was rewritten for the new layout (the 6 Dec version is kept as
`docs/readme_before_reorganization.md`); `tools/update_claude_outputs.py` copies the current figure set into
`Claude outputs/` and moves superseded figure copies to `Claude outputs/superseded/`. The Calculon run script for
experiment 07 (`calculon_models.py`) was rewritten for the repository (the first version lived in a scratch
folder); it regenerates both `rail_stats.json` files byte-identical (`--check`).

**Applied to the project on 7 Dec (evening):** after the reorganization, all 59 result tables of experiments
04–08 regenerated byte-identical and `04_decision_map/validate.py` passed 10/10. Figures of 03–06 were restored from
the pre-reorganization backup (re-running the scripts only re-renders them). Small follow-ups: stale folder names in
three simulator docstrings and three READMEs now point to the new paths; `03_sst_eight_port/summarize.py` skips its
30 Nov preservation audit now that the hash list is gone (its result stays in `results/audit.json`);
`fig9_steady_decision_map-1.png`, an alternate rendering of fig 9 with another font, moved to
`Claude outputs/superseded/`; the empty `.idea/runConfigurations` was removed and `work/sim` marked as a source folder.

## Superseded statements (kept in the old READMEs with an update note)

- "Physically isolating PP never wins" (decision map, power study): measured over one iteration from
  pre-installed wiring. In steady state, fixed fibre wins at ~100 ms switching (06); at scale, isolation wins
  through radix (07).
- "Millisecond switching beats static optics" (decision map): greedy sharing at 1–10 ms is often worse than
  fixed fibre in steady state; phase planning is the best optical design there (06).
- "SiPh saves 2–7 % energy" (power study): GPU-only accounting; with whole-node power the saving is 2–3.5 % on the
  32-GPU single-switch pod (06), and larger at scale where the electrical Clos has more tiers (07).
