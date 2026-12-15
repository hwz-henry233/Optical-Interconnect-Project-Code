"""Consistency review: recompute the paper's key numbers from the repository CSV/JSON files.

Usage: python3 -I check_numbers.py <path to work/>   (prints PASS/FAIL per claim)
"""
import csv, json, sys, os

W = sys.argv[1] if len(sys.argv) > 1 else "work"
E = os.path.join(W, "experiments")
rows = lambda p: list(csv.DictReader(open(os.path.join(E, p))))
ok = True


def check(name, got, want, tol=0.05):
    global ok
    good = abs(got - want) <= tol
    ok &= good
    print(f"{'PASS' if good else 'FAIL'}  {name}: data {got:.3f}, paper {want}")


ex = {r["s"]: r for r in rows("04_decision_map/results/exposed_communication.csv") if r["m"] == "16"}
check("exposed comm A100 %", float(ex["1"]["electrical_exposed_pct_of_iteration"]), 0.8)
check("exposed comm B200 %", float(ex["8"]["electrical_exposed_pct_of_iteration"]), 13.4)
check("fixed optics B200 %", float(ex["8"]["static_optical_exposed_pct_of_iteration"]), 21.2)

sw = rows("06_steady_state_controllers/results/steady_winners.csv")
b = {r["tau_us"]: r for r in sw if r["workload"] == "base" and r["algorithm"] == "ring" and r["s"] == "8"}
sl = lambda r, k: (float(r[k]) / float(r["electrical_ms"]) - 1) * 100
check("greedy 10us %", sl(b["10"], "greedy_ms"), -0.4)
check("phase 1ms %", sl(b["1000"], "phase_ms"), 1.3)
check("phase 30ms %", sl(b["30000"], "phase_ms"), 4.5)
check("phase 100ms %", sl(b["100000"], "phase_ms"), 17.7)
check("fixed fiber 100ms %", sl(b["100000"], "isolation_ms"), 9.3)
fast = [float(r["best_optical_slowdown_pct"]) for r in sw if int(r["tau_us"]) <= 100]
check("best optical tau<=100us min %", min(fast), -0.4)
check("best optical tau<=100us max %", max(fast), 2.2)

st = json.load(open(os.path.join(E, "06_steady_state_controllers/results/steady_summary.json")))
check("winner counts greedy", st["winner_counts"]["greedy"], 35, 0)
check("winner counts phase", st["winner_counts"]["phase"], 76, 0)
check("winner counts fixed fiber", st["winner_counts"]["isolation"], 15, 0)
check("greedy worse than fixed fiber", st["greedy_worse_than_isolation"]["cases"], 46, 0)
check("single-iteration bias ms", st["steady_minus_first_iteration_greedy_ms"]["max"], 680, 1)

pw = rows("06_steady_state_controllers/results/phase_window_model.csv")
check("window model agreement", sum(r["predicted_phase_beats_isolation"] == r["simulated_phase_beats_isolation"] for r in pw), 168, 0)
r = [r for r in pw if r["workload"] == "base" and r["algorithm"] == "ring" and r["s"] == "8" and r["q"] == "2"][0]
wu, wd, g = float(r["w_up_ms"]), float(r["w_down_ms"]), float(r["gain_vs_isolation_ms"])
check("tau* ms", (g + wu + wd) / 2, 97, 0.5)

be = rows("06_steady_state_controllers/results/energy_breakeven_by_fabric.csv")
check("x* 1-tier B200 SiPh %", float(be[4]["breakeven_slowdown_pct"]), 1.6)
check("x* 3-tier Opus B200 %", float(be[2]["breakeven_slowdown_pct"]), 13.4)
check("x* 2-tier B200 %", (115.4 - 18.5) / (1787.5 + 18.5) * 100, 5.4)

sc_all = rows("07_scale_and_models/results/scale_feasible_best.csv")
sc = [r for r in rows("07_scale_and_models/results/scale_feasible_best.csv")
      if r["model"].startswith("gpt3") and r["algorithm"] == "halving_doubling" and r["feasible"] == "True"]
