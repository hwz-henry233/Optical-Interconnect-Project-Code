"""Mixture-of-experts (MoE) training graph: expert-parallel all-to-all on the scale-out fabric.

Model: the GPT-3 13B backbone of the base workload (hidden 5140, sequence 2048, microbatch 1,
40 blocks, PP = 4, DP = 8) with every feed-forward layer replaced by E = 8 experts, top-2 routing.
Expert parallelism spans the data-parallel group of each stage (EP = DP = 8, DeepSpeed-MoE style):
each GPU holds one expert per block, so expert weights are not replicated and only attention
weights are all-reduced over DP.

Per block and microbatch, on every GPU:
  forward   attention -> dispatch all-to-all -> expert FFN -> combine all-to-all
  backward  combine-gradient all-to-all -> expert backward -> dispatch-gradient all-to-all -> attention backward
Each all-to-all sends tokens*hidden*2 B*top_k/EP to each of the 7 peers (about 5.3 MB here).

Compute split (per token, from the dense block's FLOPs): attention 8h^2 + 4sh, FFN 16h^2. The
expert part runs top_k times the dense FFN work (each GPU's expert receives top_k x tokens on
average). Recompute and gradient times split in the same proportion. Calculon block times are the
dense reference; the expert share is scaled analytically (Calculon has no MoE model).

Routing: "direct" sends each message straight to its destination (electrical switch, or optical
designs that set up circuits on demand). "hypercube" relays it over the static XOR wiring of the
halving-doubling planes (partners 1, 2, 4 in DP index), store-and-forward per message at each
intermediate GPU; that is how a fabric with fixed circuits reaches peers it is not wired to.
"""
from workload import Graph, collective

MOE = dict(hidden=5140, seq=2048, microbatch=1, experts_per_group=8, top_k=2, bytes_per_value=2)


def moe_shares(hidden, seq):
    attn = 8 * hidden ** 2 + 4 * seq * hidden; ffn = 16 * hidden ** 2
    return attn / (attn + ffn), ffn / (attn + ffn)


def route(src_i, dst_i, routing):
    """Sequence of DP indices from src to dst (inclusive)."""
    if routing == "direct": return [src_i, dst_i]
    path, cur, d = [src_i], src_i, 1
    while cur != dst_i:
        if (cur ^ dst_i) & d: cur ^= d; path.append(cur)
        d <<= 1
    return path


