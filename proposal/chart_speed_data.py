"""chart_speed_data.py: data for the display-speed chart, per message (chart_speed_data.json).
A 20 KB PSBT in version 10 QR codes at level L, so each scheme has its real number of fragments
(capacity.json): Bytewords for the UR2 loop and the UR2 fountain, Base32 for UR3, and BBQr's own
Base32 parts, which BBQr wallets loop. Uses frame_rate_sim.run unchanged: the reader reads 90% of
its attempts, with 10% timing jitter, and arrives in the first 10 decode periods. Time is from
arrival, in reader decode periods; the chart converts it to seconds for a reader that decodes a
frame every 200 ms. Run: python3 chart_speed_data.py"""
import json
import statistics
import frame_rate_sim as f

SPEEDS = (0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 2.5, 3.0, 4.0)
TRIALS = 300
cap = next(x for x in json.load(open("capacity.json")) if x["version"] == 10 and x["error"] == "L")
n = cap["frames_20kb"]
SCHEMES = (("loop", "loop", n["v2"]), ("bbqr", "loop", n["bbqr"]), ("lt", "lt", n["v2"]), ("repair", "repair", n["ur3"]))
rows = []
for speed in SPEEDS:
    row = {"speed": speed}
    for key, scheme, N in SCHEMES:
        xs = sorted(f.run(N, scheme, speed, 7919 * N + 31 * k + int(speed * 100)) * N for k in range(TRIALS))
        row[key] = [round(statistics.mean(xs), 1), round(xs[int(0.95 * len(xs)) - 1], 1)]
    rows.append(row)
    print(row, flush=True)
json.dump({"message_bytes": 20000, "qr": "version 10, level L", "trials": TRIALS,
           "fragments": {k: N for k, _, N in SCHEMES},
           "fragment_bytes": {"v2": cap["v2_fragment"], "ur3": cap["ur3_fragment"], "bbqr": cap["bbqr_fragment"]},
           "rows": rows}, open("chart_speed_data.json", "w"), indent=1)