get = lambda N, s, fam, k="slowdown_vs_electrical_pct": float([r for r in sc if r["N"] == str(N) and r["s"] == str(s) and r["family"] == fam][0][k])
iso = "isolated PP + switched DP"
for N, s, want in [(1024, 3, 1.2), (2048, 3, 1.4), (1024, 8, 3.3), (2048, 8, 4.1)]:
    check(f"isolated PP {N} s={s} %", get(N, s, iso), want)
for N, want in [(1024, -5.9), (2048, -5.6)]:
    check(f"isolated PP energy {N} H100 %", get(N, 3, iso, "energy_vs_electrical_pct"), want)

mo = {(r["s"], r["design"], r["tau_us"]): r for r in rows("08_moe/results/moe_summary.csv")}
check("MoE greedy 1us H100 %", float(mo[("3", "shared_k0_preempt", "1")]["slowdown_vs_electrical_pct"]), 5.5)
check("MoE fixed B200 %", float(mo[("8", "static_k1", "0")]["slowdown_vs_electrical_pct"]), 61.2)


# --- added for the restructured version (energy section)
en = [r for r in rows("06_steady_state_controllers/results/energy_steady.csv") if r["power_basis"] == "node"]
cell = lambda tech, s: [float(r["energy_change_pct"]) for r in en if r["technology"].startswith(tech) and r["s"] == s]
check("energy SiPh B200 max %", max(cell("SiPh", "8")), 0.6)
check("energy MEMS B200 max %", max(cell("MEMS", "8")), 11.3)
check("energy slow MEMS B200 max %", max(cell("Slow", "8")), 15.3)

# --- every cell of the report's scale table (GPT-3 175B, HD; H100-class / B200-class)
PH, FX, EP, GR = "shared, phase-planned", "fixed fibre", "electrical at optical power", "shared, greedy"
TABLE = {  # N: fixed, isolated, phase, electrical at optical power, energy
    256: ((0.9, 2.5), (0.7, 2.1), (0.6, 1.7), (0.6, 1.7), (-1.7, -0.1)),
    512: ((1.5, 4.2), (1.0, 2.8), (0.8, 2.2), (1.0, 3.0), (-1.4, 0.7)),
    1024: ((2.3, 6.7), (1.2, 3.3), (1.6, 4.8), (6.5, 17.6), (-5.9, -2.0)),
    2048: ((4.3, 12.0), (1.4, 4.1), (3.5, 11.8), (11.8, 31.6), (-5.6, -1.2)),
    4096: ((11.9, 31.8), (4.9, 13.6), None, (20.4, 53.4), (-2.2, 7.9)),
    8192: (None, (8.2, 21.1), None, (32.4, 82.2), (0.8, 15.1))}
for N, cells in TABLE.items():
    for fam, c in zip((FX, iso, PH, EP), cells):
        if c:
            for s_, want in zip((3, 8), c):
                check(f"scale table {N} s={s_} {fam}", get(N, s_, fam), want, 0.051)
    for s_, want in zip((3, 8), cells[4]):
        best = min(float(r["energy_vs_electrical_pct"]) for r in sc if r["N"] == str(N) and r["s"] == str(s_)
                   and not r["family"].startswith("electrical"))
        check(f"scale table {N} s={s_} energy", best, want, 0.051)
check("greedy 256 H100", get(256, 3, GR), 0.6); check("greedy 256 B200", get(256, 8, GR), 1.5, 0.051)
for s_, pn, lo, hi in [(3, 1275, 7.5, 7.5), (8, 1787.5, 5.4, 5.4)]:
    xs = [(115.4 - get(N, s_, iso, "net_w_per_gpu")) / (pn + get(N, s_, iso, "net_w_per_gpu")) * 100 for N in (1024, 2048)]
    check(f"x* two tiers s={s_} low", min(xs), lo, 0.051); check(f"x* two tiers s={s_} high", max(xs), hi, 0.051)

