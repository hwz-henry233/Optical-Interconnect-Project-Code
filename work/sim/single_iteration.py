"""Run one case on a named workload (base | pp8 | interleaved). Same designs as experiments/04_decision_map/sim.py."""
import json, sys, time
from pathlib import Path
from fabric import Fabric
from workload_pp import build_graph, workload_shape

ROOT = Path(__file__).resolve().parent
STATS = json.loads((ROOT / "inputs" / "calculon_gpt3_13b_800G.json").read_text())


def build(design, algorithm, tau_ns, frame, pp, ring):
    kw = dict(pp=pp, frame=frame)
    if design == "ideal": return Fabric("ideal", pp=pp)
    if design == "electrical": return Fabric("electrical", rate=800, **kw)
    kind, k = design.split("_")[0], int(design.split("_")[1][1])
    if kind == "static":
        return Fabric("optical", k=k, policy="static", dp_pattern=algorithm, pp_ring=ring, **kw)
    # shared_k0 starts from k=1-like wiring; shared2_k0 starts from the k=2 wiring (2 PP planes per direction)
    return Fabric("optical", k=k, policy="dynamic", dp_pattern=algorithm, tau=tau_ns, pp_ring=ring,
                  pp_preempt=design.endswith("preempt"), shared_pp_planes=2 if kind == "shared2" else 1, **kw)


def simulate(case):
    wl = case.get("workload", "base"); sh = workload_shape(wl)
    g = build_graph(wl, STATS, case["algorithm"], s=case.get("s", 1), m=case.get("m", 16))
    fab = build(case["design"], case["algorithm"], case.get("tau_us", 0) * 1000, case.get("frame", 262144),
                sh["pp"], sh["v"] > 1)
    wall = time.monotonic(); fab.load_graph(g); it = fab.run(); wall = time.monotonic() - wall
    fab.check()
    pp = [(end - ready, size) for _, _, _, size, isp, ready, end in fab.flow_log if isp]
    pp_bytes = sum(sz for _, sz in pp); all_bytes = fab.sent
    out = dict(case, iteration_ns=it, tasks=fab.finished, sent=fab.sent, received=fab.received,
               pp_bytes=pp_bytes, pp_byte_share=pp_bytes / all_bytes, reconfigs=fab.reconfigs,
               pp_mean_us=sum(x for x, _ in pp) / len(pp) / 1e3, pp_max_us=max(x for x, _ in pp) / 1e3,
               wall_s=wall, checks="pass")
    return out


if __name__ == "__main__":
    print(json.dumps(simulate(json.loads(sys.argv[1]))))
