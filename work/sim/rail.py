"""Rail-level simulation of large rail-optimized clusters (scale study, experiment 07).

Cluster: nodes of 8 GPUs joined by NVLink, which carries tensor parallelism (TP = 8) and is not
part of the modelled fabric. GPU i of every node attaches to scale-out rail i. With pipeline (PP)
and data (DP) parallelism mapped across nodes, every PP and DP message stays on its own rail and
all 8 rails carry identical traffic, so one rail of N/8 GPUs gives the iteration time of the whole
N-GPU cluster exactly. Rail ranks use the simulator's convention: rank = replica * pp + stage.

Inputs come from Calculon (experiments/07_scale_and_models/calculon_models.py): per-GPU block
times (compute + exposed NVLink TP time) and per-GPU message sizes.

Two coarsenings keep thousand-GPU runs tractable; both are checked against the fine setting in
experiment 07 (results/convergence.csv):
  g      super-block size: g consecutive transformer blocks form one compute task and one DP bucket
  frame  network frame size (default 4 MiB instead of 256 KiB)

Electrical baseline: a rail-optimized, nonblocking Clos of 64 x 800G switches (51.2 Tb/s class).
One tier up to 64 GPUs per rail, two tiers up to 2048, three tiers beyond; the fixed path latency
grows with the number of switch hops (50 ns access each side + 825 ns per switch hop).
"""
import time
import fabric as F
from fabric import Fabric
from phase_controller import PhaseFabric
from workload import Graph
from workload_scaled import training_graph_scaled

TIMES = ("block_fw_time", "block_re_time", "block_agrad_time", "block_wgrad_time", "block_optim_time")
SWITCH_RADIX = 64


def clos_tiers(rail_gpus):
    if rail_gpus <= SWITCH_RADIX: return 1
    if rail_gpus <= SWITCH_RADIX * SWITCH_RADIX // 2: return 2
    return 3


def clos_latency_ns(rail_gpus):
    return 100.0 + (2 * clos_tiers(rail_gpus) - 1) * 825.0


def grouped_stats(stats, g):
    out = dict(stats)
    for k in TIMES + ("block_dp_size",): out[k] = stats[k] * g
    return out


def rail_graph(stats, algorithm, s, dp, g=1, iterations=2):
    """Back-to-back iterations of 1F1B on one rail; iteration i's tasks carry the suffix '@i'."""
    pp = stats["pp"]; blocks = stats["blocks_per_stage"] // g
    assert blocks * g == stats["blocks_per_stage"], "g must divide the blocks per stage"
    m = stats["global_batch"] // dp
    st = grouped_stats(stats, g); out = Graph()
    for it in range(iterations):
        gi = training_graph_scaled(st, algorithm, s=s, microbatches=m, pp=pp, dp=dp, blocks=blocks)
        first = {}
        for r in gi.rows:
            if r["type"] == "compute" and r["rank"] not in first: first[r["rank"]] = r["name"]
        for r in gi.rows:
            deps = [f"{d}@{it}" for d in r["deps"]]
            if it > 0 and first.get(r["rank"]) == r["name"]: deps.append(f"optimizer_r{r['rank']}@{it-1}")
            out.add(f"{r['name']}@{it}", r["type"], r["rank"], r["dst"], r["bytes"], r["duration_ns"], deps)
    return out, m


def build(design, algorithm, tau_ns, frame, n, pp):
    kw = dict(n=n, pp=pp, frame=frame)
    if design == "ideal": return Fabric("ideal", n=n, pp=pp)
    if design == "electrical": return Fabric("electrical", rate=800, **kw)
    if design.startswith("electrical_g"):   # electrical at a reduced per-GPU rate (Gb/s), for matched-power runs
        return Fabric("electrical", rate=float(design[len("electrical_g"):]), **kw)
    if design.startswith("phase_q"): return PhaseFabric(q=int(design[-1]), dp_pattern=algorithm, tau=tau_ns, **kw)
    kind, k = design.split("_")[0], int(design.split("_")[1][1])
    if kind == "static": return Fabric("optical", k=k, policy="static", dp_pattern=algorithm, **kw)
    if kind == "isolated": return Fabric("optical", k=k, policy="dynamic", dp_pattern=algorithm, tau=tau_ns, **kw)
    return Fabric("optical", k=0, policy="dynamic", dp_pattern=algorithm, tau=tau_ns, pp_preempt=True,
                  shared_pp_planes=2 if kind == "shared2" else 1, **kw)


def simulate(case, stats):
    """case: N, algorithm, s, design, tau_us, g, frame, iterations. stats: rail stats dict."""
    pp = stats["pp"]; N = case["N"]; dp = N // (8 * pp); n = pp * dp
    g, m = rail_graph(stats, case["algorithm"], case["s"], dp, case.get("g", 1), case.get("iterations", 2))
    fab = build(case["design"], case["algorithm"], case.get("tau_us", 0) * 1000, case.get("frame", 4 << 20), n, pp)
    saved = F.LAT_E; F.LAT_E = clos_latency_ns(n)
    try:
        wall = time.monotonic(); fab.load_graph(g); fab.run(); wall = time.monotonic() - wall
        fab.check()
    finally:
        F.LAT_E = saved
    ends = {}
    for t in fab.tasks:
        it = int(t["name"].rsplit("@", 1)[1]); ends[it] = max(ends.get(it, 0.0), t["finish"])
    ends = [ends[i] for i in sorted(ends)]
    pp_lat = [(end - ready) for _, _, _, size, isp, ready, end in fab.flow_log if isp]
    return dict(case, model=stats["model"], dp=dp, rail_gpus=n, microbatches=m, clos_tiers=clos_tiers(n),
                first_ns=ends[0], steady_ns=ends[-1] - ends[-2] if len(ends) > 1 else ends[0], ends_ns=ends,
                reconfigs=fab.reconfigs, pp_max_us=max(pp_lat) / 1e3 if pp_lat else 0.0,
                pp_mean_us=sum(pp_lat) / len(pp_lat) / 1e3 if pp_lat else 0.0,
                tasks=len(fab.tasks), sent=fab.sent, received=fab.received, wall_s=wall, checks="pass")
