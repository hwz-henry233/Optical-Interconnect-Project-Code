"""PP-heavy workload sweep. Resumable; usage: python3 sweep2.py [workers]
Global batch is 128 sequences in every workload: pp8 has DP=4 so it uses m=32 microbatches."""
import json, sys, hashlib
from multiprocessing import Pool
from pathlib import Path
import sys as _sys; from pathlib import Path as _Path
SIM = _Path(__file__).resolve().parents[2] / "sim"; _sys.path.insert(0, str(SIM))  # shared simulator: work/sim
from single_iteration import simulate

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "results/sweep_pp.jsonl"
TAUS_US = [1, 10, 100, 1000, 10000, 100000]
STATIC = ["ideal", "electrical", "static_k1", "static_k2"]
DYNAMIC = ["isolated_k1", "isolated_k2", "shared_k0", "shared_k0_preempt", "shared2_k0", "shared2_k0_preempt"]
WORKLOADS = [("pp8", 32), ("interleaved", 16)]


def cases():
    for wl, m in WORKLOADS:
        for s in (1, 3, 8):
            for algorithm in ("ring", "halving_doubling"):
                for d in STATIC: yield dict(workload=wl, design=d, algorithm=algorithm, s=s, m=m)
                for d in DYNAMIC:
                    for tau in TAUS_US: yield dict(workload=wl, design=d, algorithm=algorithm, s=s, m=m, tau_us=tau)


def key(c): return json.dumps({k: c.get(k) for k in ("workload", "design", "algorithm", "s", "m", "tau_us")}, sort_keys=True)


if __name__ == "__main__":
    good = []
    if OUT.exists():
        for l in OUT.read_text().splitlines():
            try: good.append(json.loads(l))
            except json.JSONDecodeError: pass
        OUT.write_text("".join(json.dumps(r) + "\n" for r in good))
    done = {key(r) for r in good}
    todo = [c for c in cases() if key(c) not in done]
    src = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in ROOT.glob("*.py")}
    (ROOT / "results/sweep_pp_manifest.json").write_text(json.dumps(dict(source_sha256=src, cases=len(list(cases()))), indent=1))
    print(f"{len(todo)} cases to run", flush=True)
    with Pool(int(sys.argv[1]) if len(sys.argv) > 1 else 4) as pool, OUT.open("a") as f:
        for r in pool.imap_unordered(simulate, todo):
            f.write(json.dumps(r) + "\n"); f.flush()
    print("SWEEP COMPLETE", flush=True)
