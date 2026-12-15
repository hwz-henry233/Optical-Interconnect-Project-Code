import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle
plt.rcParams.update({"font.family": ["Arial", "Liberation Sans", "DejaVu Sans"], "pdf.fonttype": 42, "font.size": 12, "savefig.dpi": 220})
EL, FIX, ISO, PH, GR, GREY, INK, NAVY = "#2378DF", "#00A884", "#D99A00", "#6A4FE0", "#F07230", "#8C8C8C", "#2D2D2D", "#1F4E79"
import os
OUT = os.environ.get("OUT", "../figures/")
def box(ax, x, y, w, h, fc, ec=None, txt=None, tc="white", fs=11, r=0.04, lw=1.2, bold=False, ls="-"):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0,rounding_size={r}", fc=fc, ec=ec or fc, lw=lw, ls=ls))
    if txt: ax.text(x + w/2, y + h/2, txt, ha="center", va="center", color=tc, fontsize=fs, fontweight="bold" if bold else "normal")
def canvas(w, h, xl, yl):
    fig, ax = plt.subplots(figsize=(w, h)); ax.set_xlim(*xl); ax.set_ylim(*yl); ax.axis("off"); ax.set_aspect("equal"); return fig, ax
def save(fig, n): fig.savefig(OUT + n + ".pdf", bbox_inches="tight", pad_inches=0.03); plt.close(fig)

# ---------------- physical layer
fig, ax = canvas(6.4, 3.9, (-2.6, 12), (0, 7.8))
gy = [6.2, 4.6, 3.0, 0.8]; names = ["GPU 1", "GPU 2", "GPU 3", "GPU N/8"]
py = [7.0 - i * 0.92 for i in range(8)]
for k, (y, n) in enumerate(zip(gy, names)):
    for p in range(8):
        ax.plot([3.55, 8.4], [y + 0.45, py[p] - 0.0 + 0.2], color=(INK if k == 0 else "#d0d0d0"), lw=(1.3 if k == 0 else .7), zorder=1)
for k, (y, n) in enumerate(zip(gy, names)):
    box(ax, -0.4, y, 2.1, 0.9, NAVY, txt=n, fs=11.5, bold=True)
    box(ax, 1.8, y + 0.1, 1.75, 0.7, "white", ec=NAVY, txt="DR8", tc=NAVY, fs=10.5)
ax.text(0.65, 2.3, ".\n.\n.", ha="center", va="center", linespacing=.6, fontsize=16, color=GREY)
for p, y in enumerate(py):
    box(ax, 8.4, y - 0.18, 3.0, 0.75, EL, txt=f"OCS plane {p+1}", fs=10)
# PP fixed fiber between GPU1 and GPU2 (left side)
ax.annotate("", xy=(-0.5, 5.05), xytext=(-0.5, 6.65), arrowprops=dict(arrowstyle="<->", color=FIX, lw=2.4))
ax.text(-0.65, 5.85, "fixed PP\nfiber (k lanes)", ha="right", va="center", fontsize=10.5, color=FIX, fontweight="bold")
ax.text(5.95, 7.55, "8 × 100G lanes per GPU,\none fiber pair each", ha="center", fontsize=10.5, color=INK)
ax.text(9.9, -0.2, "lane p of every GPU on the rail\n→ switch plane p", ha="center", va="top", fontsize=10.5, color=INK)
save(fig, "sch_physical")

# ---------------- network layer: three designs
fig, axs = plt.subplots(1, 3, figsize=(9.2, 3.3))
titles = ["Electrical baseline", "Shared lanes", "Isolated PP / fixed fiber"]
subs = ["one 800G port per GPU\nto a packet switch / Clos",
        "every lane via OCS; PP and DP take\nturns (greedy or phase-planned)",
        "PP on fixed fiber; OCS spans only\nthe DP group (or no switch at all)"]
