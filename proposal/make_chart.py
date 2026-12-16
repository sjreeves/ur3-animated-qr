"""make_chart.py: the announcement chart, transfer time against display speed (chart_data.json).
Writes ur3-display-speed-chart.png (1600 x 900, for X, Nostr, and the README). Run: python3 make_chart.py"""
import json
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

D = json.load(open("chart_data.json"))
rows = D["rows"]
x = [r["speed"] for r in rows]
series = [("loop", "Loop (fixed parts repeat)", "#c8642f"), ("lt", "UR2 fountain", "#4b57e0"), ("repair", "UR3 repair frames", "#00968c")]
INK, DIM, GRID = "#1b1f2a", "#5b6170", "#e6e8ee"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 15})
fig, ax = plt.subplots(figsize=(16, 9), dpi=100)
fig.subplots_adjust(left=0.08, right=0.76, top=0.80, bottom=0.13)
ax.axvspan(1.0, 4.2, color="#f3f5f9", zorder=0)
ax.text(2.6, 0.35, "display faster than the reader", ha="center", color=DIM, fontsize=14)
for key, label, color in series:
    y = [r[key][0] for r in rows]
    ax.plot(x, y, color=color, lw=3, marker="o", ms=9, mec="white", mew=2, zorder=3)
    ax.annotate(label, (x[-1], y[-1]), xytext=(14, 0), textcoords="offset points", va="center",
                color=INK, fontsize=16, fontweight="bold", annotation_clip=False)
ax.axhline(1.0, color=DIM, lw=1.2, ls=(0, (4, 4)), zorder=1)
ax.text(0.62, 0.9, "one read per fragment", va="top", ha="left", color=DIM, fontsize=13)
ax.set_xlim(0.2, 4.2)
ax.set_ylim(0, 5.6)
ax.set_xticks([0.25, 0.5, 1, 1.5, 2, 2.5, 3, 4])
ax.set_xticklabels(["¼×", "½×", "1×", "1½×", "2×", "2½×", "3×", "4×"])
ax.set_xlabel("Display speed, as a multiple of the reader's speed", color=INK, labelpad=10)
ax.set_ylabel("Time to receive (1.0 = one read per fragment)", color=INK, labelpad=10)
ax.grid(axis="y", color=GRID, lw=1)
for s in ("top", "right"):
    ax.spines[s].set_visible(False)
for s in ("left", "bottom"):
    ax.spines[s].set_color("#b8bcc8")
ax.tick_params(colors=DIM)
fig.text(0.08, 0.93, "UR3 stays fast at any display speed; loops and UR2 slow down", fontsize=26, fontweight="bold", color=INK)
fig.text(0.08, 0.875, "Time for a reader to receive a 100-fragment message, from when it starts reading. "
         "The reader reads 90% of its attempts.", fontsize=15, color=DIM)
fig.text(0.08, 0.03, "Mean of %d simulated scans per point (chart_data.py). Draft UR3 proposal, not adopted by Blockchain Commons."
         % D["trials"], fontsize=12, color=DIM)
fig.savefig("charts/ur3-display-speed-chart.png", facecolor="white")
print("wrote ur3-display-speed-chart.png")
