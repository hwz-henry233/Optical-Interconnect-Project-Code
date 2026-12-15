"""Scale study sweep (experiment 07). Resumable; usage: python3 sweep.py [workers] [subset]

Models (Calculon, A100 inputs scaled by s): GPT-3 175B (TP8 x PP8, global batch 1536) at
N = 256 ... 8192 GPUs, and Megatron-1T (TP8 x PP32, global batch 3072) at N = 2048 ... 8192.
DP = N / (8 * PP); microbatches per replica = global batch / DP (strong scaling).

Switching times tau stand for switch classes (see analyze.py for radix and loss):
  10 us   32-port thermo-optic SiPh (Suzuki et al.)
  1 ms    sensitivity point
  10 ms   136-port MEMS (Google Palomar class, millisecond switching)
  50 ms   320-384-port MEMS (Calient S320 <50 ms channel setup; Polatis 7000 384 ports)
"""
import json, sys
from multiprocessing import Pool
from pathlib import Path

HERE = Path(__file__).resolve().parent
SIM = next(p / "sim" for p in HERE.parents if (p / "sim" / "rail.py").exists())
sys.path.insert(0, str(SIM))
from rail import simulate  # noqa: E402

OUT = HERE / "results" / "scale_all.jsonl"
STATS = {d.name: json.loads((d / "rail_stats.json").read_text()) for d in (HERE / "inputs").iterdir()
         if (d / "rail_stats.json").exists()}
G = {"gpt3_175b_tp8_pp8": 4, "megatron_1t_tp8_pp32": 2}


def static_feasible(algorithm, k, N, pp):
    """Fixed wiring needs one circuit per halving-doubling partner: 8 - 2k DP lanes >= log2(DP)."""
    dp = N // (8 * pp)
    return algorithm == "ring" or 8 - 2 * k >= dp.bit_length() - 1


RADIX = ((32, 10), (136, 10000), (384, 50000))   # switch classes: ports, tau (us); see analyze.py


def tau_for(radix_needed):
    """Switching time of the fastest switch class whose radix fits, or None if none does."""
    return next((tau for ports, tau in RADIX if ports >= radix_needed), None)


MATCHED_POWER_RATE = {1: 300, 2: 128, 3: 80}   # Gb/s per GPU an electrical Clos with t tiers gets for ~18.5 W/GPU (see analyze.py)


