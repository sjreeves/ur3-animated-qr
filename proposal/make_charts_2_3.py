"""make_charts_2_3.py: the second and third announcement charts.
  ur3-frames-20kb-chart.png      frames to send a 20 KB message (chart_frames_data.json)
  ur3-time-vs-compute-chart.png  scanning time saved against computing added (timing report, "What It Buys")
Run: python3 make_charts_2_3.py"""
import json
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

INK, DIM, GRID = "#1b1f2a", "#5b6170", "#e6e8ee"
C = {"loop": "#c8642f", "bbqr": "#93398e", "lt": "#4b57e0", "repair": "#00968c"}
NAMES = {"loop": "UR2 parts, looped", "bbqr": "BBQr (loop)", "lt": "UR2 fountain", "repair": "UR3 repair frames"}
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 15})


def frame(fig, title, sub, foot):
    fig.text(0.06, 0.93, title, fontsize=26, fontweight="bold", color=INK)
    fig.text(0.06, 0.875, sub, fontsize=15, color=DIM)
    fig.text(0.06, 0.03, foot, fontsize=12, color=DIM)


def clean(ax):
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color("#b8bcc8")
    ax.tick_params(colors=DIM, length=0)
    ax.grid(axis="x", color=GRID, lw=1)
    ax.set_axisbelow(True)


# ---------------------------------------------------------------- chart 2: frames for 20 KB
D = json.load(open("chart_frames_data.json"))
fig, ax = plt.subplots(figsize=(16, 9), dpi=100)
fig.subplots_adjust(left=0.20, right=0.93, top=0.80, bottom=0.14)
labels, y = [], 0
ticks = []
for row in D["rows"]:
    top = y
    for k in ("loop", "bbqr", "lt", "repair"):
        v = row[k]
        ax.barh(y, v, color=C[k], height=0.72)
        ax.text(v + 6, y, "%s frames · %s s at 200 ms" % (format(round(v), ","), format(round(v * 0.2), ",")),
                va="center", color=INK, fontsize=14, fontweight="bold" if k == "repair" else "normal")
        ticks.append(y)
        labels.append(NAMES[k])
        y -= 1
    ax.text(-0.205, top + 0.95, "Reader catches %d%% of frames" % round(row["read_rate"] * 100), transform=ax.get_yaxis_transform(),
            color=INK, fontsize=15, fontweight="bold", ha="left")
    y -= 1.2
ax.set_yticks(ticks)
ax.set_yticklabels(labels, color=INK)
ax.set_xlim(0, 760)
ax.set_xlabel("Frames shown until the message is complete", color=INK, labelpad=10)
clean(ax)
r90, r70 = D["rows"]
frame(fig, "UR3 sends a 20 KB PSBT in %d%% to %d%% fewer frames than UR2"
      % (round(100 * (1 - r90["repair"] / r90["lt"])), round(100 * (1 - r70["repair"] / r70["lt"]))),
      "Version 10 QR codes, level L. Bytes per frame: UR3 %d (%d fragments), BBQr %d (%d), UR2 %d (%d)."
      % (D["fragment_bytes"]["ur3"], D["fragments"]["ur3"], D["fragment_bytes"]["bbqr"], D["fragments"]["bbqr"],
         D["fragment_bytes"]["v2"], D["fragments"]["v2"]),
      "Mean of %d simulated scans each (chart_frames_data.py), reader starting with the first frame. BBQr wallets loop their parts; Coldcard Q uses versions 15 to 40.\n"
      "Draft UR3 proposal, not adopted by Blockchain Commons." % D["trials"])
fig.savefig("charts/ur3-frames-20kb-chart.png", facecolor="white")
plt.close(fig)

# ---------------------------------------------------------------- chart 3: time saved against computing added
# From timing/timing-report-2026-12-14.md, "What It Buys": frames saved by UR3 over UR2 in one simulated
# transfer, scanning time at 200 ms per frame, and the final solve on a 120 MHz Cortex-M4 with small tables.
ROWS = [("20 KB, 68-byte fragments, 90% read", 10, 0.02), ("20 KB, 68-byte fragments, 70% read", 25, 0.21),
        ("20 KB, 30-byte fragments, 90% read", 28, 0.10), ("20 KB, 30-byte fragments, 70% read", 95, 0.91),
        ("70 KB, 68-byte fragments, 90% read", 44, 0.29), ("70 KB, 68-byte fragments, 70% read", 154, 2.59)]
fig, ax = plt.subplots(figsize=(16, 9), dpi=100)
fig.subplots_adjust(left=0.27, right=0.93, top=0.80, bottom=0.14)
for i, (label, saved, solve) in enumerate(ROWS):
    y = -i
    ax.barh(y + 0.19, saved, color=C["repair"], height=0.36)
    ax.barh(y - 0.19, max(solve, 0.4), color="#c8642f", height=0.36)
    ax.text(saved + 2, y + 0.19, "%d s less scanning" % saved, va="center", color=INK, fontsize=14, fontweight="bold")
    ax.text(max(solve, 0.4) + 2, y - 0.19, "%s s more computing" % ("%.2f" % solve), va="center", color=DIM, fontsize=14)
ax.set_yticks([-i for i in range(len(ROWS))])
ax.set_yticklabels([r[0] for r in ROWS], color=INK)
ax.set_xlim(0, 190)
ax.set_xlabel("Seconds", color=INK, labelpad=10)
clean(ax)
frame(fig, "Up to 2½ minutes less scanning for under 3 seconds of computing",
      "Repair frames alone, same fragment size: scanning saved at 200 ms per frame, and extra computing at the end on a Coldcard-class chip.",
      "Computing: final solve on a 120 MHz Cortex-M4 with small tables, emulator estimate; a desktop takes milliseconds. Source: timing-report-2026-12-14.md. Draft UR3 proposal.")
fig.savefig("charts/ur3-time-vs-compute-chart.png", facecolor="white")
print("wrote ur3-frames-20kb-chart.png and ur3-time-vs-compute-chart.png")
