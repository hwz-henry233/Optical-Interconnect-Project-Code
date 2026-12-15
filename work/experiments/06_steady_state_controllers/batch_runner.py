"""Run sweep3 cases in time-boxed batches (for shells that stop long commands).
usage: python3 batch_runner.py WORKLOAD [workers] [budget_s]   appends to results/sweep_steady_<WORKLOAD>.jsonl"""
import json, sys, time
from multiprocessing import Pool
from pathlib import Path
from sweep import cases, key
import sys as _sys; from pathlib import Path as _Path
SIM = _Path(__file__).resolve().parents[2] / "sim"; _sys.path.insert(0, str(SIM))  # shared simulator: work/sim
from steady_state import simulate

ROOT = Path(__file__).resolve().parent
wl = sys.argv[1]; workers = int(sys.argv[2]) if len(sys.argv) > 2 else 4; budget = float(sys.argv[3]) if len(sys.argv) > 3 else 100
out = ROOT / "results/steady_all.jsonl"
done = set()
for p in (out,):
    if p.exists():
        for l in p.read_text().splitlines():
            try: done.add(key(json.loads(l)))
            except json.JSONDecodeError: pass
todo = [c for c in cases() if c["workload"] == wl and key(c) not in done]
# slowest (s=1) last, so each batch makes steady progress
todo.sort(key=lambda c: c["s"] if len(sys.argv) > 4 and sys.argv[4] == "reverse" else -c["s"])
t0 = time.monotonic(); n = 0
with Pool(workers) as pool, out.open("a") as f:
    running = []
    while todo or running:
        while todo and len(running) < workers and time.monotonic() - t0 < budget:
            c = todo.pop(0); running.append(pool.apply_async(simulate, (c,)))
        for r in [r for r in running if r.ready()]:
            f.write(json.dumps(r.get()) + "\n"); f.flush(); running.remove(r); n += 1
        if not running and (not todo or time.monotonic() - t0 >= budget): break
        time.sleep(0.2)
print(f"{n} done, {len(todo)} left", flush=True)
