"""Pipeline-heavier workloads on the unchanged task/collective primitives.

workload names
  base        PP=4, DP=8, non-interleaved 1F1B (identical to experiments/04_decision_map)
  pp8         PP=8, DP=4, non-interleaved 1F1B, 5 transformer blocks per stage
  interleaved PP=4, DP=8, Megatron interleaved 1F1B with v=2 model chunks of 5 blocks per GPU

The model is the same 40-block GPT-3-13B proxy in every case, so the per-iteration compute is
identical; only how it is split and how often activations cross stages changes.

Interleaved order (Megatron-LM, forward_backward_pipelining_with_interleaving):
  N = m*v chunk-microbatches per GPU; warmup W = min(N, 2*(pp-1-stage) + (v-1)*pp) forwards;
  then one forward + one backward until N forwards are issued; then the remaining backwards.
  k-th forward:  chunk (k//pp) % v,        microbatch (k//(pp*v))*pp + k%pp
  k-th backward: chunk v-1-(k//pp) % v,    microbatch (k//(pp*v))*pp + k%pp
Virtual stage of (stage, chunk) is chunk*pp + stage; activations go to the next virtual stage,
which for stage pp-1 is stage 0 of the same replica (a ring of pipeline links).
"""
from workload import Graph, collective
from workload_scaled import training_graph_scaled

BLOCKS_TOTAL = 40


def workload_shape(name):
    return dict(base=dict(pp=4, dp=8, v=1), pp8=dict(pp=8, dp=4, v=1), interleaved=dict(pp=4, dp=8, v=2))[name]


def build_graph(name, stats, algorithm, s=1.0, m=16):
    sh = workload_shape(name)
    if sh["v"] == 1:
        return training_graph_scaled(stats, algorithm, s=s, microbatches=m, pp=sh["pp"], dp=sh["dp"],
                                     blocks=BLOCKS_TOTAL // sh["pp"])
    return interleaved_graph(stats, algorithm, s=s, microbatches=m, pp=sh["pp"], dp=sh["dp"], v=sh["v"])


def interleaved_graph(stats, algorithm="ring", s=1.0, microbatches=16, pp=4, dp=8, v=2):
    assert microbatches % pp == 0, "Megatron interleaving needs m divisible by pp"
    bpc = BLOCKS_TOTAL // (pp * v)                       # blocks per model chunk
    g = Graph()
    forward = stats["block_fw_time"] * 1e9 / s
    backward = (stats["block_re_time"] + stats["block_agrad_time"] + stats["block_wgrad_time"]) * 1e9 / s
    payload = stats["block_fw_pp_size"]; bucket = stats["block_dp_size"]
    VS = pp * v
    rank_of = lambda replica, stage: replica * pp + stage
    def prev_vs(stage, chunk): return (stage - 1, chunk) if stage > 0 else (pp - 1, chunk - 1)
    def next_vs(stage, chunk): return (stage + 1, chunk) if stage < pp - 1 else (0, chunk + 1)
    last_by_rank = {}
    N = microbatches * v
    for replica in range(dp):
        for stage in range(pp):
            rank = rank_of(replica, stage)
            W = min(N, 2 * (pp - 1 - stage) + (v - 1) * pp)
            fwd = lambda k: ((k // pp) % v, (k // (pp * v)) * pp + k % pp)
            bwd = lambda k: (v - 1 - (k // pp) % v, (k // (pp * v)) * pp + k % pp)
            order = [("F",) + fwd(k) for k in range(W)]
            for i in range(N - W):
                order.append(("F",) + fwd(W + i)); order.append(("B",) + bwd(i))
            order += [("B",) + bwd(i) for i in range(N - W, N)]
            assert len(order) == 2 * N
            previous = None
            for phase, c, mb in order:
                vs = c * pp + stage
                blocks = range(bpc) if phase == "F" else reversed(range(bpc))
                for b in blocks:
                    deps = [previous]
                    if phase == "F" and b == 0 and vs > 0:
                        ps, pc = prev_vs(stage, c); deps.append(f"ppF_r{rank_of(replica, ps)}_c{pc}_m{mb}")
                    if phase == "B":
                        deps.append(f"F_r{rank}_c{c}_m{mb}_b{b}")
                        if b == bpc - 1 and vs < VS - 1:
                            ns, nc = next_vs(stage, c); deps.append(f"ppB_r{rank_of(replica, ns)}_c{nc}_m{mb}")
                    previous = g.add(f"{phase}_r{rank}_c{c}_m{mb}_b{b}", "compute", rank,
                                     ns=forward if phase == "F" else backward, deps=deps)
                if phase == "F" and vs < VS - 1:
                    ns, _ = next_vs(stage, c)
                    g.add(f"ppF_r{rank}_c{c}_m{mb}", "send", rank, rank_of(replica, ns), payload, deps=[previous])
                if phase == "B" and vs > 0:
                    ps, _ = prev_vs(stage, c)
                    g.add(f"ppB_r{rank}_c{c}_m{mb}", "send", rank, rank_of(replica, ps), payload, deps=[previous])
            last_by_rank[rank] = previous
    collectives = {r: [] for r in range(pp * dp)}
    for stage in range(pp):
        ranks = [rank_of(r, stage) for r in range(dp)]
        for c in range(v):
            for b in range(bpc):
                # Bucket released after this block's last backward: the last microbatch of this chunk.
                release = [f"B_r{r}_c{c}_m{microbatches-1}_b{b}" for r in ranks]
                ends = collective(g, f"dp_s{stage}_c{c}_b{b}", ranks, bucket, algorithm, release,
                                  reduction_Bps=2048e9 * .9 * s)
                for r, end in zip(ranks, ends): collectives[r].append(end)
    for rank in range(pp * dp):
        g.add(f"optimizer_r{rank}", "compute", rank, ns=v * bpc * stats["block_optim_time"] * 1e9 / s,
              deps=[last_by_rank[rank]] + collectives[rank])
    return g
