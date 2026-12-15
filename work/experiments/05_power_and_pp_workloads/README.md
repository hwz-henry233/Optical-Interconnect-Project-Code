# Power at matched performance, and pipeline-heavy workloads

> **Update, 6 Dec 2026 — read with `../06_steady_state_controllers/README.md`.** Results 1 and 6 and fig 6 ("isolation never beats sharing") are one-iteration results and are superseded: in steady state, fixed-fibre isolation is the best optical design at ~100 ms switching, and greedy sharing loses to fixed fibre at 1–10 ms (figs 8–9 there). The energy numbers here (result 4, fig 5) charge GPUs only at TDP over one iteration; with whole-node power and steady-state times the savings are smaller: SiPh saves 2–3.5% on A100/H100-class GPUs and at most 2% on B200-class (one case loses 0.6%), and MEMS at 10 ms costs up to 11% more on B200-class GPUs (`results/energy_steady.csv` there). Still valid: the power ledger (result 3, fig 4), the PP-bandwidth finding (result 2) and the link-budget finding (result 5). All numbers below were re-run on 6 Dec and reproduce exactly.

Checkpoint: 30 November 2026, continuing `../04_decision_map`. No earlier file was modified; the hashes of all 919 earlier files were taken before this work started (the hash list was removed in the 7 Dec cleanup).

The folder answers two questions left open by the decision map:

1. **Does PP isolation win when the pipeline carries more of the traffic?** Tested with a deeper pipeline (PP=8 × DP=4) and Megatron's interleaved 1F1B (PP=4, v=2 model chunks).
2. **What is the power and energy cost of each design at matched performance?** Answered with a sourced power ledger that ties each switch technology to its switching time.

## Main results

**1. Isolation never beats sharing once both start from the same wiring.** Across the deep-pipeline and interleaved workloads, 3 GPU speeds and τ from 1 µs to 100 ms, shared lanes with PP priority are better by 15–80 ms at τ ≤ 1 ms, better or tied at 10 ms, and tied at 100 ms, where nothing reconfigures. There is a structural reason: a shared design that never moves its PP lanes *is* the isolated design, so isolation can only win through a weaker scheduler, a switch that must pause every port at once, or lower hardware power.

![Isolation vs sharing](figures/fig6_isolation_vs_sharing.png)

**2. What matters is the amount of PP bandwidth, not isolating it.** The pipeline's share of bytes rises from 4.4% (base) to 9.6% (interleaved) and 19.9% (PP=8):

- **PP=8:** two fixed lanes per neighbour (k=2) beat one (k=1): 112 versus 150 ms exposed communication at s=1, 141 versus 167 ms at s=8.
- **Interleaved:** the reverse holds: 82 versus 104 ms at s=1, 106 versus 171 ms at s=8.
- **Earlier apparent win:** a first run showed "isolation winning" by 20–42 ms on PP=8 at τ ≥ 1 ms. That came only from the shared design starting with k=1 wiring. Started from k=2 wiring (`shared2_k0*`), shared wins again.

**3. Removing the packet switch saves 55–67% of network power.** One 800G DR8 module per GPU, broken out into 8 × 100 Gb/s lanes, replaces two modules per link plus the switch:

| Design (32 GPUs) | Pluggable | Co-packaged optics |
|---|---:|---:|
| Electrical 800G star | 1,572 W | 906 W |
| Static optics, fixed fibre | 512 W | 179 W |
| MEMS OCS, shared / isolated k=1 | 715 / 664 W | 382 / 332 W |
| SiPh OCS, shared / isolated k=1 | 618 / 591 W | 285 / 259 W |

![Network power](figures/fig4_network_power.png)

**4. Saved network power only counts if the iteration doesn't slow down more than it saves.** With GPUs at TDP, an optical design uses less energy per iteration only if

T_opt / T_el < (N·P_gpu + P_net,el) / (N·P_gpu + P_net,opt).

For the SiPh design that allows at most 7.1% slowdown on A100-class GPUs, 4.2% on H100-class and 2.9% on B200-class (`results/energy_breakeven.json`). As GPUs get faster, network power shrinks as a share of the total, so only optics that matches electrical speed still saves energy:

- **SiPh OCS, τ = 10 µs, shared + PP priority:** matches electrical iteration time and uses 2–7% less energy per iteration in all 12 (workload × GPU speed) cases. With co-packaged optics on both sides, the saving is 1–5%.
- **MEMS OCS, τ = 10 ms, best design:** 3–6% less energy at s=1, between 1.5% less and 2.5% more at s=3, and 3–6% *more* at s=8.
- **Static optics:** 4–7% less energy at s=1, but up to 10% more at s=8.

![Energy per iteration](figures/fig5_energy_per_iteration.png)

**5. The fast switch is the one standard modules cannot drive.** The thermo-optic SiPh switch loses 10.8 dB, plus about 1 dB of connectors, against a 3 dB DR8 channel budget: an 8.8 dB gap. Closing it costs only about 11 W of extra laser power across the pod, so the barrier is a custom high-launch-power module or amplifier, not watts. The MEMS switch (≤ 2 dB) fits the standard budget exactly, with no margin left, but switches in milliseconds. **The device-level target this study points to is a microsecond switch with low enough loss for standard modules.**

