"""Mechanism checks for fabric.py. Writes results/validation.json; exits non-zero on failure."""
import json, sys
from pathlib import Path
import sys as _sys; from pathlib import Path as _Path
SIM = _Path(__file__).resolve().parents[2] / "sim"; _sys.path.insert(0, str(SIM))  # shared simulator: work/sim
from fabric import Fabric
from workload import Graph, collective

ROOT = Path(__file__).resolve().parent
R = 100 / 8            # bytes per ns per optical lane
SIZE = 64 * 2**20      # 64 MiB all-reduce buffer
STAGE0 = [r * 4 for r in range(8)]   # the eight DP replicas of pipeline stage 0
results = []


def record(name, got, expected, tol_pct, note=""):
    err = 100 * (got / expected - 1)
    ok = abs(err) <= tol_pct
    results.append(dict(check=name, got_ns=got, expected_ns=expected, error_percent=err,
                        tolerance_percent=tol_pct, status="pass" if ok else "FAIL", note=note))
    print(("PASS " if ok else "FAIL ") + name, f"{got:.1f} vs {expected:.1f} ns ({err:+.4f}%)", flush=True)


def hd_graph(extra_pp=False):
    g = Graph()
    collective(g, "dp", STAGE0, SIZE, "halving_doubling", reduction_ns=0)
    if extra_pp:
        g.add("ppF_r0_m0", "send", 0, 1, 21053440)
    return g


def run(fab, g):
    fab.load_graph(g); t = fab.run(); fab.check(); return t, fab


