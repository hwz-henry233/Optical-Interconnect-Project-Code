"""Communication-intensity knobs on top of the unchanged workload generator.

compute_speedup s divides every GPU-side duration (forward, recompute, gradients, optimizer and the
HBM-bound reduction) by s while the network is unchanged. s = 1 is the A100-class Calculon input;
s ~ 3 and s ~ 8 are stylised H100- and B200-class points (dense BF16 throughput ratios ~3.2x and
~7x). It is a single uniform knob, not a model of a specific GPU.

microbatches changes the number of 1F1B microbatches per replica (global batch = 8 x m). The DP
gradient volume per iteration is unchanged, so fewer microbatches raise the communication share.
"""
from workload import Graph, collective


def training_graph_scaled(stats, algorithm="ring", s=1.0, microbatches=16, pp=4, dp=8, blocks=10):
    g = Graph()
    forward = stats["block_fw_time"] * 1e9 / s
    backward = (stats["block_re_time"] + stats["block_agrad_time"] + stats["block_wgrad_time"]) * 1e9 / s
    payload = stats["block_fw_pp_size"]; bucket = stats["block_dp_size"]
    last_by_rank = {}
    for replica in range(dp):
        for stage in range(pp):
            rank = replica * pp + stage
            warmup = min(pp - stage - 1, microbatches)
            phases = [("F", m) for m in range(warmup)]
            for m in range(microbatches - warmup): phases.extend([("F", m + warmup), ("B", m)])
            phases.extend(("B", m) for m in range(microbatches - warmup, microbatches))
            previous = None
            for phase, m in phases:
                for b in (range(blocks) if phase == "F" else reversed(range(blocks))):
                    deps = [previous]
                    if phase == "F" and b == 0 and stage > 0: deps.append(f"ppF_r{rank-1}_m{m}")
                    if phase == "B":
                        deps.append(f"F_r{rank}_m{m}_b{b}")
                        if b == blocks - 1 and stage < pp - 1: deps.append(f"ppB_r{rank+1}_m{m}")
                    previous = g.add(f"{phase}_r{rank}_m{m}_b{b}", "compute", rank,
                                     ns=forward if phase == "F" else backward, deps=deps)
                if phase == "F" and stage < pp - 1:
                    g.add(f"ppF_r{rank}_m{m}", "send", rank, rank + 1, payload, deps=[previous])
                if phase == "B" and stage > 0:
                    g.add(f"ppB_r{rank}_m{m}", "send", rank, rank - 1, payload, deps=[previous])
            last_by_rank[rank] = previous
    collectives = {r: [] for r in range(pp * dp)}
    for stage in range(pp):
        ranks = [r * pp + stage for r in range(dp)]
        for b in range(blocks):
            release = [f"B_r{r}_m{microbatches-1}_b{b}" for r in ranks]
            ends = collective(g, f"dp_s{stage}_b{b}", ranks, bucket, algorithm, release,
                              reduction_Bps=2048e9 * .9 * s)
            for r, end in zip(ranks, ends): collectives[r].append(end)
    for rank in range(pp * dp):
        g.add(f"optimizer_r{rank}", "compute", rank, ns=blocks * stats["block_optim_time"] * 1e9 / s,
              deps=[last_by_rank[rank]] + collectives[rank])
    return g
