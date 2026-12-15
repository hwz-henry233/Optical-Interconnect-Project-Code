# Pre-sharing review — 28 November 2026

The electrical checkpoint is internally consistent and reproducible within its stated modeling assumptions. This review does not certify hardware accuracy or complete the optical evaluation.

## Work performed

- Reviewed the SST endpoint, coordinator, network configuration, 1F1B generator, collective schedules, result checker and physical accounting.
- Rebuilt the SST library from source in the existing course Docker container.
- Reran seven DAG calibrations and all four full electrical cases at 32 KiB event size in a separate directory.
- Compared each fresh graph and task-timing CSV byte-for-byte with the canonical result. Compared summary fields exactly, excluding host execution time.
- Rechecked dependencies, compute durations and GPU serialization for all 19 saved DAG cases (seven calibration and twelve training/convergence cases).
- Independently checked PP and DP byte totals, first-round bucket release after final local backward computation, and the 32 optimizer tasks.
- Recomputed the analytical references/errors in the 16 saved raw-network checks. These 16 cases were inspected, not freshly rerun in this audit.
- Checked reporting tables against raw summaries and recomputed optical port counts, laser requirements and power subtotals.

The audit evidence is in [results/audit-20261128/](results/audit-20261128/). Run `python3 dag/audit.py` from the checkpoint directory to repeat the saved-evidence checks. It writes `audit_summary.json` there and fails if an assertion does not hold. It is specific to this checkpoint's expected cases.

## Findings and corrections

The raw simulation results did not need correction. All eleven fresh runs reproduce the original graph and task timings exactly. Host wall-clock runtime varies normally.

Some top-level CSVs had been rounded during a later save. For example, the exact transmitted byte count 370810949120 had become 3.70811E+11, and the 800G halving–doubling wall-clock value had not incorporated the user's rerun. The affected presentation files were regenerated from canonical JSONs and the physical-budget script. Pre-review copies remain in `results/audit-20261128/pre-review-tables/`. For analysis, use generated CSVs or JSON; avoid resaving the canonical CSVs through a spreadsheet that rounds stored values.

Two modeling distinctions are now more prominent in the README:
- Calculon screening disables DP overlap; the SST DAG implements its own overlap through dependencies.
- The earlier raw-network calibration uses 1 MB buffers; the DAG uses 2 MB buffers. Tests are not presented as identical configurations.

The long methods discussion moved to `TECHNICAL_NOTES.md`, and the README now provides a shorter overview and reading order. `work/README.md` identifies the project entry point. Source/result directories were kept in place. The course-level README is unchanged.

The runner gained `--output-root` so review runs can preserve canonical results. Its default behavior and simulation parameters are unchanged.

## Limits to retain when sharing

- A timing model can pass its analytical checks while still omitting real hardware effects. No real GPU training measurement was used for end-to-end validation.
- Reduction costs, GPU compute scheduling, memory estimates and payload-only transport are declared abstractions. Numerical collective correctness is not tested because tensors are not simulated.
- Both bandwidth cases use the same Calculon block inputs deliberately; this holds compute fixed. The Calculon and SST iteration estimates use different scheduling abstractions.
- Halving–doubling is faster in the tested scenario, but a causal breakdown of the difference still needs instrumentation.
- Optical blackout behavior, the dual-400G electrical case, full power accounting and matched optical/electrical sweeps remain unfinished.
- The course OCS reproduction is historical installation evidence, not validation of blackout enforcement.

No files were sent to partners and no GitHub push was performed during this review.
