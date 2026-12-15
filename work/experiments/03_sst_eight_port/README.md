# Eight-port SST checkpoint

This folder integrates eight 100 Gb/s NICs per GPU with the existing workload and compute executor. Two ports reserve adjacent pipeline-parallel (PP) links; six ports serve data-parallel (DP) collectives. Earlier checkpoints are preserved.

## Results

Six shared-GPU validation cases and all eight training runs passed. Workload graphs match within each algorithm; compute executor and the previous checkpoint are unchanged.

| Collective | Electrical | Static optics | Isolated PP | Reservation only |
|---|---:|---:|---:|---:|
| ring | 5.203495 s | 5.371820 s | 5.398159 s | 5.403438 s |
| halving_doubling | 5.176164 s | 5.274227 s | 5.296082 s | 5.300901 s |

Isolation improves iteration time over reservation-only by about 0.10% (ring) and 0.09% (halving–doubling). Static optics and the electrical reference are faster here. These are deterministic model results for one workload, not measurements or a general ranking.

## What to review

- `results/validation.json`: shared-GPU PP/DP concurrency, throughput, conservation and interruption tests.
- `results/table.md` and `results/matched_training.csv`: matched training results.
- `figures/matched_training.png`: comparison plot.
- `queue_ledger.csv`: all configurations allocate 3 MiB of queues per GPU.
- `MODEL_NOTES.md`: exact topology, controller, startup and transport assumptions.

The three optical controls have identical queues and reserved bandwidth. Static optics never reconfigures. Isolated optics keeps PP available while DP planes reconfigure. Reservation-only retains PP bandwidth but subjects those ports to outages too. This last control is ACTINA-inspired, not a reproduction of ACTINA's controller.

Ring and halving–doubling are both reachable on the configured topology. The electrical reference uses one 800 Gb/s port and an adjusted queue budget, leaving the original electrical checkpoint untouched.

## Rerun

```bash
docker exec -it e6488-project-a-review bash
cd /work/experiments/03_sst_eight_port
make
python3 validate.py
python3 validate64.py
python3 run_training.py
python3 run_electrical.py
python3 summarize.py
```

Training runs take substantially longer than the old single-NIC baseline. Each result directory keeps its graph, command, log and task timings. Use DAG iteration time, not wall time or SST termination time.

## What these results can establish

The matched table tests the cost of exposing reserved PP traffic to reconfiguration. All initial matchings are preinstalled: it measures one iteration from a configured network, not startup or steady state. The periodic DP schedule rotates physical planes without improving aggregate connectivity. Therefore dynamic cases pay outage costs without an adaptive-connectivity benefit; this is a mechanism comparison, not evidence that all dynamic controllers lose to static optics.

Next research priorities are demand-aware scheduling and holding-time sensitivity, startup versus repeated iterations, workload and buffer sensitivity, critical-path stall attribution, and a complete physical-feasibility/power budget. No publication-level performance or energy claim is made here.
