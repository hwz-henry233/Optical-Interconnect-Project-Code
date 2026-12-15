# Project work

**Start here (6 Dec 2026):** `project-a-controllers-20261130/README.md`, then `project-a-review-20261206/REVIEW.md` for what was re-checked and which results are current.

| Folder | What it holds | Status |
|---|---|---|
| [Electrical baseline](project-a-checkpoint-20261122/README.md) (22 Nov) | SST training DAG, analytical calibration, physical-parameter ledger | Baseline; still valid |
| [Optical screening](project-a-optical-20261129/README.md) (29 Nov) | First Python model: independent planes, reserved PP ports | Historical; superseded by the decision map |
| [SST optical mechanism](project-a-sst-optical-20261130/README.md) (30 Nov) | Native SST admission gating, drain, remapping, recovery | Mechanism tests; still valid |
| [Eight-port SST](project-a-eight-port-20261130/README.md) (30 Nov) | Eight 100G NICs per GPU in SST; fixed-PP and reservation controls | Used as the SST cross-check for optical designs |
| [Decision map](project-a-decision-map-20261130/README.md) (30 Nov) | Exposed communication, GPU-speed axis, directed circuits, greedy controller, break-even formula; figs 1–3 | Fig 1, formula and τ ≤ 100 µs results valid; 1–100 ms and isolation conclusions superseded (see its update note) |
| [Power and PP-heavy workloads](project-a-power-pp-20261130/README.md) (30 Nov) | Power ledger, PP=8 and interleaved workloads, energy; figs 4–6 | Ledger (fig 4) and link budget valid; isolation result and GPU-only energy superseded (see its update note) |
| [Controllers, steady state, related work](project-a-controllers-20261130/README.md) (30 Nov) | Steady-state sweep, Opus-style phase controller, window model, energy audit, SST + ASTRA-sim checks; figs 7–10 | **Current results** |
| [Review](project-a-review-20261206/REVIEW.md) (6 Dec) | Reproducibility re-run of all analyses, fixes made, reading list | Current |

The figure numbers run across folders (fig 1–3 decision map, 4–6 power, 7–10 controllers). The repository's top-level README describes the course environment; `SHARING.md` explains sharing. The previous version of this file is in `project-a-review-20261206/original_readmes/`.