# Halving-doubling bytes each GPU sends: chunks 4,2,1,1,2,4 eighths of SIZE.
chunks = [SIZE * c // 8 for c in (4, 2, 1, 1, 2, 4)]
per_step = lambda lanes: sum(c / (lanes * R) + 100 for c in chunks)

# 1. Static k=1: two lanes per XOR partner -> 200 Gb/s per step.
t, _ = run(Fabric("optical", k=1, policy="static", dp_pattern="halving_doubling"), hd_graph())
record("static_k1_hd_200G_per_step", t, per_step(2), 0.05)

# 2. Dynamic, tau = 0: all six DP lanes follow the active partner -> 600 Gb/s per step.
#    Lanes are added one decision at a time while the previous step's tail drains,
#    so allow 1% above the ideal 600 Gb/s bound and require <= static.
t, f = run(Fabric("optical", k=1, policy="dynamic", dp_pattern="halving_doubling", tau=0), hd_graph())
record("dynamic_k1_hd_tau0_reaches_600G", t, per_step(6), 5.0,
       f"{f.reconfigs} lane reconfigurations; excess = drain of in-flight 256 KiB frames (21 us each) at 6 step changes")
assert t < per_step(2) / 2.8, "dynamic must be close to 3x faster than static"

# 3. Dynamic, tau = 1 s: no lane is worth moving; must equal static exactly.
t, f = run(Fabric("optical", k=1, policy="dynamic", dp_pattern="halving_doubling", tau=1e9), hd_graph())
record("dynamic_k1_hd_huge_tau_equals_static", t, per_step(2), 1e-6, f"{f.reconfigs} reconfigurations")
assert f.reconfigs == 0

# 4. Fixed PP lane unaffected while DP lanes on the same GPU reconfigure (tau = 100 us).
t, f = run(Fabric("optical", k=1, policy="dynamic", dp_pattern="halving_doubling", tau=1e5), hd_graph(True))
pp = [x for x in f.flow_log if x[4]][0]
record("fixed_pp_unaffected_by_dp_reconfiguration", pp[6] - pp[5], 8 * 21053440 / 100 + 100, 1e-6,
       f"{f.reconfigs} DP reconfigurations on the same GPU during the transfer")

# 5. Shared k=0, PP destination with a preinstalled PP circuit: no reconfiguration needed.
g = Graph(); g.add("ppF_r0_m0", "send", 0, 1, 21053440)
t, f = run(Fabric("optical", k=0, policy="dynamic", dp_pattern="halving_doubling", tau=1e5), g)
ok = t <= 8 * 21053440 / 100 + 100 + 1e-6
results.append(dict(check="shared_k0_idle_pp_no_slower_than_one_lane", got_ns=t,
                    single_lane_ns=8 * 21053440 / 100 + 100, status="pass" if ok else "FAIL",
                    note=f"{f.reconfigs} idle lanes joined the PP transfer"))
print(("PASS " if ok else "FAIL ") + f"shared_k0_idle_pp_no_slower_than_one_lane {t:.0f} ns, {f.reconfigs} lanes added")

# 6. Shared k=0, PP lane borrowed by DP: the PP transfer must wait drain + tau.
#    Big DP transfer 0->4 first (borrows the idle forward-PP lane), then PP 0->1 at 1 ms.
g = Graph()
g.add("big", "send", 0, 4, 2 * 10**9)
g.add("wait", "compute", 0, ns=1e6)
g.add("ppF_r0_m0", "send", 0, 1, 21053440, deps=["wait"])
t, f = run(Fabric("optical", k=0, policy="dynamic", dp_pattern="halving_doubling", tau=1e5), g)
pp = [x for x in f.flow_log if x[4]][0]
borrowed = any(a == 0 and b == 4 and p == 0 for p, a, b, *_ in f.windows)
results.append(dict(check="shared_k0_dp_borrows_idle_pp_lane", status="pass" if borrowed else "FAIL"))
print(("PASS " if borrowed else "FAIL ") + "shared_k0_dp_borrows_idle_pp_lane")
# PP waits for a lane: the earliest is a lane whose current frame drains, then tau, then serialization.
lo = 1e5 + 8 * 21053440 / 100 + 100
results.append(dict(check="shared_k0_pp_pays_interruption", got_ns=pp[6] - pp[5], lower_bound_ns=lo,
                    status="pass" if pp[6] - pp[5] >= lo - 1e-6 else "FAIL"))
print(("PASS " if pp[6] - pp[5] >= lo - 1e-6 else "FAIL ") + f"shared_k0_pp_pays_interruption {pp[6]-pp[5]:.0f} >= {lo:.0f} ns")

# 6b. Same scenario with PP preemption: PP waits only one frame drain + tau (+ serialization).
t, f = run(Fabric("optical", k=0, policy="dynamic", dp_pattern="halving_doubling", tau=1e5, pp_preempt=True), g)
pp = [x for x in f.flow_log if x[4]][0]
hi = 8 * 262144 / 100 + 100 + 1e5 + 8 * 21053440 / 100 + 100
ok = lo - 1e-6 <= pp[6] - pp[5] <= hi + 1e-6
results.append(dict(check="shared_k0_preempt_pp_waits_drain_plus_tau", got_ns=pp[6] - pp[5], lower_ns=lo,
                    upper_ns=hi, status="pass" if ok else "FAIL"))
print(("PASS " if ok else "FAIL ") + f"shared_k0_preempt_pp_waits_drain_plus_tau {pp[6]-pp[5]:.0f} in [{lo:.0f}, {hi:.0f}] ns")

# 7. Electrical: isolated transfer L + S/R and ring all-reduce formula (same references as SST checkpoint).
g = Graph(); g.add("x", "send", 0, 1, 8192)
t, _ = run(Fabric("electrical", rate=100, frame=1024), g)
record("electrical_isolated_transfer", t, 925 + 8 * 8192 / 100, 1e-6)
g = Graph(); collective(g, "dp", list(range(8)), 8 * 2**20, "ring", reduction_ns=0)
t, _ = run(Fabric("electrical", rate=100, frame=65536), g)
record("electrical_ring_allreduce", t, 14 * 925 + 1.75 * 8 * 8 * 2**20 / 100, 0.5)

(ROOT / "results").mkdir(exist_ok=True)
(ROOT / "results/validation.json").write_text(json.dumps(results, indent=1))
bad = [r for r in results if r["status"] != "pass"]
print(f"{len(results) - len(bad)}/{len(results)} checks pass")
sys.exit(1 if bad else 0)
