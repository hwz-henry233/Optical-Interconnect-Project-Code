"""Back-to-back training iterations, for steady-state iteration time.

One iteration of a single-iteration graph hides the cost of putting shared optical lanes back
into their pipeline (PP) circuits for the next iteration. Chaining iterations exposes it.
Iteration i's tasks get the suffix "@i". The first compute task of every rank in iteration i+1
depends on that rank's optimizer step in iteration i (a GPU cannot start the next forward pass
before its own weights are updated). Other ranks may still be finishing iteration i, so
iterations can overlap across ranks, as in a real job.

steady-state iteration time = finish(iteration 1) - finish(iteration 0), measured in one run.
"""
from workload import Graph
from workload_pp import build_graph


def multi_iteration_graph(name, stats, algorithm, s=1.0, m=16, iterations=2):
    out = Graph()
    for it in range(iterations):
        g = build_graph(name, stats, algorithm, s=s, m=m)
        first_compute = {}
        for r in g.rows:
            if r["type"] == "compute" and r["rank"] not in first_compute:
                first_compute[r["rank"]] = r["name"]
        for r in g.rows:
            deps = [f"{d}@{it}" for d in r["deps"]]
            if it > 0 and first_compute.get(r["rank"]) == r["name"]:
                deps.append(f"optimizer_r{r['rank']}@{it-1}")
            out.add(f"{r['name']}@{it}", r["type"], r["rank"], r["dst"], r["bytes"], r["duration_ns"], deps)
    return out


def iteration_of(name):
    return int(name.rsplit("@", 1)[1])
