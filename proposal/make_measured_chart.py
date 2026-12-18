"""make_measured_chart.py: Stan Reeves's December 17 phone-to-laptop runs of the demo (camera-runs/),
one dot per run, with the fitted simulation (capture_sim.py) for the same 42 parts drawn as lines.
Writes charts/ur3-measured-runs-chart.png (1600 x 900). Run: python3 make_measured_chart.py"""
from multiprocessing import Pool
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import FixedLocator, FixedFormatter, NullLocator
import capture_sim as cs

# key, legend name, color, simulated scheme (a loop of 42 parts simulates the same whether UR2 or BBQr)
series = [("repair", "UR3", "#00968c", "repair"), ("lt", "UR2 fountain", "#4b57e0", "lt"),
          ("bbqr", "BBQr loop", "#93398e", "loop"), ("loop", "UR2 loop", "#c8642f", "loop")]
panels = [("30 fps", "Dec 17, 30 fps", "30 fps camera (delivered about 25.5 fps)"), ("15 fps", "Dec 17, 15 fps", "15 fps camera")]
P = list(range(20, 201))                 # every millisecond
TRIALS = 400
INK, DIM, GRID, LOOPGRAY = "#1b1f2a", "#5b6170", "#e6e8ee", "#8a8f9c"
YT = [2, 3, 5, 10, 20, 50, 100]

if __name__ == "__main__":
    runs = cs.dec17_runs()
    sims_needed = [("repair", "repair"), ("lt", "lt"), ("loop", "loop")]
    jobs = [(cam, key, T, (42, scheme, T, cs.SESSIONS[sess][1], cs.SESSIONS[sess][0], TRIALS, 1))
            for cam, sess, _ in panels for key, scheme in sims_needed for T in P]
    with Pool(2) as pool:
        sims = pool.map(cs.mean_time, [j[3] for j in jobs], chunksize=4)
    S = {(c, k, T): v for (c, k, T, _), v in zip(jobs, sims)}
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 14})
    fig, axes = plt.subplots(1, 2, figsize=(16, 9), dpi=100, sharey=True)
    fig.subplots_adjust(left=0.07, right=0.985, top=0.70, bottom=0.14, wspace=0.08)
    for ax, (cam, sess, title) in zip(axes, panels):
        tau, look = cs.SESSIONS[sess]
        for key, color, ls in (("repair", "#00968c", "-"), ("lt", "#4b57e0", "-"), ("loop", LOOPGRAY, "--")):
            ys = [S[(cam, key, T)] for T in P]
            ys = [float("nan") if y is None or y > 150 else y for y in ys]    # a gap where it would leave the chart
            ax.plot(P, ys, color=color, lw=1.8, ls=ls, alpha=0.8, zorder=2)
        for key, label, color, _ in series:
            pts = [(T, m) for c, k, T, m, _ in runs if c == cam and k == key]
            dx = {"repair": -3, "lt": -1, "bbqr": 1, "loop": 3}[key]     # nudged sideways so runs that tie stay visible
            ax.plot([T + dx for T, _ in pts], [m for _, m in pts], "o", ms=11, color=color, mec="white", mew=2, zorder=4, clip_on=False)
        ax.set_yscale("log")
        ax.set_ylim(2, 150)
        ax.yaxis.set_major_locator(FixedLocator(YT))
        ax.yaxis.set_major_formatter(FixedFormatter([str(y) for y in YT]))
        ax.yaxis.set_minor_locator(NullLocator())
        ax.set_xlim(10, 210)
        ax.set_xticks([20, 40, 60, 80, 100, 120, 140, 160, 180, 200])
        ax.set_xlabel("Display period, ms per frame (faster to the left)", color=INK, labelpad=8)
        ax.set_title(title, loc="left", fontsize=16, fontweight="bold", color=INK, pad=28)
        ax.text(0, 1.015, "simulation: blur %g ms, looks every %g ms, a 2.8 s blackout every 27 s" % (tau, round(look)), transform=ax.transAxes, color=DIM, fontsize=13)
        ax.grid(axis="y", color=GRID, lw=1)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        for s in ("left", "bottom"):
            ax.spines[s].set_color("#b8bcc8")
        ax.tick_params(colors=DIM)
    axes[0].set_ylabel("Seconds to receive (log scale)", color=INK, labelpad=8)
    handles = [Line2D([], [], color=c, marker="o", ms=11, mec="white", mew=2, lw=2.2, alpha=1,
                      ls="--" if sim == "loop" else "-") for _, _, c, sim in series]
    for h, (_, _, c, sim) in zip(handles, series):
        if sim == "loop":
            h.set_color(LOOPGRAY); h.set_markerfacecolor(c)
    labels = [n for _, n, _, _ in series]
    handles += [Line2D([], [], color=DIM, marker="o", ls="none", ms=11, mec="white", mew=2),
                Line2D([], [], color=DIM, lw=2.2)]
    labels += ["one measured run", "simulated average"]
    fig.legend(handles, labels, loc="upper left", bbox_to_anchor=(0.065, 0.845), ncol=6, frameon=False, fontsize=13,
               handlelength=2.6, columnspacing=1.6)
    fig.text(0.07, 0.94, "Measured: UR3's best time beat every other format's best", fontsize=26, fontweight="bold", color=INK)
    fig.text(0.07, 0.895, "Seconds to receive 42 parts of 120 bytes, from the first part read: phone screen (60 Hz) to laptop webcam, jsQR, %d runs.\n"
             "Both loops share the gray dashed line. Its spikes are speeds where a loop keeps missing the same parts." % len(runs),
             fontsize=13.5, color=DIM, va="top")
    fig.text(0.07, 0.015, "Runs by Stan Reeves, December 17, 2026 (proposal/camera-runs/). Simulation: capture_sim.py at every millisecond, %d scans per point.\n"
             "Dots are nudged up to 3 ms sideways so ties stay visible. Draft UR3 proposal, not adopted by Blockchain Commons." % TRIALS, fontsize=11.5, color=DIM)
    fig.savefig("charts/ur3-measured-runs-chart.png", facecolor="white")
    print("wrote ur3-measured-runs-chart.png")