def moe_iteration(stats, algorithm, s, m, pp, dp, blocks, routing, moe=MOE):
    """One training iteration as its own Graph (no iteration suffix)."""
    g = Graph()
    a_sh, f_sh = moe_shares(moe["hidden"], moe["seq"]); k = moe["top_k"]
    fw = stats["block_fw_time"] * 1e9 / s
    bw = (stats["block_re_time"] + stats["block_agrad_time"] + stats["block_wgrad_time"]) * 1e9 / s
    attn_f, exp_f, attn_b, exp_b = fw * a_sh, fw * f_sh * k, bw * a_sh, bw * f_sh * k
    a2a = moe["seq"] * moe["microbatch"] * moe["hidden"] * moe["bytes_per_value"] * k // dp
    payload = stats["block_fw_pp_size"]
    bucket = int(stats["block_dp_size"] * a_sh) // dp * dp          # attention weights only
    rank = lambda rep, st: rep * pp + st
    tn = lambda name: name

    def all_to_all(kind, stage, mb, b, deps_of):
        """kind in D (dispatch), C (combine), G1, G2. deps_of(src_rank) -> deps of the first hop.
        Returns {dst_rank: [final-hop task names from every peer]}."""
        incoming = {rank(i, stage): [] for i in range(dp)}
        for i in range(dp):
            for j in range(dp):
                if i == j: continue
                path = route(i, j, routing); prev = deps_of(rank(i, stage))
                for h, (u, v) in enumerate(zip(path, path[1:])):
                    name = g.add(tn(f"a2a{kind}_r{rank(i, stage)}_to{rank(j, stage)}_m{mb}_b{b}_h{h}"), "send",
                                 rank(u, stage), rank(v, stage), a2a, deps=prev)
                    prev = [name]
                incoming[rank(j, stage)].append(prev[0])
        return incoming

    # Every replica runs the same 1F1B order, so the all-to-alls of a stage line up across replicas.
    last = {}
    for stage in range(pp):
        warmup = min(pp - stage - 1, m)
        phases = [("F", x) for x in range(warmup)]
        for x in range(m - warmup): phases.extend([("F", x + warmup), ("B", x)])
        phases.extend(("B", x) for x in range(m - warmup, m))
        prev = {rank(i, stage): [] for i in range(dp)}
        for phase, mb in phases:
            if phase == "F":
                for b in range(blocks):
                    att = {}
                    for i in range(dp):
                        r = rank(i, stage); deps = list(prev[r])
                        if b == 0 and stage > 0: deps.append(tn(f"ppF_r{r-1}_m{mb}"))
                        att[r] = g.add(tn(f"FA_r{r}_m{mb}_b{b}"), "compute", r, ns=attn_f, deps=deps)
                    inc = all_to_all("D", stage, mb, b, lambda r: [att[r]])
                    ex = {r: g.add(tn(f"FX_r{r}_m{mb}_b{b}"), "compute", r, ns=exp_f, deps=[att[r]] + inc[r]) for r in att}
                    inc = all_to_all("C", stage, mb, b, lambda r: [ex[r]])
                    for r in att: prev[r] = [ex[r]] + inc[r]
                for i in range(dp):
                    r = rank(i, stage)
                    if stage < pp - 1:
                        g.add(tn(f"ppF_r{r}_m{mb}"), "send", r, r + 1, payload, deps=prev[r])
            else:
                for b in reversed(range(blocks)):
                    start = {}
                    for i in range(dp):
                        r = rank(i, stage); deps = list(prev[r]) + [tn(f"FX_r{r}_m{mb}_b{b}")]
                        if b == blocks - 1 and stage < pp - 1: deps.append(tn(f"ppB_r{r+1}_m{mb}"))
                        start[r] = deps
                    inc = all_to_all("G1", stage, mb, b, lambda r: start[r])
                    xb = {r: g.add(tn(f"BX_r{r}_m{mb}_b{b}"), "compute", r, ns=exp_b, deps=start[r] + inc[r]) for r in start}
                    inc = all_to_all("G2", stage, mb, b, lambda r: [xb[r]])
                    for r in start:
                        prev[r] = [g.add(tn(f"B_r{r}_m{mb}_b{b}"), "compute", r, ns=attn_b, deps=[xb[r]] + inc[r])]
                for i in range(dp):
                    r = rank(i, stage)
                    if stage > 0: g.add(tn(f"ppB_r{r}_m{mb}"), "send", r, r - 1, payload, deps=prev[r])
        for i in range(dp): last[rank(i, stage)] = prev[rank(i, stage)]
    ends = {r: [] for r in range(pp * dp)}
    for stage in range(pp):
        ranks = [rank(i, stage) for i in range(dp)]
        for b in range(blocks):
            release = [tn(f"B_r{r}_m{m-1}_b{b}") for r in ranks]
            out = collective(g, tn(f"dp_s{stage}_b{b}"), ranks, bucket, algorithm, release, reduction_Bps=2048e9 * .9 * s)
            for r, e in zip(ranks, out): ends[r].append(e)
    for r in range(pp * dp):
        g.add(f"optimizer_r{r}", "compute", r, ns=blocks * stats["block_optim_time"] * 1e9 / s, deps=last[r] + ends[r])
    return g


def moe_graph(stats, algorithm="halving_doubling", s=1.0, m=16, pp=4, dp=8, blocks=10, routing="direct", iterations=2):
    """Back-to-back iterations (suffix '@i'); a rank's first compute waits for its previous optimizer step."""
    out = Graph()
    for it in range(iterations):
        gi = moe_iteration(stats, algorithm, s, m, pp, dp, blocks, routing)
        first = {}
        for r in gi.rows:
            if r["type"] == "compute" and r["rank"] not in first: first[r["rank"]] = r["name"]
        for r in gi.rows:
            deps = [f"{d}@{it}" for d in r["deps"]]
            if it > 0 and first.get(r["rank"]) == r["name"]: deps.append(f"optimizer_r{r['rank']}@{it-1}")
            out.add(f"{r['name']}@{it}", r["type"], r["rank"], r["dst"], r["bytes"], r["duration_ns"], deps)
    return out
