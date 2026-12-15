"""MoE sweep (experiment 08): expert-parallel all-to-all on the 32-GPU pod. Resumable.
usage: python3 sweep.py [workers]

Workload: sim/workload_moe.py (GPT-3 13B backbone, 8 experts top-2, EP = DP = 8, PP = 4, 16
microbatches, halving-doubling DP all-reduce of attention weights), two back-to-back iterations.
Designs and the routing they need:
  electrical            direct (one 800G port, nonblocking star)
  static_k1 / k2        hypercube relay over the fixed halving-doubling wiring (no switch)
  phase_q1              hypercube relay; PP lanes join DP at phase boundaries (MEMS-class tau)
  shared_k0_preempt     direct; circuits set up on demand (greedy), PP priority
  isolated_k1           direct; fixed PP lanes, the other 6 lanes switched on demand
"""
import json, sys, time
from multiprocessing import Pool
from pathlib import Path

HERE = Path(__file__).resolve().parent
SIM = next(p / "sim" for p in HERE.parents if (p / "sim" / "workload_moe.py").exists())
sys.path.insert(0, str(SIM))
from rail import build                      # noqa: E402
from workload_moe import moe_graph, MOE     # noqa: E402

STATS = json.loads((SIM / "inputs" / "calculon_gpt3_13b_800G.json").read_text())
OUT = HERE / "results" / "moe_all.jsonl"
ROUTING = {"electrical": "direct", "ideal": "direct", "static_k1": "hypercube", "static_k2": "hypercube",
           "phase_q1": "hypercube", "shared_k0_preempt": "direct", "isolated_k1": "direct"}


def cases():
    for s in (8, 3):
        for d in ("ideal", "electrical", "static_k1"): yield dict(design=d, s=s, tau_us=0)
        yield dict(design="phase_q1", s=s, tau_us=10000)
        for tau in (1, 10, 100): yield dict(design="shared_k0_preempt", s=s, tau_us=tau)
        yield dict(design="isolated_k1", s=s, tau_us=10)


def key(c): return json.dumps({k: c[k] for k in ("design", "s", "tau_us")}, sort_keys=True)


def simulate(c):
    routing = ROUTING[c["design"]]
    g = moe_graph(STATS, "halving_doubling", s=c["s"], routing=routing, iterations=2)
    fab = build(c["design"], "halving_doubling", c["tau_us"] * 1000, 262144, 32, 4)
    wall = time.monotonic(); fab.load_graph(g); fab.run(); fab.check(); wall = time.monotonic() - wall
    ends = {}
    for t in fab.tasks:
        it = int(t["name"].rsplit("@", 1)[1]); ends[it] = max(ends.get(it, 0.0), t["finish"])
    a2a = [(end - ready) for ident, _, _, size, isp, ready, end in fab.flow_log if fab.tasks[ident]["name"].startswith("a2a")]
    return dict(c, routing=routing, first_ns=ends[0], steady_ns=ends[1] - ends[0], reconfigs=fab.reconfigs,
                a2a_msgs=len(a2a), a2a_mean_us=sum(a2a) / max(len(a2a), 1) / 1e3, sent=fab.sent, received=fab.received,
                moe=MOE, wall_s=wall, checks="pass")


if __name__ == "__main__":
    done = set()
    if OUT.exists(): done = {key(json.loads(l)) for l in OUT.read_text().splitlines() if l.strip()}
    todo = [c for c in cases() if key(c) not in done]
    print(len(todo), "cases", flush=True)
    with Pool(int(sys.argv[1]) if len(sys.argv) > 1 else 1) as pool, OUT.open("a") as f:
        for r in pool.imap_unordered(simulate, todo, chunksize=1):
            f.write(json.dumps(r) + "\n"); f.flush()
            print(r["design"], r["s"], r["tau_us"], f"{r['steady_ns']/1e6:.1f} ms wall {r['wall_s']:.0f}s", flush=True)
    print("MOE SWEEP COMPLETE", flush=True)
