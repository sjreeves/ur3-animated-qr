"""make_chart.py: the announcement chart, transfer time against display speed (chart_speed_data.json).
Writes charts/ur3-display-speed-chart.png (1600 x 900, for X, Nostr, and the README). Run: python3 make_chart.py
The per-fragment version of this simulation (100 fragments for every scheme) is chart_data.py."""
import json
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

READ_S = 0.2                                     # the reader decodes one frame every 200 ms
D = json.load(open("chart_speed_data.json"))
rows = D["rows"]
x = [r["speed"] for r in rows]
series = [("loop", "UR2 parts, looped", "#c8642f"), ("bbqr", "BBQr (loop)", "#93398e"),
          ("lt", "UR2 fountain", "#4b57e0"), ("repair", "UR3 repair frames", "#00968c")]
INK, DIM, GRID = "#1b1f2a", "#5b6170", "#e6e8ee"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 15})
fig, ax = plt.subplots(figsize=(16, 9), dpi=100)
fig.subplots_adjust(left=0.08, right=0.76, top=0.80, bottom=0.13)
ax.axvspan(1.0, 4.2, color="#f3f5f9", zorder=0)
ax.text(2.6, 6, "display faster than the reader", ha="center", color=DIM, fontsize=14)
for key, label, color in series:
    y = [r[key][0] * READ_S for r in rows]
    ax.plot(x, y, color=color, lw=3, marker="o", ms=9, mec="white", mew=2, zorder=3)
    ax.annotate("%s  %d s" % (label, round(y[-1])), (x[-1], y[-1]), xytext=(14, 0), textcoords="offset points",
                va="center", color=INK, fontsize=16, fontweight="bold", annotation_clip=False)
ax.set_xlim(0.2, 4.2)
ax.set_ylim(0, 130)
ax.set_xticks([0.25, 0.5, 1, 1.5, 2, 2.5, 3, 4])
ax.set_xticklabels(["¼×", "½×", "1×", "1½×", "2×", "2½×", "3×", "4×"])
ax.set_xlabel("Display speed, as a multiple of the reader's speed", color=INK, labelpad=10)
ax.set_ylabel("Seconds to receive", color=INK, labelpad=10)
ax.grid(axis="y", color=GRID, lw=1)
for s in ("top", "right"):
    ax.spines[s].set_visible(False)
for s in ("left", "bottom"):
    ax.spines[s].set_color("#b8bcc8")
ax.tick_params(colors=DIM)
fb = D["fragment_bytes"]
fig.text(0.08, 0.93, "UR3 stays fast at any display speed; loops, BBQr, and UR2 slow down", fontsize=26, fontweight="bold", color=INK)
fig.text(0.08, 0.875, "Time to receive a 20 KB PSBT in version 10 QR codes (UR3 %d bytes per frame, BBQr %d, UR2 %d), from when the reader starts. "
         "\nThe reader decodes a frame every 200 ms and reads 90%% of its attempts." % (fb["ur3"], fb["bbqr"], fb["v2"]),
         fontsize=15, color=DIM, va="top")
fig.text(0.08, 0.03, "Mean of %d simulated scans per point (chart_speed_data.py). Draft UR3 proposal, not adopted by Blockchain Commons."
         % D["trials"], fontsize=12, color=DIM)
fig.savefig("charts/ur3-display-speed-chart.png", facecolor="white")
print("wrote ur3-display-speed-chart.png")
