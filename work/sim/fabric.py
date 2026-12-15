"""Fabric model for the Project A decision-map study. Times in ns, rates in Gb/s.

Three network modes share one task executor (copied from archive/optical_screening_20261129/optical.py:
one FIFO serial compute resource per GPU; a transfer completes when its last byte arrives).

  ideal       Every transfer completes the instant it is submitted. Gives the compute-only
              iteration time, so  exposed communication = iteration(design) - iteration(ideal).

  electrical  One nonblocking packet-switch star. Each GPU has one Tx and one Rx port at `rate`.
              Fixed path latency 925 ns (50 ns access + 825 ns switch + 50 ns access), as in the
              SST checkpoint. A source round-robins frames among its ready flows (as dag.cc does);
              frames contend FIFO for the destination's output port. Switch buffering is unbounded
              (no backpressure); calibrated against the SST electrical runs.

  optical     Eight 100 Gb/s lanes per GPU. k fixed lanes per direction toward each pipeline
              neighbour (PP only); P = 8 - 2k OCS planes. A plane circuit is DIRECTED: Tx port a is
              connected to Rx port b (a permutation, not necessarily a reciprocal pair). Frames on a
              lane serialize at 100 Gb/s and arrive 100 ns after their transmit end.

Optical policies
  static        preinstalled circuits, never changed (requires k >= 1).
  dynamic       demand-aware greedy controller (see Fabric.control). Starts from the static
                circuits (k>=1) or from 2 PP planes + static DP planes (k=0, shared).
  dynamic + pp_preempt (k=0 only) lets a PP transfer with no circuit take a lane from the
                destination that currently has the most lanes (>= 2).

Reconfiguring one lane (plane p, Tx a -> Rx b) closes Tx a and Rx b on plane p only, waits for
frames already sent on that Tx lane and already headed to that Rx port to arrive (drain), then
holds both closed for `tau` (switch + receiver recovery), then opens the new circuit. Other lanes,
other planes and fixed PP lanes keep working. Total interruption = drain + tau.
"""
import heapq
import itertools
from collections import deque

LAT_E = 925.0          # electrical path latency, ns
PROP_O = 100.0         # optical path propagation (2 x 50 ns), ns
LANE = 100.0           # optical lane rate, Gb/s


