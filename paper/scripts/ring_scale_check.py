"""Extra runs for the paper: ring all-reduce at 2,048-8,192 GPUs (GPT-3 175B), which the
07_scale_and_models sweep stops short of (it runs ring up to 1,024 GPUs).

Uses the unchanged project simulator and the unchanged 07 inputs; writes only to paper/data/.
The first two cases repeat published 07 results as a regression check.
Usage: python3 ring_scale_check.py <path to work/> [workers]
"""
import csv, json, sys
from multiprocessing import Pool
from pathlib import Path

WORK = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[2] / "work"
sys.path.insert(0, str(WORK / "sim"))
from rail import simulate  # noqa: E402

M = "gpt3_175b_tp8_pp8"
STATS = json.loads((WORK / "experiments/07_scale_and_models/inputs" / M / "rail_stats.json").read_text())
OUT = Path(__file__).resolve().parents[1] / "data" / "ring_scale_check.csv"
FIELDS = ["model", "N", "algorithm", "s", "design", "tau_us", "steady_ms", "checks"]


def cases():
    base = dict(model=M, algorithm="ring", g=4, frame=4 << 20, tag="paper_ring_check")
    for s in (3, 8):
        yield dict(base, N=1024, s=s, design="phase_q2", tau_us=10000)      # regression: 9057.6 / 3496.0 ms
    for s in (3, 8):
        for N in (2048, 4096, 8192):
            for d in ("ideal", "electrical", "static_k1", "static_k2"):
                yield dict(base, N=N, s=s, design=d, tau_us=0)
        for q in (1, 2):                                                   # rail = 256 ports: 384-port MEMS, 50 ms
            yield dict(base, N=2048, s=s, design=f"phase_q{q}", tau_us=50000)


def run(c):
    r = simulate(c, STATS)
    return dict({k: c[k] for k in FIELDS if k in c}, steady_ms=round(r["steady_ns"] / 1e6, 2), checks=r["checks"])


if __name__ == "__main__":
    with Pool(int(sys.argv[2]) if len(sys.argv) > 2 else 4) as p:
        rows = []
        for r in p.imap(run, cases()):
            rows.append(r); print(r, flush=True)
    with OUT.open("w", newline="") as f:
        w = csv.DictWriter(f, FIELDS); w.writeheader(); w.writerows(rows)
