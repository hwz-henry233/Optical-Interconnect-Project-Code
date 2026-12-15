# Presentation outline (14 Dec, 20 minutes)

The course asks for this order: **design and main comparison first, then sensitivity, then limits.** About 14
slides at roughly 80 s each, with 2–3 minutes for questions. Figure paths are relative to `work/experiments/`;
copies of every figure are in `Claude outputs/`.

| # | Slide | Message (one sentence on the slide) | Figure / table | Time |
|---|---|---|---|---|
| 1 | Title and question | When does switching DP circuits pay for its reconfiguration cost, and when does keeping PP on its own fixed links help? | — | 0:40 |
| 2 | Answer first | Fast switches: share all lanes. Slow switches: isolate PP, or don't switch. At thousands of GPUs: isolate PP so the switch only has to span a DP group. MoE: keep the packet switch. | three-row summary | 1:00 |
| 3 | Physical layer | One 800G DR8 module per GPU = 8 × 100G lanes; three real switch classes trade radix for speed (SiPh 32 ports, 10 µs, 10.8 dB; MEMS 136 ports, 10 ms, 2 dB; MEMS 384 ports, 50 ms). SiPh needs extra laser power to close the link budget. | `05_*/figures/fig4_network_power.png`, table from `docs/design.md` | 1:30 |
| 4 | Network layer | Rail-optimized: TP stays on NVLink, PP and DP stay on rail i. Five designs on the same lanes: electrical switch / Clos, fixed fibre, isolated PP + switched DP, shared lanes (greedy), shared lanes (phase-planned). Device limits pick the policy: τ → controller, radix → isolation, lane count → wiring. | diagram (draw) | 1:30 |
| 5 | System layer and method | GPT-3 13B on 32 GPUs (A100/H100/B200-class speeds); steady-state iteration time and energy per iteration (node + network). SST, ASTRA-sim and Calculon for calibration; our event model for sweeps. | — | 1:00 |
| 6 | Calibration | Model within 0.02 % of SST (two-iteration graphs), within 3 % of ASTRA-sim for one all-reduce, within 0.2 % of Calculon's own iteration time for GPT-3 175B and Megatron-1T; coarsening for 8,192-GPU runs changes results by ≤ 0.5 %. | table: `06_*/README.md`, `07_*/results/calculon_crosscheck.csv` | 1:20 |
| 7 | Main comparison | Three regimes by switching time: ≤ 100 µs greedy sharing matches electrical (−0.4 to +2.2 %); 1–30 ms phase-planned sharing (0–17 % slower); ≥ 100 ms don't switch (isolated PP on fixed fibre). | `06_*/figures/fig8_*` (one panel), `fig9_steady_decision_map.png` | 2:00 |
| 8 | Why: the window model | A planned switch is free if τ fits the idle windows before DP starts and after it ends; the model picks the winner in 168/168 cases (τ* ≈ 97 ms for PP=4 ring on B200-class). | `06_*/figures/fig10_*` | 1:30 |
| 9 | Energy | Break-even slowdown x* = ΔP_net / (P_node + P_net,opt): only 1.5–3.6 % against a one-tier 32-GPU switch, 13–19 % against a three-tier fabric (Opus audit). | `06_*/figures/fig7_*`, `05_*/figures/fig5_*` | 1:30 |
| 10 | Sensitivity 1: τ × GPU speed | Faster GPUs shrink the windows, so the boundary moves to faster switches. | `06_*/figures/fig9_steady_decision_map.png` | 1:00 |
| 11 | Scale to thousands of GPUs | Shared lanes need a rail-sized switch (N/8 ports), isolated PP only a DP-group-sized one (N/64): from 512 GPUs only isolation can use the 32-port 10 µs switch, and it is the best optical design (+1.0–1.4 % H100-class, +2.8–4.1 % B200-class at 512–2,048 GPUs; +4.9 / +13.6 % at 4,096 on MEMS). At matched network power the electrical Clos is 6–32 % / 18–82 % slower from 1,024 GPUs. Megatron-1T (PP = 32) keeps isolation on the fast switch to 8,192 GPUs (+2.1 / +5.5 %). | `07_*/figures/fig11_scale_slowdown.png` | 1:40 |
| 12 | Sensitivity 2: τ × cluster size, and energy at scale | As τ grows the winner moves greedy → isolated PP → phase-planned → fixed fibre; at τ = 10 ms phase planning wins up to 1,024 GPUs and isolation from 2,048. Against a 2-tier Clos (115 W per GPU) the break-even slowdown is 7.3–7.5 % (H100) / 5.2–5.4 % (B200): isolated PP saves 5.6–5.9 % / 1.2–2.0 % energy at 1,024–2,048 GPUs. | `07_*/figures/fig12_scale_energy.png`, τ × N table in `07_*/README.md` | 1:30 |
| 13 | MoE: where optics loses | Expert all-to-all every layer: greedy circuits at 1 µs are still 5–17 % slower than the packet switch; fixed wiring with relays 24–61 %. | `08_moe/figures/fig13_moe.png` | 1:20 |
| 14 | Limits and next steps | 32-GPU detail, larger scale via rail symmetry; no MILP-optimal schedule; single-stage switches only; MoE without token imbalance; Python model needs TA sign-off. Next: Latin-square schedule for MoE, multi-stage optical switching. | — | 1:00 |

## Speaker notes worth keeping

- Start every result slide with the electrical baseline in blue; the optical design colours stay the same in
  every figure (shared greedy orange, phase-planned violet, isolated PP + switched DP yellow, fixed fibre aqua).
- Say what "steady state" means once (iteration 2 minus iteration 1) and why it matters: one-iteration
  results overstate sharing by up to 680 ms per iteration.
- On slide 11, be explicit that the scale runs simulate one rail of N/8 GPUs; with TP = 8 inside the node, every
  rail carries identical PP and DP traffic, so one rail gives the cluster's iteration time exactly.
- Likely questions: why not WDM (the proposal's 4 × 25G wavelengths per port all went to one destination; a fibre switch
  steers whole fibres, so the 8 parallel DR8 lanes are the unit that matters, and DR8 is the standard 800G part); why not a multi-stage optical switch (two MEMS stages already exceed the DR8 loss budget); is the
  Python model allowed (calibrated to SST, ASTRA-sim and Calculon; confirm with the TA).