class Fabric:
    def __init__(self, mode, *, n=32, pp=4, rate=800.0, k=1, policy="static", dp_pattern="ring",
                 tau=0.0, frame=262144, pp_preempt=False, reciprocal_ring=False, pp_ring=False, shared_pp_planes=1):
        assert mode in ("ideal", "electrical", "optical")
        self.mode = mode; self.n = n; self.pp = pp; self.rate = rate; self.frame = frame
        self.k = k; self.policy = policy; self.tau = float(tau); self.pp_preempt = pp_preempt
        self.shared_pp_planes = shared_pp_planes  # k=0 only: initial planes per PP direction
        self.pp_ring = pp_ring  # interleaved schedules also send stage pp-1 -> stage 0 (same replica)
        self.now = 0.0; self.seq = itertools.count(); self.events = []
        self.flows = {}; self.pending = {}; self.sent = 0; self.received = 0
        self.tasks = []; self.busy = [False] * n; self.queues = [deque() for _ in range(n)]
        self.finished = 0; self.reconfigs = 0; self.windows = []; self.flow_log = []
        if mode == "electrical":
            self.e_tx = [deque() for _ in range(n)]; self.e_busy = [False] * n; self.e_rx = [0.0] * n
        if mode == "optical":
            assert k in (0, 1, 2) and policy in ("static", "dynamic")
            assert not (policy == "static" and k == 0), "static k=0 is the same wiring as static k=1"
            assert not (pp_preempt and k > 0)
            self.P = 8 - 2 * k
            self.tx_dst = [[None] * n for _ in range(self.P)]
            self.rx_src = [[None] * n for _ in range(self.P)]
            self.tx_open = [[True] * n for _ in range(self.P)]
            self.rx_open = [[True] * n for _ in range(self.P)]
            self.tx_busy = [[False] * n for _ in range(self.P)]
            self.tx_last = [[0.0] * n for _ in range(self.P)]
            self.rx_last = [[0.0] * n for _ in range(self.P)]
            self.fixed_busy = {}
            self._install(dp_pattern, reciprocal_ring)

    # ------------------------------------------------------------------ topology
    def stage(self, r): return r % self.pp
    def replica(self, r): return r // self.pp
    def is_pp_pair(self, a, b): return self.replica(a) == self.replica(b) and a != b
    def dp_peer(self, a, shift=None, xor=None):
        dp = self.n // self.pp; r = self.replica(a); s = self.stage(a)
        q = (r + shift) % dp if shift is not None else r ^ xor
        return q * self.pp + s

    def _connect(self, p, a, b):
        assert self.tx_dst[p][a] is None and self.rx_src[p][b] is None
        self.tx_dst[p][a] = b; self.rx_src[p][b] = a

    def _install(self, pattern, reciprocal_ring):
        planes = list(range(self.P))
        if self.k == 0:  # shared: planes 2q = forward PP chain, 2q+1 = backward PP chain (q < shared_pp_planes)
            for q in range(self.shared_pp_planes):
                for a in range(self.n):
                    if self.stage(a) < self.pp - 1: self._connect(2 * q, a, a + 1)
                    elif self.pp_ring: self._connect(2 * q, a, a - (self.pp - 1))
                    if self.stage(a) > 0: self._connect(2 * q + 1, a, a - 1)
                    elif self.pp_ring: self._connect(2 * q + 1, a, a + (self.pp - 1))
            planes = planes[2 * self.shared_pp_planes:]
        if pattern == "ring" and reciprocal_ring:
            # Legacy design: two alternating reciprocal matchings of the ring (half the planes each).
            for i, p in enumerate(planes):
                for a in range(self.n):
                    r = self.replica(a)
                    if r % 2 == i % 2:
                        b = self.dp_peer(a, shift=1); self._connect(p, a, b); self._connect(p, b, a)
        elif pattern == "ring":
            for p in planes:
                for a in range(self.n): self._connect(p, a, self.dp_peer(a, shift=1))
        elif pattern == "halving_doubling":
            dp = self.n // self.pp
            order = [dp >> i for i in range(1, dp.bit_length())]  # XOR partners, largest chunk first
            for i, p in enumerate(planes):
                d = order[i % len(order)]
                for a in range(self.n): self._connect(p, a, self.dp_peer(a, xor=d))
        else:
            raise ValueError(pattern)

    def on_plane(self, f):
        return not (f["pp"] and self.k > 0)

    # ------------------------------------------------------------------ events
    def event(self, when, fn, *args):
        heapq.heappush(self.events, (when, next(self.seq), fn, args))

    def run(self, limit=100e9):
        while self.finished < len(self.tasks):
            assert self.events, "No progress possible"
            self.now, _, fn, args = heapq.heappop(self.events)
            assert self.now <= limit, "Simulation time limit exceeded"
            fn(*args)
        assert self.sent == self.received and not self.flows
        return self.now

    # ------------------------------------------------------------------ flows
    def submit(self, ident, src, dst, size, pp, done):
        assert size > 0 and src != dst
        if self.mode == "ideal":
            self.sent += size; self.received += size
            self.flow_log.append((ident, src, dst, size, pp, self.now, self.now))
            self.event(self.now, done); return
        f = dict(id=ident, src=src, dst=dst, left=size, inflight=0, received=0, total=size,
                 pp=pp, ready=self.now, done=done)
        self.flows[ident] = f
        self.pending.setdefault((src, dst), []).append(ident)
        if self.mode == "electrical":
            self.e_tx[src].append(ident); self.e_pump(src); return
        if not self.on_plane(f):
            for lane in range(self.k): self.fixed_pump((src, dst, lane))
        else:
            for p in range(self.P):
                if self.tx_dst[p][src] == dst: self.lane_pump(p, src)
            if self.policy == "dynamic": self.control()

    def _take(self, ident):
        f = self.flows[ident]; amount = min(self.frame, f["left"])
        f["left"] -= amount; f["inflight"] += amount; self.sent += amount
        if not f["left"]:
            self.pending[(f["src"], f["dst"])].remove(ident)
        return f, amount

    def arrive(self, ident, amount):
        f = self.flows[ident]; f["inflight"] -= amount; f["received"] += amount; self.received += amount
        assert f["received"] <= f["total"]
        if not f["left"] and not f["inflight"]:
            assert f["received"] == f["total"]
            del self.flows[ident]
            self.flow_log.append((ident, f["src"], f["dst"], f["total"], f["pp"], f["ready"], self.now))
            f["done"]()

    # ------------------------------------------------------------------ electrical
    def e_pump(self, a):
        if self.e_busy[a] or not self.e_tx[a]: return
        ident = self.e_tx[a].popleft(); f, amount = self._take(ident)
        if f["left"]: self.e_tx[a].append(ident)  # round robin among ready flows
        ser = 8 * amount / self.rate
        start = max(self.now + LAT_E, self.e_rx[f["dst"]])
        self.e_rx[f["dst"]] = start + ser
        self.e_busy[a] = True
        self.event(self.now + ser, self.e_free, a)
        self.event(start + ser, self.arrive, ident, amount)

    def e_free(self, a):
        self.e_busy[a] = False; self.e_pump(a)

    # ------------------------------------------------------------------ optical lanes
    def _oldest(self, a, b, plane):
        best = None
        for ident in self.pending.get((a, b), ()):
            f = self.flows[ident]
            if self.on_plane(f) != plane: continue
            if best is None or (f["ready"], ident) < (best["ready"], best["id"]): best = f
        return best

    def fixed_pump(self, key):
        if key in self.fixed_busy: return
        a, b, lane = key; f = self._oldest(a, b, False)
        if f is None: return
        f, amount = self._take(f["id"]); self.fixed_busy[key] = True
        tx_end = self.now + 8 * amount / LANE
        self.event(tx_end, self.fixed_free, key)
        self.event(tx_end + PROP_O, self.arrive, f["id"], amount)

    def fixed_free(self, key):
        del self.fixed_busy[key]; self.fixed_pump(key)

    def circuit(self, p, a):
        b = self.tx_dst[p][a]
        return (b is not None and self.rx_src[p][b] == a and self.tx_open[p][a] and self.rx_open[p][b])

    def lane_pump(self, p, a):
        if self.tx_busy[p][a] or not self.circuit(p, a): return
        b = self.tx_dst[p][a]; f = self._oldest(a, b, True)
        if f is None: return
        f, amount = self._take(f["id"])
        tx_end = self.now + 8 * amount / LANE; end = tx_end + PROP_O
        self.tx_busy[p][a] = True
        self.tx_last[p][a] = max(self.tx_last[p][a], end); self.rx_last[p][b] = max(self.rx_last[p][b], end)
        self.event(tx_end, self.lane_free, p, a, f["left"] == 0)
        self.event(end, self.arrive, f["id"], amount)

    def lane_free(self, p, a, flow_dispatched):
        self.tx_busy[p][a] = False; self.lane_pump(p, a)
        if flow_dispatched and self.policy == "dynamic": self.control()

    # ------------------------------------------------------------------ controller
    def _remaining(self, a, b):
        return sum(self.flows[i]["left"] for i in self.pending.get((a, b), ()) if self.on_plane(self.flows[i]))

    def _lanes_to(self, a, b):
        return [p for p in range(self.P) if self.tx_dst[p][a] == b and self.rx_src[p][b] == a]

    def _rx_free(self, p, b, a):
        if not self.rx_open[p][b]: return False
        x = self.rx_src[p][b]
        return x is None or (x != a and self._remaining(x, b) == 0)

    def _worth(self, remaining, lanes):
        """Add a lane only if the remaining bytes then finish sooner despite tau."""
        if lanes == 0: return True
        r = LANE / 8  # bytes per ns per lane
        t_now = remaining / (lanes * r)
        t_new = self.tau + max(0.0, remaining - lanes * r * self.tau) / ((lanes + 1) * r)
        return t_new < t_now

    def control(self):
        """Demand-aware greedy lane allocation.

        For every source, a lane is free if its circuit carries no remaining demand. Each free
        lane is pointed at the source's destination with the oldest ready transfer (ties: more
        bytes) whose receive port on that plane is also free, provided _worth() says the extra lane
        finishes that destination's remaining bytes sooner after paying tau.
        """
        by_src = {}
        for (a, b), idents in self.pending.items():
            if not idents: continue
            rem = 0; age = None; pp = False
            for i in idents:
                f = self.flows[i]
                if not self.on_plane(f): continue
                rem += f["left"]; age = f["ready"] if age is None else min(age, f["ready"]); pp |= f["pp"]
            if rem: by_src.setdefault(a, {})[b] = (age, -rem, pp)
        for a, demand in by_src.items():
            free = [p for p in range(self.P) if self.tx_open[p][a] and
                    (self.tx_dst[p][a] is None or self.tx_dst[p][a] not in demand or
                     self.rx_src[p][self.tx_dst[p][a]] != a)]
            targets = sorted(demand, key=lambda b: demand[b])
            if self.pp_preempt:
                for b in targets:
                    if demand[b][2] and not self._lanes_to(a, b) and not free:
                        counts = {}
                        for p in range(self.P):
                            d = self.tx_dst[p][a]
                            if d is not None and self.tx_open[p][a] and self.rx_src[p][d] == a:
                                counts.setdefault(d, []).append(p)
                        donor = max(counts.items(), key=lambda kv: len(kv[1]), default=(None, []))
                        if len(donor[1]) >= 2:
                            for p in donor[1]:
                                if self._rx_free(p, b, a): self.reconfigure(p, a, b); break
            for p in free:
                for b in targets:
                    if not self._rx_free(p, b, a): continue
                    if not self._worth(-demand[b][1], len(self._lanes_to(a, b))): continue
                    self.reconfigure(p, a, b); break

    def reconfigure(self, p, a, b):
        old = self.tx_dst[p][a]
        if old is not None and self.rx_src[p][old] == a: self.rx_src[p][old] = None
        self.tx_dst[p][a] = b; self.rx_src[p][b] = a
        self.tx_open[p][a] = False; self.rx_open[p][b] = False
        drained = max(self.now, self.tx_last[p][a], self.rx_last[p][b])
        self.reconfigs += 1
        self.windows.append((p, a, b, self.now, drained, drained + self.tau))
        self.event(drained + self.tau, self.activate, p, a, b, drained)

    def activate(self, p, a, b, drained):
        assert self.tx_dst[p][a] == b and self.rx_src[p][b] == a
        assert self.tx_last[p][a] <= drained + 1e-6 and self.rx_last[p][b] <= drained + 1e-6, "drain violated"
        assert not self.tx_busy[p][a]
        self.tx_open[p][a] = True; self.rx_open[p][b] = True
        self.lane_pump(p, a); self.control()

    # ------------------------------------------------------------------ executor (unchanged semantics)
    def load_graph(self, g):
        index = {r["name"]: i for i, r in enumerate(g.rows)}
        self.tasks = [dict(**r, degree=len(r["deps"]), children=[], start=None, finish=None) for r in g.rows]
        for i, t in enumerate(self.tasks):
            for dep in t["deps"]: self.tasks[index[dep]]["children"].append(i)
        for i, t in enumerate(self.tasks):
            if not t["degree"]: self.ready(i)

    def ready(self, i):
        t = self.tasks[i]
        if t["type"] in ("compute", "reduce"):
            self.queues[t["rank"]].append(i); self.launch(t["rank"])
        else:
            t["start"] = self.now
            if t["type"] == "send":
                self.submit(i, t["rank"], t["dst"], t["bytes"], t["name"].startswith("pp"),
                            lambda i=i: self.complete(i))
            else:
                self.event(self.now + t["duration_ns"], self.complete, i)

    def launch(self, r):
        if self.busy[r] or not self.queues[r]: return
        i = self.queues[r].popleft(); t = self.tasks[i]; self.busy[r] = True; t["start"] = self.now
        self.event(self.now + t["duration_ns"], self.complete, i)

    def complete(self, i):
        t = self.tasks[i]; assert t["finish"] is None
        t["finish"] = self.now; self.finished += 1
        if t["type"] in ("compute", "reduce"): self.busy[t["rank"]] = False
        for j in t["children"]:
            self.tasks[j]["degree"] -= 1
            if not self.tasks[j]["degree"]: self.ready(j)
        self.launch(t["rank"])

    def check(self):
        index = {t["name"]: t for t in self.tasks}
        for t in self.tasks:
            assert t["start"] is not None and t["finish"] >= t["start"]
            for d in t["deps"]: assert t["start"] + 1e-5 >= index[d]["finish"], "early start"
        for r in range(self.n):
            iv = sorted((t["start"], t["finish"]) for t in self.tasks if t["rank"] == r and t["type"] in ("compute", "reduce"))
            assert all(x[1] <= y[0] + 1e-5 for x, y in zip(iv, iv[1:])), "GPU overlap"
        return True
