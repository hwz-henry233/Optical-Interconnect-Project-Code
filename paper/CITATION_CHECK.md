# Citation check (13-14 Dec 2026)

Title, authors, venue and year of each reference were compared with its arXiv, Crossref, publisher or vendor page.
The last column says what the report uses the source for and how that claim was checked.

| Key | Checked at | Claim check |
|---|---|---|
| opus | arXiv 2602.12521 | Full text: PP time-multiplexed on photonic rails, sweep 0-1,000 ms, more than 23x lower network power, slowdowns 5.31 / 6.62 / 11.22 / 22.5 % |
| acos | arXiv 2602.17449 | Full text: static linear PP topology, 8 ms delay, reconfigures between collectives |
| flux | arXiv 2609.25949 | MILP, 1 us-1 ms, 8 GPUs, no PP |
| swot | Crossref 10.1145/3808672, arXiv 2510.19322 | MILP, 200 us typical delay. Now cited as the published PACMNET article (the arXiv title lacks "SWOT") |
| delta | arXiv 2603.28096 | Topology static within an iteration |
| mixnet | arXiv 2501.03905 | Keeps an electrical fabric; reconfigures before all-to-all phases |
| topoopt | USENIX NSDI'23 page | One topology per job |
| sipml | Paper PDF | 25 us ring reconfiguration; above about 300 us a one-shot allocation wins |
| zhu2022 | doi 10.1063/5.0070711 | Reconfigures only before an application starts |
| tpuv4, apollo | arXiv 2304.01433, 2208.10041 (PDF) | Per-job slices; Palomar 136 ports, 2 dB worst case, millisecond switching; table of 320- and 384-port alternatives |
| suzuki2019 | JLT 37(1):116-122 | 32x32, 10.8 dB, 1.9 W |
| suzuki2020 | Crossref 10.1109/JLT.2019.2934768 | About 10 us for thermo-optic switching. **Only the search excerpt of the introduction was read, not the full paper.** |
| ciscodr8 | Cisco OSFP 800G data sheet | 8x100G, 1310 nm, 3 dB channel loss, -2.9 to +4 dBm, 16-17 W maximum |
| arista | 7060X5 data sheet | 32x800G model, 548 W typical without transceivers |
| dgxa100, dgxh100, dgxb200 | docs.nvidia.com user guides | Maximum 6.5 / 10.2 / 14.3 kW |
| calculon, astrasim2, megatron, gpt3, deepspeedmoe, sst | Proceedings, arXiv or project pages | Cited as tools, models and schedules |

Scenario values without a published source, flagged as such in the report or its inputs: SiPh driver power (2-30 W per plane),
laser wall-plug efficiency 0.2, connector loss 1 dB (`work/sim/inputs/power_parameters.csv`).