cx = [0.6, 1.8, 3.0, 4.2]; ry = [3.2, 2.0, 0.8]
for a, (ax, t, sub) in enumerate(zip(axs, titles, subs)):
    ax.set_xlim(-0.3, 5.1); ax.set_ylim(-1.9, 4.6); ax.axis("off"); ax.set_aspect("equal")
    ax.text(2.4, 4.45, t, ha="center", fontsize=13, fontweight="bold", color=NAVY)
    ax.text(2.4, -1.05, sub, ha="center", va="top", fontsize=10, color=INK)
    if a == 0:
        box(ax, 1.75, -0.6, 1.3, 0.5, EL, txt="switch", fs=10)
        for x in cx:
            for y in ry: ax.plot([x, 2.4], [y, -0.1], color="#c5d8f3", lw=.8, zorder=0)
    if a == 1:
        box(ax, 0.05, 0.25, 4.7, 3.55, "none", ec=GR, lw=1.8, ls="--", r=.2)
        for y in ry:
            for x0, x1 in zip(cx[:-1], cx[1:]): ax.annotate("", xy=(x1 - .3, y), xytext=(x0 + .3, y), arrowprops=dict(arrowstyle="-|>", color=GR, lw=1.3))
        for x in cx:
            ax.plot([x, x], [ry[-1] + .3, ry[0] - .3], color=GR, lw=1.3, ls=(0, (2, 2)))
        ax.text(2.4, -0.2, "OCS span: whole rail (N/8 ports)", ha="center", fontsize=9.5, color=GR, fontweight="bold")
    if a == 2:
        for x in cx:
            box(ax, x - .4, 0.3, .8, 3.45, "none", ec=ISO, lw=1.6, ls="--", r=.2)
            ax.plot([x, x], [ry[-1] + .3, ry[0] - .3], color=ISO, lw=1.3, ls=(0, (2, 2)))
        for y in ry:
            for x0, x1 in zip(cx[:-1], cx[1:]): ax.plot([x0 + .3, x1 - .3], [y, y], color=FIX, lw=2.6)
        ax.text(2.4, -0.2, "OCS span: one DP group (DP ports)", ha="center", fontsize=9.5, color="#8a6300", fontweight="bold")
    for x in cx:
        for y in ry: box(ax, x - .3, y - .3, .6, .6, NAVY, r=.06)
    if a == 0:
        ax.text(-0.25, 3.2, "", fontsize=9)
axs[0].text(2.4, 3.75, "stage 1  →  stage 4", ha="center", fontsize=9.5, color=GREY)
axs[1].text(2.4, 3.95, "", fontsize=9)
fig.subplots_adjust(wspace=0.08)
# legend row
fig.text(0.5, -0.04, "■ GPU (rows = DP replicas, columns = PP stages)     — fixed fiber (PP)     - - switched lanes (DP)     → PP traffic", ha="center", fontsize=10, color=INK)
save(fig, "sch_network")

# ---------------- 1F1B timeline with windows
pp, m, tf, tb = 4, 6, 1.0, 2.0
ops = {}
for s in range(pp):
    nw = min(pp - s - 1, m); seq = [("F", i) for i in range(nw)]
    for i in range(m - nw): seq += [("F", nw + i), ("B", i)]
    seq += [("B", i) for i in range(m - nw, m)]
    ops[s] = seq
end = {}; t_free = {s: 0.0 for s in range(pp)}; idx = {s: 0 for s in range(pp)}
done = False
while not done:
    done = True
    for s in range(pp):
        while idx[s] < len(ops[s]):
            k, i = ops[s][idx[s]]
            dep = (("F", s - 1, i) if k == "F" and s > 0 else ("B", s + 1, i) if k == "B" and s < pp - 1 else ("F", s, i) if k == "B" else None)
            if dep and dep not in end: break
            st = max(t_free[s], end[dep] if dep else 0)
            end[(k, s, i)] = st + (tf if k == "F" else tb); t_free[s] = end[(k, s, i)]; idx[s] += 1; done = False
fig, ax = plt.subplots(figsize=(9.2, 2.9)); ax.axis("off")
H = 0.7
for (k, s, i), e in end.items():
    d = tf if k == "F" else tb
    y = pp - 1 - s
    ax.add_patch(Rectangle((e - d, y), d, H, fc=("#9EC5F2" if k == "F" else NAVY), ec="white", lw=1))
    ax.text(e - d/2, y + H/2, f"{i+1}", ha="center", va="center", fontsize=8.5, color=(INK if k == "F" else "white"))
