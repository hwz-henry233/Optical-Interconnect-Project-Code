"""Phase-planned optical controller (Opus-style provisioning) on top of the unchanged fabric.py.

Opus (Ghobadi group, arXiv 2602.12521) reconfigures photonic rails only at parallelism phase
boundaries and issues the next topology as soon as the current phase's last collective is done,
so the switch moves inside the idle gap. This class applies that rule to our 8-lane GPU ports:

  q PP-capable planes per direction (planes 0..2q-1, all on the OCS; nothing is fixed fibre):
    PP phase  plane 2j   : Tx a -> a+1 (forward chain)      plane 2j+1 : Tx a -> a-1 (backward chain)
    DP phase  plane p    : Tx a -> its DP partner on plane p (same rule as the DP-only planes)
  planes 2q..7 always carry the DP pattern and never move.

Transitions are planned, not demand-driven, and are issued the moment they are known:
  PP -> DP  for Tx a when every PP send of a in the current iteration has been dispatched
  DP -> PP  for Tx a when every DP send of a in the current iteration has been dispatched and a
            later iteration exists (the lanes are back on the pipeline chain before it is needed)
A requested circuit (plane p, Tx a -> Rx b) is set only once Rx b on plane p has been released by
its previous sender, so no Rx port ever has two senders. The switch itself is the unchanged
Fabric.reconfigure: drain the lane, hold it dark for tau, then open it.

Compared with the static design with k=q fixed PP lanes (pipeline isolated), the only difference
is that the 2q pipeline lanes join the all-reduce during the DP phase and must be switched back.
"""
from fabric import Fabric
from workload_multi import iteration_of


class PhaseFabric(Fabric):
    def __init__(self, *, q=1, dp_pattern="ring", **kw):
        self.q = q; self.pattern = dp_pattern
        super().__init__("optical", k=0, policy="dynamic", dp_pattern=dp_pattern, shared_pp_planes=q, **kw)

    # ---------------------------------------------------------------- targets
    def dp_target(self, p, a):
        if self.pattern == "ring": return self.dp_peer(a, shift=1)
        dp = self.n // self.pp
        order = [dp >> i for i in range(1, dp.bit_length())]
        return self.dp_peer(a, xor=order[p % len(order)])

    def pp_target(self, p, a):
        fwd = p % 2 == 0
        if fwd:
            if self.stage(a) < self.pp - 1: return a + 1
            return a - (self.pp - 1) if self.pp_ring else None
        if self.stage(a) > 0: return a - 1
        return a + (self.pp - 1) if self.pp_ring else None

    def _install(self, pattern, reciprocal_ring):
        for p in range(self.P):
            for a in range(self.n):
                b = self.pp_target(p, a) if p < 2 * self.q else self.dp_target(p, a)
                if b is not None: self._connect(p, a, b)

    # ---------------------------------------------------------------- bookkeeping
    def load_graph(self, g):
        self.left = {}                      # (rank, iteration, "pp"|"dp") -> sends not yet dispatched
        self.kind = {}; self.iters = 0
        for i, r in enumerate(g.rows):
            if r["type"] != "send": continue
            it = iteration_of(r["name"]); kind = "pp" if r["name"].startswith("pp") else "dp"
            self.kind[i] = (r["rank"], it, kind); self.iters = max(self.iters, it + 1)
            self.left[(r["rank"], it, kind)] = self.left.get((r["rank"], it, kind), 0) + 1
        self.phase = {a: ("pp", 0) for a in range(self.n)}
        self.want = {}                      # (plane, tx) -> requested destination
        self.dirty = set()
        self.transitions = 0
        super().load_graph(g)

    def _take(self, ident):
        f, amount = super()._take(ident)
        if not f["left"]:
            a, it, kind = self.kind[ident]; self.left[(a, it, kind)] -= 1
            if not self.left[(a, it, kind)]: self.dirty.add(a)
        return f, amount

    def _advance(self, a):
        """Move rank a through every phase boundary it has already passed."""
        while True:
            kind, it = self.phase[a]
            if kind == "pp" and self.left.get((a, it, "pp"), 0) == 0:
                self.phase[a] = ("dp", it); self.transitions += 1
                for p in range(2 * self.q): self.want[(p, a)] = self.dp_target(p, a)
            elif kind == "dp" and self.left.get((a, it, "dp"), 0) == 0 and it + 1 < self.iters:
                self.phase[a] = ("pp", it + 1); self.transitions += 1
                for p in range(2 * self.q):
                    b = self.pp_target(p, a)
                    if b is None: self.want.pop((p, a), None); self._release(p, a)
                    else: self.want[(p, a)] = b
            else:
                return

    def _release(self, p, a):
        """Tx a has nothing to send on plane p in this phase: free the Rx port it holds."""
        old = self.tx_dst[p][a]
        if old is None or self.rx_src[p][old] != a or not self.tx_open[p][a]: return
        # Frames still in flight are covered: the next circuit into Rx `old` waits for rx_last
        # (Fabric.reconfigure drains), and this Tx waits for tx_last when it is next switched.
        self.rx_src[p][old] = None; self.tx_dst[p][a] = None

    def control(self):
        for a in sorted(self.dirty): self._advance(a)
        self.dirty.clear()
        progress = True
        while progress:
            progress = False
            for (p, a), b in list(self.want.items()):
                if self.tx_dst[p][a] == b and self.rx_src[p][b] == a:
                    del self.want[(p, a)]; continue
                if not self.tx_open[p][a]: continue
                old = self.tx_dst[p][a]
                if old is not None and self.rx_src[p][old] == a and self._pending_on(a, old):
                    continue                # never cut a circuit that still has bytes to send
                if not self.rx_open[p][b]: continue
                holder = self.rx_src[p][b]
                if holder is not None and holder != a:
                    # Rx b is still held. Its holder lets go only if it is idle, has nothing left to
                    # send to b, and either is about to move (a different wish) or has no use for
                    # this plane in its current phase. Letting go early also breaks wait cycles
                    # (interleaved schedules close the pipeline into a ring).
                    moving = self.want.get((p, holder)) not in (None, b)
                    unused = p < 2 * self.q and self.phase[holder][0] == "pp" and self.pp_target(p, holder) is None
                    if (moving or unused) and not self._pending_on(holder, b):
                        self._release(p, holder)
                    if self.rx_src[p][b] is not None: continue
                del self.want[(p, a)]
                self.reconfigure(p, a, b); progress = True

    def _pending_on(self, a, b):
        return any(self.flows[i]["left"] for i in self.pending.get((a, b), ()))

    def lane_free(self, p, a, flow_dispatched):
        self.tx_busy[p][a] = False; self.lane_pump(p, a)
        if self.want or self.dirty: self.control()
