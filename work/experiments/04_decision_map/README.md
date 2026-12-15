# Decision map: when does optical reconfiguration pay, and does isolating PP help?

> **Update, 6 Dec 2026 — read with `../06_steady_state_controllers/README.md`.** Everything here was measured over one iteration that starts from pre-installed wiring. Measured in steady state (two back-to-back iterations), two conclusions change:
> - Greedy sharing at 1–10 ms is often *worse* than static optics, because shared lanes must be switched back to the pipeline every iteration. "Millisecond switching still beats static optics" and the 1–10 ms columns of fig 3 no longer hold; a phase-planned controller is the best optical design from 1 to 30 ms.
> - "Physically isolating PP never wins" no longer holds: fixed-fibre isolation is the best optical design at ~100 ms switching.
>
> Still valid: fig 1 (exposed communication vs GPU speed), the τ ≤ 100 µs results, the break-even formula, and the validation. All numbers below were re-run on 6 Dec and reproduce exactly (`../../docs/review_2026-12-06.md`).

Checkpoint: 30 November 2026. Earlier checkpoints are untouched; the hashes of all 876 earlier files were taken before this work started (the hash list was removed in the 7 Dec cleanup).

This folder carries out steps 1–5 of the post-review plan:

1. **Exposed communication**: an ideal (zero-cost) network gives each case's compute-only time; exposed communication = iteration − ideal.
2. **Communication intensity**: the same network with GPUs s = 1, 3, 8× faster (A100, ~H100, ~B200 class) and m = 16 or 4 microbatches.
3. **Fixes to the optical design**: directed circuits (Tx *a* → Rx *b*) replace forced reciprocal pairs, plus a demand-aware reconfiguration controller.
4. **Sweep**: 432 runs over 8 designs × 2 collectives × s × m × switching time τ (1 µs – 100 ms).
5. **Decision map and break-even formula.**

## Main results

![Decision map](figures/fig3_decision_map.png)

- **The original workload was the wrong regime.** At s = 1, m = 16 the network adds only 42 ms (0.8%) to a 5.18 s iteration on the electrical star. Exposed communication rises to 13% at s = 8 and to 28% with 4 microbatches (figure 1), which is where network design starts to matter.
- **Directed circuits roughly halve the static-optics penalty.** Static ring exposed communication falls from 238 ms (earlier reciprocal wiring) to 131 ms, because each GPU can now send on all six DP lanes.
- **Fast switching lets optics match the 800G electrical star.** Shared optics with PP priority comes within 0.97–1.02× of electrical exposed communication in all six (s, m) regimes at τ ≤ 10 µs. It stays within 5% up to τ = 10–100 µs.
- **Millisecond switching still beats static optics.** Dynamic optics beats the best static wiring by more than 5% up to τ = 10 ms in every regime. At τ = 100 ms nothing is worth moving, and static optics is the right choice.
- **Physically isolating PP never wins once the controller gives PP priority.** Across all 48 (s, m, τ) regimes, dedicated fixed PP lanes (k = 1 or 2) never beat sharing every lane with PP priority. PP carries ~4% of the bytes, so reserving 25% of each GPU's ports for it costs more DP bandwidth than its protection is worth. Shared lanes also speed PP itself: a pipeline message takes 217–264 µs on borrowed lanes, versus 1,684 µs on one fixed 100 Gb/s lane.
- **Isolation's real value is robustness.** Without PP priority, a shared fabric starves pipeline messages behind DP traffic (worst wait 75–91 ms at s = 3, 8). Exposed communication is then 1.7–2.0× that of the same fabric with PP priority, and with ring all-reduce more than 2× static optics. Fixed PP links guarantee freedom from that failure mode without any scheduler support. That is the defensible version of the original hypothesis.

![tau sweep](figures/fig2_tau_sweep_m16.png)

**Break-even formula.** Growing a halving–doubling step of chunk *c* from L₀ to L₁ lanes of rate *r* saves time only if τ < τ\* = (c / r)(1/L₀ − 1/L₁). For a 633 MB bucket with L₀ = 2 and L₁ = 6, τ\* is 8.4, 4.2 and 2.1 ms for the three step sizes. In simulation (s = 1, m = 16) dynamic halving–doubling stops beating static halving–doubling between τ = 3 and 5 ms, consistent with the formula. At higher s, backlog from several buckets changes the effective chunk, so the formula is a guide rather than an exact boundary. See `results/break_even.json`.

## What to open

| File | Content |
|---|---|
| `figures/fig1_exposed_communication.png` | Steps 1–2: exposed communication versus GPU speed and microbatches |
| `figures/fig2_tau_sweep_m16.png`, `_m4.png` | Exposed communication versus τ for each design |
| `figures/fig3_decision_map.png` | Best optical design per regime and its ratio to electrical |
| `results/exposed_communication.csv` | Step 1 table |
| `results/best_by_regime.csv` | Winner, ratios and isolation-versus-sharing for every regime |
| `results/summary.csv` | All 432 runs with exposed communication, PP latency and reconfiguration counts |
| `results/validation.json`, `electrical_calibration.json`, `sst_spotcheck.json` | Evidence that the model is right |

PDF copies of the figures are in `figures/`.

## Designs compared (8 × 100 Gb/s lanes per GPU unless electrical)

