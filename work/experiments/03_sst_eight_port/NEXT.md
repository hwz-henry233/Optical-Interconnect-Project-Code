# Research decisions after this checkpoint

1. Review the matched table as an interruption-cost experiment. Fixed PP and reservation-only have identical port and queue allocations. The current dynamic controller preserves aggregate connectivity, so it cannot establish the potential benefit of adaptive topology.
2. Implement a demand-aware controller with an explicit optimization objective and decision overhead. Compare against the best reachable static allocation; retain the current periodic controller as a diagnostic control. Add the unreserved k=0 and more heavily reserved k=2 budgets without adding ports.
3. Separate initial configuration cost from repeated iterations with persistent network/controller state. Report warmup and convergence before using the term steady state.
4. Sweep holding interval, recovery time, PP/DP mix, microbatch count and communication intensity. Include cases where isolation loses. Use the same computation assumptions for every network within each workload.
5. Sweep aggregate queue budget and frame size. Keep queue locations explicit. The electrical and optical architectures have different queue distributions even when totals match.
6. Instrument reasons for stalls in the simulator: dependency readiness, GPU resource wait, absent circuit, closed gate and NIC backpressure. Measure overlap and attribute end-to-end changes using the realized critical path rather than summing overlapping stalls.
7. Complete the optical loss budget and receiver sensitivity margin, laser/driver/tuning/switch/NIC power, idle versus active power and electrical transceiver power. Record unknowns and sources. Timing alone does not establish energy savings or physical feasibility.

The reservation control in this checkpoint is inspired by the idea of protecting PP bandwidth; reproducing ACTINA requires its actual topology, scheduler, allocation objective and evaluation configuration. Do not label this implementation an ACTINA reproduction.
