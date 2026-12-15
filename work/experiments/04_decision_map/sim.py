"""Run one case of the decision-map study and return a summary dict.

Case keys: design, algorithm, s, m, tau_us, frame.
design is one of
  ideal | electrical | static_k1 | static_k2 | static_k1_recip |
  shared_k0 | shared_k0_preempt | isolated_k1 | isolated_k2
"""
import json, sys, time
from pathlib import Path
import sys as _sys; from pathlib import Path as _Path
SIM = _Path(__file__).resolve().parents[2] / "sim"; _sys.path.insert(0, str(SIM))  # shared simulator: work/sim
from fabric import Fabric
from workload_scaled import training_graph_scaled

ROOT = Path(__file__).resolve().parent
STATS = json.loads((SIM / "inputs" / "calculon_gpt3_13b_800G.json").read_text())


def build(design, algorithm, tau_ns, frame):
    if design == "ideal": return Fabric("ideal")
    if design == "electrical": return Fabric("electrical", rate=800, frame=frame)
    if design == "electrical400": return Fabric("electrical", rate=400, frame=frame)
    kind, k = design.split("_")[0], int(design.split("_")[1][1])
    if design == "static_k1_recip":
        return Fabric("optical", k=1, policy="static", dp_pattern="ring", reciprocal_ring=True, frame=frame)
    if kind == "static":
        return Fabric("optical", k=k, policy="static", dp_pattern=algorithm, frame=frame)
    return Fabric("optical", k=k, policy="dynamic", dp_pattern=algorithm, tau=tau_ns, frame=frame,
                  pp_preempt=design.endswith("preempt"))


def simulate(case):
    design = case["design"]; algorithm = case["algorithm"]; s = case.get("s", 1); m = case.get("m", 16)
    tau_ns = case.get("tau_us", 0) * 1000; frame = case.get("frame", 262144)
    g = training_graph_scaled(STATS, algorithm, s=s, microbatches=m)
    fab = build(design, algorithm, tau_ns, frame)
    wall = time.monotonic(); fab.load_graph(g); it = fab.run(); wall = time.monotonic() - wall
    fab.check()
    pp = [(end - ready, size) for _, _, _, size, isp, ready, end in fab.flow_log if isp]
    last_b = max(t["finish"] for t in fab.tasks if t["name"].startswith("B_"))
    dp_end = max(end for _, _, _, _, isp, _, end in fab.flow_log if not isp)
    out = dict(case, iteration_ns=it, tasks=fab.finished, sent=fab.sent, received=fab.received,
               reconfigs=fab.reconfigs, pp_mean_us=sum(x for x, _ in pp) / len(pp) / 1e3,
               pp_max_us=max(x for x, _ in pp) / 1e3, last_backward_ns=last_b, last_dp_arrival_ns=dp_end,
               wall_s=wall, checks="pass")
    if fab.windows:
        inter = [act - req for _, _, _, req, _, act in fab.windows]
        out.update(mean_interruption_us=sum(inter) / len(inter) / 1e3, max_interruption_us=max(inter) / 1e3)
    return out


if __name__ == "__main__":
    case = json.loads(sys.argv[1])
    print(json.dumps(simulate(case)))
