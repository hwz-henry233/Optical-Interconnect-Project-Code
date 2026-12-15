# Course requirements → where this project meets them

Source: `ELEN_E6488_research_26.pdf` (project description). Paths are relative to `work/`.

| Requirement | Where | Status |
|---|---|---|
| **Design at three layers; one focus layer, justified** | `docs/design.md` (physical, network, system tables); focus = network layer (proposal) | Done |
| Physical: channel plan, modulator/receiver energy, laser power, link budget, switch type, radix, loss, reconfiguration time | `docs/design.md`, `sim/inputs/power_parameters.csv`, `experiments/05_power_and_pp_workloads` (link budget, fig 4) | Done; the DR8 design uses parallel fibre lanes, not WDM (the proposal's 4-λ plan was replaced by standard 800G DR8 modules) |
| Network: topology, routing, switching, flow control, reconfiguration policy, **how device limits constrain them** | `docs/design.md`; switching time → policy (06, figs 8–10); radix → isolation at scale (07, figs 11–12); lane budget → wiring (07, 08); loss → usable switch (05) | Done |
| System: workload, mapping, end-to-end metric | `docs/design.md`; metric = steady-state iteration time, plus energy per iteration | Done |
| **Simulation with the course tools on a justified workload** | SST (01–03 and spot-checks in 04–06), ASTRA-sim (06 `astra_check/`), Calculon (01 inputs, 07 `calculon_models.py`), plus the team's Python model (`sim/`) calibrated against SST | Done; confirm with the TA that the Python model counts as approved team code (the proposal names SST and Calculon) |
| **1. Calibration** (reproduce a known result) | 01: SST vs L + S/R and the ring formula 2(n−1)α + 2(n−1)S/(nR); 04: Python electrical model within 0.007 % of SST; 06: steady state within 0.02 % of SST, all-reduce within 3 % of ASTRA-sim; 05: 1F1B formula vs simulated ideal; 07: within 0.2 % of Calculon's own iteration time for GPT-3 175B and Megatron-1T | Done |
| **2. Baseline comparison** at the same workload, scale and resources or power | Same workload and scale everywhere; matched per-GPU bandwidth (800 Gb/s) with power and energy reported (05, 06, 07); **matched network power** (electrical Clos at the 128–300 Gb/s per GPU that ~18.5 W buys: 6–82 % slower than the optical design from 1,024 GPUs, 07) | Done |
| **3. Sensitivity** over ≥ 2 parameters, locating where the outcome flips | τ × GPU speed (04, 06: fig 9); τ × cluster size / switch radix (07: fig 11, `scale_tau_sensitivity.csv`); power inputs (05: `power_sensitivity.csv`); closed forms: τ* (04), window model (06), energy break-even x* (06) | Done |
| **4. Analysis of mechanisms** for each gain or loss | DP bandwidth vs reconfiguration windows (06 window model, 168/168 verdicts); radix (07); all-to-all lane matching and relaying (08); network share of node power (06, 07) | Done |
| **Conditions where photonics wins and where it does not** | Wins: fast switching at small scale; isolated PP + fast DP switching at 0.5–2k GPUs; energy at scale against multi-tier Clos. Loses: slow switching on fast GPUs (06), MoE all-to-all (08), radix limits for shared lanes (07) | Done |
| **Novelty** | isolated vs shared PP compared directly; steady-state correction; radix argument for isolation at scale; energy audit of Opus; window model | See `experiments/06_steady_state_controllers/README.md` (related work) |
| Presentation: design and main comparison → sensitivity → limits | `docs/presentation_outline.md` | Outline ready |
| Paper repository: configurations, scripts, raw results | everything under `work/`; raw results in each `experiments/*/results/` | Done |
