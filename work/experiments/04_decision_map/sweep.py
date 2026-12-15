"""Full decision-map sweep. Resumable: cases already in results/sweep.jsonl are skipped.
Refuses to run unless results/validation.json passes. Usage: python3 sweep.py [workers]"""
import json, sys, hashlib
from multiprocessing import Pool
from pathlib import Path
from sim import simulate

ROOT = Path(__file__).resolve().parent
assert all(r["status"] == "pass" for r in json.loads((ROOT / "results/validation.json").read_text()))
OUT = ROOT / "results/sweep.jsonl"

TAUS_US = [1, 10, 100, 1000, 10000, 100000]
EXTRA_TAUS_US = [300, 2000, 3000, 5000]   # resolve the predicted 2-8 ms break-even (m = 16 only)
STATIC = ["ideal", "electrical", "static_k1", "static_k2"]
DYNAMIC = ["isolated_k1", "isolated_k2", "shared_k0", "shared_k0_preempt"]


def cases():
    for m in (16, 4):
        for s in (1, 3, 8):
            for algorithm in ("ring", "halving_doubling"):
                for d in STATIC: yield dict(design=d, algorithm=algorithm, s=s, m=m)
                for d in DYNAMIC:
                    for tau in TAUS_US + (EXTRA_TAUS_US if m == 16 else []):
                        yield dict(design=d, algorithm=algorithm, s=s, m=m, tau_us=tau)


def key(c): return json.dumps({k: c.get(k) for k in ("design", "algorithm", "s", "m", "tau_us")}, sort_keys=True)


if __name__ == "__main__":
    done = set()
    if OUT.exists():
        good = []
        for l in OUT.read_text().splitlines():
            try: good.append(json.loads(l))
            except json.JSONDecodeError: pass   # line cut off by an interrupted run
        OUT.write_text("".join(json.dumps(r) + "\n" for r in good))
        done = {key(r) for r in good}
    todo = [c for c in cases() if key(c) not in done]
    src = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in ROOT.glob("*.py")}
    (ROOT / "results/sweep_manifest.json").write_text(json.dumps(dict(source_sha256=src, cases=len(list(cases()))), indent=1))
    print(f"{len(todo)} cases to run", flush=True)
    with Pool(int(sys.argv[1]) if len(sys.argv) > 1 else 4) as pool, OUT.open("a") as f:
        for r in pool.imap_unordered(simulate, todo):
            f.write(json.dumps(r) + "\n"); f.flush()
            print(r["design"], r["algorithm"], r["s"], r["m"], r.get("tau_us"), f'{r["iteration_ns"]/1e9:.6f}', flush=True)
    print("SWEEP COMPLETE", flush=True)