mt = [r for r in sc_all if r["model"].startswith("megatron") and r["algorithm"] == "halving_doubling" and r["feasible"] == "True"]
for s_, lo, hi, ph in [("3", 2.0, 2.1, 1.4), ("8", 5.2, 5.5, 3.9)]:
    v = [float(r["slowdown_vs_electrical_pct"]) for r in mt if r["s"] == s_ and r["family"] == iso and r["N"] in ("4096", "8192")]
    check(f"Megatron isolated s={s_} low", min(v), lo, 0.051); check(f"Megatron isolated s={s_} high", max(v), hi, 0.051)
    check(f"Megatron phase 2048 s={s_}", [float(r["slowdown_vs_electrical_pct"]) for r in mt if r["s"] == s_ and r["family"] == PH and r["N"] == "2048"][0], ph, 0.051)

# --- winner counts per switching-time range
rng = lambda lo, hi, w: sum(r["winner"] == w for r in sw if lo <= int(r["tau_us"]) <= hi)
check("greedy wins tau<=100us", rng(0, 100, "greedy"), 30, 0)
check("phase wins 1-30ms", rng(1000, 30000, "phase"), 67, 0)
check("fixed wins 100ms", rng(100000, 100000, "isolation"), 14, 0)
mid = [float(r["best_optical_slowdown_pct"]) for r in sw if 1000 <= int(r["tau_us"]) <= 30000]
slow = [float(r["best_optical_slowdown_pct"]) for r in sw if int(r["tau_us"]) == 100000]
check("1-30ms min", min(mid), 0.1); check("1-30ms max", max(mid), 17, 0.5)
check("100ms min", min(slow), 0.4); check("100ms max", max(slow), 24, 0.5)

# --- energy table, all nine cells
for tech, cellsE in [("SiPh", ((-3.5, -3.4, 6), (-2.3, -1.9, 6), (-2.0, 0.6, 5))), ("MEMS", ((-3.2, -2.4, 6), (-1.9, 1.4, 4), (-0.1, 11.3, 1))),
                     ("Slow", ((-3.2, -2.4, 6), (-1.5, 1.8, 2), (3.0, 15.3, 0)))]:
    for s_, (lo, hi, n) in zip(("1", "3", "8"), cellsE):
        v = cell(tech, s_)
        check(f"energy {tech} s={s_} low", min(v), lo, 0.051); check(f"energy {tech} s={s_} high", max(v), hi, 0.051)
        check(f"energy {tech} s={s_} cases that save", sum(x < 0 for x in v), n, 0)

# --- x* input sensitivity (32 GPUs, 1-tier switch vs shared SiPh, B200-class node)
xstar = lambda r: (float(r["electrical_W"]) - float(r["siph_shared_W"])) / 32 / (1787.5 + float(r["siph_shared_W"]) / 32) * 100
xs = [xstar(r) for r in rows("05_power_and_pp_workloads/results/power_sensitivity.csv")
      if r["parameter"] in ("dr8_module_power", "electrical_switch_32x800G", "siph_driver_overhead")]
check("x* sensitivity inputs found", len(xs), 6, 0)
check("x* sensitivity min", min(xs), 1.4); check("x* sensitivity max", max(xs), 1.9)

# --- MoE table
for d_, t_, h, b_, e_ in [("shared_k0_preempt", "1", 5.5, 16.8, 14.9), ("shared_k0_preempt", "10", 7.2, 19.6, 17.7), ("isolated_k1", "10", 13.8, 22.1, 20.1),
                          ("shared_k0_preempt", "100", 15.3, 36.8, 34.6), ("phase_q1", "10000", 23.2, 57.7, 55.4), ("static_k1", "0", 24.0, 61.2, 58.3)]:
    check(f"MoE {d_} {t_} H100", float(mo[("3", d_, t_)]["slowdown_vs_electrical_pct"]), h, 0.051)
    check(f"MoE {d_} {t_} B200", float(mo[("8", d_, t_)]["slowdown_vs_electrical_pct"]), b_, 0.051)
    k = [c for c in mo[("8", d_, t_)] if "energy" in c][0]
    check(f"MoE {d_} {t_} energy B200", float(mo[("8", d_, t_)][k]), e_, 0.051)

