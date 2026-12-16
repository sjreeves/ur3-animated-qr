"""chart_data.py: denser frame-rate simulation for the announcement chart (chart_data.json).
Uses frame_rate_sim.run unchanged: reader reads 90% of attempts, 10% jitter, arrives in the
first 10 decode periods; 100 fragments; time from arrival in decode periods per fragment.
Run: python3 chart_data.py"""
import json
import statistics
import frame_rate_sim as f

SPEEDS = (0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 2.5, 3.0, 4.0)
N, TRIALS = 100, 300
rows = []
for speed in SPEEDS:
    row = {"speed": speed}
    for scheme in ("loop", "lt", "repair"):
        xs = sorted(f.run(N, scheme, speed, 7919 * N + 31 * k + int(speed * 100)) for k in range(TRIALS))
        row[scheme] = [round(statistics.mean(xs), 3), round(xs[int(0.95 * len(xs)) - 1], 3)]
    rows.append(row)
    print(row, flush=True)
json.dump({"N": N, "trials": TRIALS, "rows": rows}, open("chart_data.json", "w"), indent=1)