def cases():
    """Ordered by value: the main scale points first, expensive extras last (the sweep is resumable)."""
    m175, m1t = "gpt3_175b_tp8_pp8", "megatron_1t_tp8_pp32"
    for d, tau in (("electrical", 0), ("static_k1", 0), ("isolated_k1", 10), ("phase_q1", 10000)):
        for g, frame in ((1, 4 << 20), (4, 1 << 20), (4, 4 << 20)):
            yield dict(model=m175, N=1024, algorithm="halving_doubling", s=3, design=d, tau_us=tau, g=g, frame=frame, tag="convergence")

    def feasible_set(model, pp, N, alg, s, extras=True):
        base = dict(model=model, N=N, algorithm=alg, s=s, g=G[model], frame=4 << 20, tag="scale")
        rail = N // 8; dp = rail // pp
        for d in ("ideal", "electrical"): yield dict(base, design=d, tau_us=0)
        for k in (1, 2):
            if static_feasible(alg, k, N, pp): yield dict(base, design=f"static_k{k}", tau_us=0)
        t_iso, t_sh = tau_for(dp), tau_for(rail)
        if t_sh is not None:
            for q in (1, 2): yield dict(base, design=f"phase_q{q}", tau_us=t_sh)
            if t_sh == 10: yield dict(base, design="shared_k0_preempt", tau_us=10)
        if t_iso is not None:
            yield dict(base, design="isolated_k1", tau_us=t_iso)
            if extras: yield dict(base, design="isolated_k2", tau_us=t_iso)
    # 1. GPT-3 175B, halving-doubling, every design with the switch class its radix allows
    for s in (3, 8):
        for N in (256, 512, 1024, 2048, 4096, 8192):
            yield from feasible_set(m175, 8, N, "halving_doubling", s, extras=N <= 2048)
    # 2. matched network power: electrical Clos at the per-GPU rate the optical power budget buys
    from rail import clos_tiers
    for s in (3, 8):
        for N in (256, 512, 1024, 2048, 4096, 8192):
            t = clos_tiers(N // 8)
            yield dict(model=m175, N=N, algorithm="halving_doubling", s=s, g=G[m175], frame=4 << 20, tag="matched_power",
                       design=f"electrical_g{MATCHED_POWER_RATE[t]}", tau_us=0)
    # 3. Megatron-1T (PP = 32)
    for N in (2048, 4096, 8192): yield from feasible_set(m1t, 32, N, "halving_doubling", 3, extras=False)
    # 4. switching-time sensitivity at 1024 GPUs (includes hypothetical fast large-radix switches)
    for s in (3, 8):
        base = dict(model=m175, N=1024, algorithm="halving_doubling", s=s, g=G[m175], frame=4 << 20, tag="scale")
        for tau in (10, 1000, 10000, 50000):
            for d in ("phase_q1", "isolated_k1"): yield dict(base, design=d, tau_us=tau)
    # 5. ring all-reduce
    for s in (3, 8):
        for N in (256, 512, 1024): yield from feasible_set(m175, 8, N, "ring", s, extras=False)
    # 6. expensive extras
    for N in (2048, 4096, 8192): yield from feasible_set(m1t, 32, N, "halving_doubling", 8, extras=False)
    for s in (3, 8):
        base = dict(model=m175, N=4096, algorithm="halving_doubling", s=s, g=G[m175], frame=4 << 20, tag="scale")
        for tau in (10, 1000, 10000, 50000):
            for d in ("phase_q1", "isolated_k1"): yield dict(base, design=d, tau_us=tau)
        for N in (4096, 8192):
            yield dict(model=m175, N=N, algorithm="halving_doubling", s=s, g=G[m175], frame=4 << 20, tag="scale",
                       design="isolated_k2", tau_us=tau_for(N // 64))
    # 8. the full switching-time grid of the first scale sweep (H100-class, 256-1,024 GPUs; part of 2,048):
    #    every switched design at every tau, radix ignored, used by the sensitivity table
    base = dict(model=m175, algorithm="halving_doubling", s=3, g=G[m175], frame=4 << 20, tag="scale")
    for N in (256, 512, 1024):
        for d in ("isolated_k1", "isolated_k2", "phase_q1", "phase_q2"):
            for tau in (10, 1000, 10000, 50000): yield dict(base, N=N, design=d, tau_us=tau)
        for d in ("shared_k0_preempt", "shared2_k0_preempt"): yield dict(base, N=N, design=d, tau_us=10)
    for d, tau in (("isolated_k1", 1000), ("isolated_k1", 10000), ("isolated_k1", 50000), ("isolated_k2", 10000),
                   ("phase_q1", 10), ("phase_q1", 1000)):
        yield dict(base, N=2048, design=d, tau_us=tau)


def key(c):
    return json.dumps({k: c.get(k) for k in ("model", "N", "algorithm", "s", "design", "tau_us", "g", "frame")}, sort_keys=True)


def run(c):
    try:
        return simulate(c, STATS[c["model"]])
    except Exception as e:  # keep the sweep going; failures are recorded and reported
        return dict(c, error=repr(e))


if __name__ == "__main__":
    OUT.parent.mkdir(exist_ok=True)
    done = set()
    if OUT.exists():
        good = []
        for l in OUT.read_text().splitlines():
            try:
                r = json.loads(l)
                if "error" not in r: good.append(r); done.add(key(r))
            except json.JSONDecodeError: pass
        OUT.write_text("".join(json.dumps(r) + "\n" for r in good))
    todo = [c for c in cases() if key(c) not in done]
    if len(sys.argv) > 2 and sys.argv[2] not in ("", "-"): todo = [c for c in todo if sys.argv[2] in key(c)]
    if len(sys.argv) > 3: todo = [c for c in todo if not (c["N"] == 8192 and c["s"] == 3 and c["design"].startswith("isolated"))]
    if len(sys.argv) > 4 and sys.argv[4] == "reverse": todo = todo[::-1]   # second worker from the other end
    print(f"{len(todo)} cases to run", flush=True)
    with Pool(int(sys.argv[1]) if len(sys.argv) > 1 else 2) as pool, OUT.open("a") as f:
        for r in pool.imap_unordered(run, todo, chunksize=1):
            f.write(json.dumps(r) + "\n"); f.flush()
            print(r.get("model"), r["N"], r["algorithm"][:4], r["s"], r["design"], r.get("tau_us"),
                  "ERROR " + r["error"] if "error" in r else f"{r['steady_ns']/1e6:.1f} ms wall {r['wall_s']:.0f}s", flush=True)
    print("SWEEP COMPLETE", flush=True)