# --- switching time x cluster size
tn = {(r["N"], r["s"], r["tau_us"]): r for r in rows("07_scale_and_models/results/scale_tau_sensitivity.csv")
      if r["model"].startswith("gpt3") and r["algorithm"] == "halving_doubling"}
for N, t_, w, v in [("256", "10", GR, .6), ("256", "1000", PH, .6), ("256", "10000", PH, .6), ("256", "50000", PH, .6),
                    ("1024", "10", GR, .6), ("1024", "1000", iso, 1.3), ("1024", "10000", PH, 1.6), ("1024", "50000", PH, 1.8),
                    ("4096", "10", iso, 1.9), ("4096", "1000", iso, 2.3), ("4096", "10000", iso, 4.9), ("4096", "50000", PH, 6.1)]:
    r = tn[(N, "3", t_)]
    check(f"tau x N {N} {t_}us winner is {w}", r["winner"] == w, True, 0); check(f"tau x N {N} {t_}us", float(r[w + " slowdown %"]), v, 0.051)
check("tau x N 1024 B200 50ms fixed", float(tn[("1024", "8", "50000")][FX + " slowdown %"]), 6.7, 0.051)

# --- free choice of collective (report table "each optical fabric with its better collective")
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ring = {(r["N"], r["s"], r["design"]): float(r["steady_ms"]) for r in csv.DictReader(open(os.path.join(HERE, "data/ring_scale_check.csv")))}
ring07 = {(r["N"], r["s"], r["family"]): r for r in sc_all if r["model"].startswith("gpt3") and r["algorithm"] == "ring" and r["feasible"] == "True"}
check("ring regression 1024 H100 ms", ring[("1024", "3", "phase_q2")], float(ring07[("1024", "3", PH)]["steady_ms"]), 0.01)
check("ring regression 1024 B200 ms", ring[("1024", "8", "phase_q2")], float(ring07[("1024", "8", PH)]["steady_ms"]), 0.01)
FREE = {1024: ((0.7, 1.7), (1.2, 3.3), (1.4, 3.6), (-6.0, -3.2)), 2048: ((1.3, 4.5), (1.4, 4.1), (1.9, 4.8), (-5.9, -1.2)),
        4096: (None, (4.9, 13.6), (2.8, 6.6), (-4.6, 1.0)), 8192: (None, (8.2, 21.1), (3.9, 9.0), (-3.5, 3.3))}
for N, (p_, i_, f_, e_) in FREE.items():
    for k, (s_, pn) in enumerate([("3", 1275), ("8", 1787.5)]):
        el_hd = get(N, s_, iso, "electrical_ms")
        el_ring = ring[(str(N), s_, "electrical")] if N > 1024 else float(ring07[(str(N), s_, PH)]["electrical_ms"])
        check(f"free {N} s={s_}: electrical prefers HD", el_hd < el_ring, True, 0)
        ph = min(ring[(str(N), s_, "phase_q%d" % q)] for q in (1, 2)) if N == 2048 else ring.get((str(N), s_, "phase_q2"))
        fx = min(ring[(str(N), s_, "static_k%d" % q)] for q in (1, 2)) if N > 1024 else float(ring07[(str(N), s_, FX)]["steady_ms"])
        opts = [(get(N, s_, iso, "steady_ms"), get(N, s_, iso, "net_w_per_gpu")), (fx, 16.0)]
        if p_:
            opts.append((ph, get(N, s_, PH, "net_w_per_gpu")))
            check(f"free {N} s={s_} phase", (ph / el_hd - 1) * 100, p_[k], 0.051)
            if N == 2048: check(f"free {N} s={s_} phase prefers ring", ph < get(N, s_, PH, "steady_ms"), True, 0)
        check(f"free {N} s={s_} isolated", (opts[0][0] / el_hd - 1) * 100, i_[k], 0.051)
        check(f"free {N} s={s_} fixed", (fx / el_hd - 1) * 100, f_[k], 0.051)
        t_, w_ = min(opts)
        check(f"free {N} s={s_} energy", (t_ / el_hd * (pn + w_) / (pn + 115.4) - 1) * 100, e_[k], 0.051)

print("ALL PASS" if ok else "SOME CHECKS FAILED")