**6. Isolation's power saving does not change the ranking.** Isolation removes 2 of 8 switch planes: 26 W with SiPh, 51 W with MEMS, which is 0.1–0.4% of system power.

- It is never the lowest-energy optical design in any of the 24 (workload × GPU speed × module scenario) cases.
- It beats sharing on energy only on MEMS at s ≤ 3, by at most 0.4%. In each of those cases, static optics with no switch is lower still.

## Answer to the project question

*When does adapting DP connectivity outweigh reconfiguration cost?* When τ is at most about 10–100 µs, adaptive optics matches the electrical star and saves 2–7% of total energy. Up to about 10 ms it still beats static optics. On GPUs from H100-class up, though, millisecond switching costs more energy than it saves.

*When does keeping PP physically isolated help?* Never for performance or energy in these workloads, once the controller prioritises PP and the starting wiring gives PP the bandwidth it needs. Isolation is worth having as a guarantee: a fabric with fixed PP links never starves the pipeline, even under a scheduler that cannot prioritise it. Without PP priority, the earlier study measured waits of up to 91 ms.

## Credibility checks

- **Workload graphs.** The `base` graph is byte-identical to the decision-map graph. The interleaved graph follows Megatron-LM's warmup, steady-state and cooldown order. Ideal (zero-network) iteration times sit 0.03–0.05 s above the analytic 1F1B formulas, the gap being the DP tail and optimizer step, which the formulas leave out:

  | Workload | Formula | Ideal (simulated) |
  |---|---:|---:|
  | Base | 5.089 s | 5.141 s |
  | PP=8 (graph check run at m=16; the sweep uses m=32) | 3.080 s | 3.110 s |
  | Interleaved | 4.687 s | 4.730 s |

- **Model changes.** The new options in `fabric.py` (PP ring wiring, general halving–doubling partners, `shared_pp_planes`) leave earlier designs bit-identical. For example, shared + PP priority at s=8, τ=10 µs gives 739,526,629.4185 ns, exactly as in the earlier sweep. A shared design starting from k=2 wiring with τ = 1000 s equals static k=2 exactly, with zero reconfigurations.
- **SST spot-check.** The electrical star in SST, in the course Docker container, runs the new task graphs at s = 8. This independently checks the new schedules' dependencies (`results/sst_spotcheck2.json`):

  | Case | SST exposed | Python exposed | Iteration difference | Exposed difference |
  |---|---:|---:|---:|---:|
  | PP=8, halving–doubling | 57.54 ms | 57.43 ms | −0.02% | −0.19% |
  | Interleaved, halving–doubling | 55.77 ms | 55.26 ms | −0.08% | −0.92% |
  | Interleaved, ring | 63.39 ms | 63.35 ms | −0.01% | −0.06% |

  All complete without deadlock, and all pass the dependency checks.
- **Run checks.** All 480 runs pass dependency, serial-GPU and byte-conservation checks.
- **Power inputs.** Every value in `power_parameters.csv` has a source, or is labelled a scenario and given a range. `results/power_sensitivity.csv` varies each one: the network saving stays between 50% and 65%, and SiPh energy per iteration at s=8 between 0.966 and 0.975 of electrical.

## Limits

- **GPU power.** GPUs are charged at TDP for the whole iteration. If stalled GPUs draw less, slower designs are penalised less, and the break-even slowdown grows.
- **Electrical switch power.** The chassis figure is "typical at 50% load" and excludes host NIC power. Host NIC/SerDes power for 800 Gb/s per GPU is the same in every design, so it is left out.
- **Switch power scaling.** MEMS power is scaled linearly by port count from a 136-port switch. SiPh driver/controller power is an unsourced scenario (2–30 W per plane, swept).
- **Not modelled:** cost, reliability and the control plane.
- **Model scope.** The limits of the decision-map model still apply: a greedy controller, per-port reconfiguration, one iteration, 32 GPUs.

## Files

| File | Content |
|---|---|
| `workload_pp.py` | PP=8 and interleaved-1F1B task graphs |
| `fabric.py` | Fabric model; adds PP ring wiring and shared starting wiring |
| `sim2.py`, `sweep2.py` | One case; the 480-run sweep (resumable) |
| `power_parameters.csv` | Power inputs with sources and ranges |
| `power.py` | Ledger, energy per iteration, sensitivity, figures 4–6 |
| `results/sweep_pp.jsonl` | Raw timing results |
| `results/energy_at_matched_performance.csv` | Best design per family × technology × workload × GPU speed, pluggable and CPO |
| `results/network_power_ledger.csv`, `power_sensitivity.csv`, `energy_breakeven.json` | Power tables |
| `sst_spotcheck2.py`, `results/sst_spotcheck2.json` | SST cross-check of the new graphs |

## Reproduce

Plain Python, e.g. in PyCharm; SST is needed only for the spot-check:

```bash
python3 sweep2.py 4      # 480 runs, ~10 min on 4 cores; resumes
python3 power.py         # power tables and figures (also reads ../04_decision_map/results/sweep.jsonl)
# inside the course container:
cd /work/experiments/05_power_and_pp_workloads && python3 sst_spotcheck2.py
```

The source hashes in `results/sweep_pp_manifest.json` are those of the final code. The first 336 runs used the code before `shared_pp_planes` was added, which the regression above shows gives identical results.