T = max(end.values())
lastB = {s: end[("B", s, m - 1)] for s in range(pp)}
for s in range(pp):
    y = pp - 1 - s
    ax.add_patch(Rectangle((lastB[s], y + .12), T + 1.6 - lastB[s], H - .24, fc=ISO, ec="none", alpha=.85))
opt0 = T + 1.6
for s in range(pp):
    y = pp - 1 - s
    ax.add_patch(Rectangle((opt0, y), 1.2, H, fc="#cfcfcf", ec="white"))
ax.add_patch(Rectangle((opt0 + 1.2, pp - 1), tf, H, fc="#9EC5F2", ec="white")); ax.text(opt0 + 1.2 + tf/2, pp - 1 + H/2, "1", ha="center", va="center", fontsize=8.5)
for s in range(pp): ax.text(-0.3, pp - 1 - s + H/2, f"stage {s+1}", ha="right", va="center", fontsize=10.5, color=INK)
# windows
yb = pp + 0.15
ax.annotate("", xy=(lastB[0], yb), xytext=(lastB[pp - 1], yb), arrowprops=dict(arrowstyle="<->", color=PH, lw=1.8))
ax.text(lastB[pp - 1] - 0.3, yb, "W_down: 1F1B drain = (PP−1) backward passes", ha="right", va="center", fontsize=10.5, color=PH, fontweight="bold")
ax.annotate("", xy=(opt0 + 1.2 + tf, yb), xytext=(opt0, yb), arrowprops=dict(arrowstyle="<->", color=PH, lw=1.8))
ax.text(opt0 + 1.2 + tf, yb + .55, "W_up: optimizer + first forward", ha="right", va="center", fontsize=10.5, color=PH, fontweight="bold")
ax.set_xlim(-2.2, opt0 + 3.2); ax.set_ylim(-0.75, pp + 0.95)
# legend
lx = 0
for c, t, wd in [("#9EC5F2", "forward (number = microbatch)", 11.2), (NAVY, "backward", 4), (ISO, "DP all-reduce", 5.2), ("#cfcfcf", "optimizer step", 5)]:
    ax.add_patch(Rectangle((lx, -0.65), .45, .4, fc=c)); ax.text(lx + .6, -0.45, t, va="center", fontsize=10); lx += wd
save(fig, "sch_1f1b")

# ---------------- rail mapping
fig, ax = canvas(5.4, 3.3, (0, 10), (0, 6.2))
nodes = [0.3, 3.55, 6.8]; rc = ["#1F4E79", "#2E75B6", "#5B9BD5", "#9DC3E6", "#1F4E79", "#2E75B6", "#5B9BD5", "#9DC3E6"]
for n, x in enumerate(nodes):
    box(ax, x, 3.3, 2.9, 2.5, "#F2F2F2", ec="#BBBBBB", r=.15)
    ax.text(x + 1.45, 5.45, f"node {n+1}" if n < 2 else "node N/8", ha="center", fontsize=10.5, color=INK)
    for g in range(8):
        gx = x + 0.25 + (g % 4) * 0.65; gy = 4.45 if g < 4 else 3.55
        box(ax, gx, gy, .5, .6, ("#D99A00" if g == 0 else NAVY), r=.05, txt=str(g), fs=9)
    ax.text(x + 0.1, 3.05, "NVLink: TP = 8", ha="left", va="top", fontsize=9.5, color=GREY)
    ax.plot([x + 0.5, 4.95], [4.45, 1.55], color=ISO, lw=1.6, zorder=0)
box(ax, 1.2, 0.75, 7.6, 0.8, ISO, txt="rail 0 fabric: PP + DP traffic of every GPU 0", fs=10.5, tc="white")
ax.text(5.0, 0.35, "rails 1–7 carry identical traffic → simulate one rail", ha="center", va="top", fontsize=10, color=INK)
save(fig, "sch_rail")
print("ok")
