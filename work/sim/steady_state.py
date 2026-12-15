"""Run one case for steady-state iteration time. Designs:
  ideal, electrical                      references
  static_k1, static_k2                   pipeline isolated on k fixed lanes per direction; DP planes never move
  isolated_k1, isolated_k2               same fixed PP lanes; DP planes moved by the greedy controller
  shared_k0_preempt, shared2_k0_preempt  greedy demand-aware sharing with PP priority (1 or 2 PP planes to start)
  phase_q1, phase_q2                     Opus-style phase-planned sharing (fabric3.PhaseFabric)
"""
import json, sys, time
from pathlib import Path
from collections import defaultdict
from fabric import Fabric
from phase_controller import PhaseFabric
from single_iteration import build as build_old
from workload_multi import multi_iteration_graph, iteration_of
from workload_pp import workload_shape

ROOT = Path(__file__).resolve().parent
STATS = json.loads((ROOT / "inputs" / "calculon_gpt3_13b_800G.json").read_text())


def build(design, algorithm, tau_ns, frame, pp, ring, n):
    if design.startswith("phase_q"):
        return PhaseFabric(q=int(design[-1]), dp_pattern=algorithm, n=n, pp=pp, tau=tau_ns, frame=frame, pp_ring=ring)
    fab = build_old(design, algorithm, tau_ns, frame, pp, ring)
    assert fab.n == n
    return fab


def simulate(case):
    wl = case.get("workload", "base"); sh = workload_shape(wl); iters = case.get("iterations", 2)
    g = multi_iteration_graph(wl, STATS, case["algorithm"], s=case.get("s", 1), m=case.get("m", 16), iterations=iters)
    fab = build(case["design"], case["algorithm"], case.get("tau_us", 0) * 1000, case.get("frame", 262144),
                sh["pp"], sh["v"] > 1, sh["pp"] * sh["dp"])
    wall = time.monotonic(); fab.load_graph(g); fab.run(); wall = time.monotonic() - wall
    fab.check()
    ends = defaultdict(float)
    for t in fab.tasks: ends[iteration_of(t["name"])] = max(ends[iteration_of(t["name"])], t["finish"])
    ends = [ends[i] for i in range(iters)]
    pp = [(end - ready) for ident, _, _, size, isp, ready, end in fab.flow_log if isp]
    return dict(case, first_ns=ends[0], steady_ns=ends[-1] - ends[-2], ends_ns=ends,
                reconfigs=fab.reconfigs, transitions=getattr(fab, "transitions", 0),
                pp_max_us=max(pp) / 1e3, pp_mean_us=sum(pp) / len(pp) / 1e3,
                sent=fab.sent, received=fab.received, wall_s=wall, checks="pass")


if __name__ == "__main__":
    print(json.dumps(simulate(json.loads(sys.argv[1]))))
