# Project A — electrical baseline checkpoint

We are testing whether reserving fixed optical links for pipeline traffic can preserve training progress while other optical links reconfigure. The electrical baseline is running and has passed analytical timing checks. The optical comparison and complete power budget are still unfinished.

Checkpoint: 23 November 2026. Reviewed and rerun: 28 November 2026.

## Start here

| File | What it tells you |
|---|---|
| [design_contract.json](design_contract.json) | Architecture, workload and assumptions; includes planned optical features |
| [baseline_summary.csv](baseline_summary.csv) | Four complete electrical iteration results |
| [calibration_summary.csv](calibration_summary.csv) | Seven collective/dependency checks against analytical timing |
| [convergence_summary.csv](convergence_summary.csv) | Sensitivity to simulation event size |
| [physical_parameters.csv](physical_parameters.csv) | Physical inputs, sources and uncertainty |
| [power_ledger.csv](power_ledger.csv) | Optical power subtotals; blank totals mean unresolved, not zero |
| [TECHNICAL_NOTES.md](TECHNICAL_NOTES.md) | Detailed methods, earlier network calibration, sources and reproduction instructions |
| [AUDIT.md](AUDIT.md) | What was checked before sharing this checkpoint |

## What we simulated

The model contains 32 GPUs: eight data-parallel replicas, each split across four pipeline stages (DP=8, PP=4, TP=1). Each replica processes 16 microbatches of one sequence, giving a global batch of 128. Sequence length is 2048. The course GPT-3-13B block model supplies compute times and message sizes; full activation recomputation and an unsharded optimizer are assumed.

A single packet switch connects all GPUs, at either 400 or 800 Gb/s per GPU. There is no NVLink bypass. SST executes the forward/backward, communication, reduction and optimizer dependencies. A task cannot use received data until its last byte arrives. This is a timing and traffic model, not executable GPU training or a numerical tensor-reduction implementation.

## Main results

![Electrical baseline](figures/baseline_comparison.png)

![Calibration error](figures/calibration_error.png)

PNG and vector PDF copies are in `figures/`. Run `python3 plot_results.py` from this checkpoint directory to regenerate them (requires matplotlib; already installed in the course container). The script reads saved results and does not rerun SST.

| Collective | 400 Gb/s/GPU | 800 Gb/s/GPU |
|---|---:|---:|
| Ring | 5.286419 s | 5.203283 s |
| Halving–doubling | 5.223891 s | 5.176057 s |

Times are simulated training iterations, including the optimizer. The fastest tested electrical case is halving–doubling at 800 Gb/s. Doubling bandwidth reduces iteration time by 1.57% for ring and 0.92% for halving–doubling. This suggests limited bandwidth-related improvement for this workload; it does not establish a bound on optical performance.

Both algorithms send 370,810,949,120 payload bytes across the pod: 16,169,041,920 PP bytes and 354,641,907,200 DP bytes. Ring has 20,000 timing tasks; halving–doubling has 14,880. Different task counts reflect different collective schedules.

## How the results were checked

- Seven collective/dependency calibrations pass the 0.5% timing tolerance; maximum error is 0.08722%.
- Sixteen earlier isolated-transfer, permutation and incast checks pass the same tolerance; maximum error is 0.09365%.
- All four training cases were tested with 32, 128 and 512 KiB simulation events. Maximum iteration-time spread is below 0.0012%.
- The 28 November audit rebuilt the SST component and reran all seven DAG calibrations plus all four 32 KiB training cases. Graphs and task timings exactly match the saved checkpoint.

Calibration checks the implemented timing rules. It does not validate the whole model against real GPU hardware. Event-size convergence is numerical validation, not the required design-parameter sensitivity study.

## Important boundaries

Calculon is used for analytical screening and block inputs. Its screening configuration disables DP overlap; SST separately permits overlap when dependencies allow it. Both SST bandwidth cases use the same block compute inputs. Do not mix Calculon batch estimates with SST iteration results.

The training network uses 2 MB input/output buffers; the earlier raw network tests use 1 MB. Both use 8-byte flits, 825 ns switch delay and 50 ns propagation per access segment. Headers, FEC, NIC/MPI software overhead and the vendor ASIC's internal buffer architecture are not modeled.

The course model uses hidden width 5140; it is retained as supplied. Embeddings/output-head imbalance is not explicitly modeled. Memory capacity and reduction costs are model assumptions, not measured hardware guarantees.

The physical ledger separates literature/vendor anchors from scenario assumptions. Optical module, controller, host-interface and idle overheads remain unresolved. Optical subtotals cannot yet be compared with electrical chassis power to claim energy savings.

## Run a quick check

On the Mac, with Docker Desktop running:

```bash
docker start e6488-project-a-review
docker exec -it e6488-project-a-review bash
```

Inside the container:

```bash
cd /work/experiments/01_electrical_baseline_sst/dag
make
python3 run.py --output-root ../results/my-review
python3 run.py --training --algorithm halving_doubling --rate 800 --event-bytes 32768 --output-root ../results/my-review
```

Expect about 5.176057 seconds of simulated iteration time. The simulator itself took about 16 seconds per full case on this Mac. The output directory contains commands, graphs, task timings, logs and summaries. Reusing an output directory overwrites its matching cases.

Omit `--output-root` only when intentionally refreshing the canonical `results/dag/` runs. Then `python3 summarize.py` rebuilds the top-level CSVs from those canonical runs; it does not summarize `my-review`.

Ordinary Python in PyCharm can run `physical_budget.py` (regenerates the physical tables), `dag/summarize.py` (regenerates summaries), or `dag/audit.py` (checks the saved checkpoint and audit evidence). Actual SST runs require the course Docker environment. A partner needs the course image and a mount of this repository's `work` directory at `/work`; see the repository's main README for image setup.

## Next work

1. Implement independent optical planes and test a forced blackout while fixed PP communication continues.
2. Add the explicit two-400G-ports-per-GPU electrical reference and matched static/shared optical cases.
3. Complete power and wavelength feasibility accounting.
4. Compare end-to-end performance under common constraints, sweep at least two design parameters, and explain the causes of gains or losses.

This is ready to share as a reproducible electrical-baseline checkpoint. It is not a completed optical evaluation.