| Design | PP traffic | DP traffic |
|---|---|---|
| Electrical | one 800 Gb/s port per GPU, nonblocking star, 925 ns path | same port |
| Static optics, k = 1 or 2 | k fixed lanes per direction per neighbour | 8 − 2k planes, wired once (directed ring, or 2 lanes per halving–doubling partner) |
| Isolated, k = 1 or 2 | fixed lanes as above | same planes, reconfigured by the controller |
| Shared, k = 0 | all 8 planes, starting with 2 PP chains | all 8 planes, reconfigured by the controller |
| Shared + PP priority | as shared; a PP transfer with no circuit may take one lane from a destination holding ≥ 2 | as shared |

Each design is reported with its faster collective (ring or halving–doubling); both are in `summary.csv`.

**Controller.** Event-driven and greedy. A lane whose circuit has no remaining demand is pointed at the source's oldest waiting destination. It moves only if the remaining bytes finish sooner after paying τ: an extra lane is added only when τ + (R − L·r·τ)/((L+1)·r) < R/(L·r). Reconfiguring one lane closes that Tx and Rx port only, waits for frames already sent to arrive (drain), then holds both closed for τ. Other lanes and fixed PP links keep working. Dynamic designs start from the static wiring, so at very large τ they reduce to static.

## How credible is this

- **Same executor as before.** The task executor and workload generator are those of the earlier checkpoints. At s = 1 the generated graphs are identical to the originals (checked in code).
- **Regression.** The legacy reciprocal static ring reproduces the earlier optical result exactly: 5.371841541 s.
- **Electrical model.** Within 0.007% of all four SST electrical baselines (`results/electrical_calibration.json`).
- **Mechanism tests.** 10 of 10 pass (`validate.py`): static and dynamic halving–doubling bandwidth, huge τ equals static, fixed PP untouched by DP reconfiguration, PP borrowing and preemption, and analytical electrical transfers.
- **SST spot-checks at high communication intensity.** Four cases were rerun in SST inside the course Docker container. Python and SST agree within 0.03% on iteration time and within 0.07% on exposed communication:

  | Case | SST exposed | Python exposed | Difference |
  |---|---:|---:|---:|
  | Electrical, halving–doubling, s = 8, m = 16 | 98.15 ms | 98.13 ms | −0.02% |
  | Electrical, ring, s = 8, m = 4 | 99.38 ms | 99.35 ms | −0.02% |
  | Electrical, halving–doubling, s = 3, m = 16 | 64.23 ms | 64.19 ms | −0.07% |
  | 8-port static optics (reciprocal ring), s = 8, m = 16 | 318.31 ms | 318.51 ms | +0.06% |

  The optical case uses the SST eight-port backend with finite 64 KiB queues and credits, so the Python model's simplifications do not move the result at this load (`results/sst_spotcheck.json`).
- **Run checks.** Every run asserts dependency order, serial GPU use, byte conservation, and drain-before-remap.

## Limits

- **Transport.** The Python model has no finite switch buffers, credits, headers/FEC or NIC software. Those are captured in SST and spot-checked, not swept.
- **Compute speed.** s is a single uniform speed-up knob. It does not model a specific GPU, its memory capacity or its HBM bandwidth.
- **Controller.** It is a greedy, demand-aware heuristic, not an optimum, and it looks at queued bytes rather than the collective's future schedule. At τ ≥ 10 ms, for halving–doubling at s = 8, this adds 21 ms (k = 1) and 153 ms (k = 2) of exposed communication over the same static wiring. A schedule-aware controller would do no worse than static.
- **Per-port reconfiguration.** The model assumes reconfiguring one port does not disturb other ports on the same switch. A switch that must pause all ports at once would favour isolated PP links; that is the case where the earlier "reservation-only" control applies.
- **Scope.** One iteration from a configured network. 32 GPUs, PP = 4, DP = 8, GPT-3 13B blocks.
- **No power or energy claim.** That is the next step.

## Reproduce

Steps 1–4 need ordinary Python 3 with matplotlib (PyCharm is fine); no SST is needed. From this folder:

```bash
python3 validate.py          # 10 mechanism checks, ~1 min
python3 sweep.py 4           # 432 runs on 4 cores, ~6 min; resumes if interrupted
python3 analyze.py           # tables + figures from results/sweep.jsonl
```

The SST spot-check needs the course container:

```bash
docker exec -it e6488-project-a-review bash
cd /work/experiments/04_decision_map && python3 sst_spotcheck.py
```

One case: `python3 sim.py '{"design":"shared_k0_preempt","algorithm":"halving_doubling","s":8,"m":16,"tau_us":10}'`

## What this means for the research question

*"When does adapting DP connectivity outweigh reconfiguration costs, and when does keeping PP physically isolated help?"*

- **Adapting DP connectivity pays when τ is below roughly 10 ms.** The exact value is set by the break-even formula above. Matching electrical needs τ ≤ ~10–100 µs, which is silicon-photonic switching rather than MEMS.
- **Physical isolation does not pay for itself in performance in this workload family.** It pays off as insurance against a scheduler that cannot prioritise PP, and possibly in power or cost (fewer OCS ports), which the power ledger must now quantify.
- **Next:** power at matched performance (step 6). Then workloads where PP is a larger share of traffic: interleaved 1F1B, deeper pipelines, ZeRO-3/FSDP overlap. These are the most likely places for isolation to win.
