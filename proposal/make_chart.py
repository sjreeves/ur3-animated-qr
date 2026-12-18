"""make_chart.py: the announcement chart, transfer time against display period, from capture_sim.json.
Two panels, the two cameras measured in Stan's phone-to-laptop runs. Writes charts/ur3-display-speed-chart.png
(1600 x 900). Run: python3 make_chart.py"""
import json
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

D = json.load(open("capture_sim.json"))
P = D["meta"]["periods_ms"]
series = [("loop", "UR2 parts, looped", "#c8642f"), ("bbqr", "BBQr (loop)", "#93398e"),
          ("lt", "UR2 fountain", "#4b57e0"), ("repair", "UR3 repair frames", "#00968c")]
INK, DIM, GRID = "#1b1f2a", "#5b6170", "#e6e8ee"
YMAX = 60
panels = [("30fps", "30 fps camera", "blur window 15 ms, reader looks every 39 ms"),
          ("15fps", "15 fps camera", "blur window 15 ms, reader looks every 67 ms")]

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 14})
fig, axes = plt.subplots(1, 2, figsize=(16, 9), dpi=100, sharey=True)
fig.subplots_adjust(left=0.07, right=0.985, top=0.72, bottom=0.15, wspace=0.08)
for ax, (cam, title, sub) in zip(axes, panels):
    C = D["curves"][cam]
    for key, label, color in series:
        ys = [C[key][str(t)] for t in P]
        ax.plot(P, [min(y, YMAX * 1.5) if y is not None else YMAX * 1.5 for y in ys], color=color, lw=2.5, zorder=3, label=label)
        i = min(range(len(P)), key=lambda j: ys[j] if ys[j] is not None else 1e9)
        ax.plot(P[i], ys[i], "o", ms=10, color=color, mec="white", mew=2, zorder=4)
        if key == "repair":
            ax.annotate("best %d ms: %.0f s" % (P[i], ys[i]), (P[i], ys[i]), xytext=(0, -26), textcoords="offset points",
                        ha="center", color=INK, fontsize=13, fontweight="bold")
    ax.set_xlim(20, 200)
    ax.set_ylim(0, YMAX)
    ax.set_xticks([20, 40, 60, 80, 100, 120, 140, 160, 180, 200])
    ax.set_xlabel("Display period, ms per frame (faster to the left)", color=INK, labelpad=8)
    ax.set_title(title + "\n", loc="left", fontsize=16, fontweight="bold", color=INK)
    ax.text(0, 1.015, sub, transform=ax.transAxes, color=DIM, fontsize=13)
    ax.grid(axis="y", color=GRID, lw=1)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color("#b8bcc8")
    ax.tick_params(colors=DIM)
axes[0].set_ylabel("Seconds to receive", color=INK, labelpad=8)
f = D["meta"]["fragments"]
fig.text(0.07, 0.94, "Every format has a best display speed; UR3's is fastest and lowest", fontsize=26, fontweight="bold", color=INK)
fig.text(0.07, 0.885, "Seconds to receive a 20 KB PSBT in version 10 QR codes (UR3 %d parts, BBQr %d, UR2 %d).\nA capture fails when the display "
         "changes during the camera's blur window, the screen changes only on its 60 Hz refreshes,\nthe reader can only look so often, and now and then it is blind for a few seconds (aim, motion, focus)." % (f["repair"], f["bbqr"], f["loop"]), fontsize=14, color=DIM, va="top")
axes[1].legend(loc="upper right", frameon=False, fontsize=13)
fig.text(0.07, 0.015, "Simulation (capture_sim.py), %d scans per point, fitted to phone-to-laptop runs of the demo (December 16 and 17, 2026); dots mark each format's best.\n"
         "Lines leave the top above %d s. Loop lines are jagged because a loop can fall into step with the camera. Draft UR3 proposal, not adopted by Blockchain Commons." % (D["meta"]["trials"], YMAX), fontsize=11.5, color=DIM)
fig.savefig("charts/ur3-display-speed-chart.png", facecolor="white")
print("wrote ur3-display-speed-chart.png")
