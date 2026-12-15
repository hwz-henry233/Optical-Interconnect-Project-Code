# SST optical drain and recovery checkpoint

The admission gate now passes native SST tests under an active backlog. The workload generator and serial GPU compute executor are unchanged. This folder is a mechanism checkpoint; the eight-port GPU backend and matched training comparison are still pending.

## What works

Before reconfiguration, the affected plane stops admitting packets into its NICs. Previously admitted packets drain through the NIC and router queues to their receive tails. The controller also waits for outstanding OCS credits and their return-link propagation. It then changes the matching, holds admission closed for recovery, and resumes only traffic supported by the new matching. Unmatched requests stay pending until their connection returns.

- **12 backlog cases passed:** two frame sizes, two buffer sizes, gated and ungated controls, and zero or 100 µs recovery.
- **6 calibration cases passed:** instrumented timing exactly matches the earlier transparent adapter; maximum analytical error is 0.4025%.
- No lost, duplicated, misrouted or malformed admitted packets; dependencies and serial compute checks pass.
- The independent plane finishes at exactly the same time with and without reconfiguration.
- Both earlier project folders retain their snapshotted contents.

## An important result

Closing injection does not instantly empty the network. In the four-direction backlog test, draining takes **5.429–5.657 µs with 64 KiB queues**, versus **160.176–160.322 µs with 2 MB queues**. These are test results, not hardware switching times. Total interruption is drain time plus configured recovery, including up to 1 ns of drain-poll quantization.

The optical adapters add queues beyond the electrical topology. Read `MODEL_NOTES.md` and `queue_ledger.csv` before interpreting any performance comparison.

## Rerun in Docker

```bash
docker start e6488-project-a-review
docker exec -it e6488-project-a-review bash
cd /work/experiments/02_sst_ocs_mechanism
make
python3 calibrate_gated.py
python3 validate_gate.py
python3 plot_gate.py
```

Open `figures/gate_validation.png`, `results/gate_validation.json`, and `results/instrumented_calibration.json`. Each case keeps its graph, exact command, SST log, task timings and packet/credit trace. `gate.cc`, `plane.h`, `optical_switch.cc` and the endpoint portion of `dag.cc` implement the mechanism.

The original stock-controller failure is retained in `results/blackout_probe/` and `history/stock-probe/`. `probe_blackout.py` is a historical negative test and is expected to fail; use `validate_gate.py` for the new implementation.

## Next checkpoint

Integrate eight 100 Gb/s ports per GPU with fixed PP links and dynamic planes, then add the reservation-only control and one matched training table. Preserve the common workload/compute executor, report queue budgets explicitly, and separate buffer effects from physical isolation. No speedup or energy claim follows from this mechanism test alone.
