"""chart_frames_data.py: frames needed to send a 20 KB message in version 10-L QR codes, for the
second announcement chart. Fragment counts come from capacity.json (Bytewords for loop and UR2,
Base32 for UR3); reading uses reception_sim.py's model (each frame read independently).
Writes chart_frames_data.json. Run: python3 chart_frames_data.py"""
import json
import statistics

src = open("reception_sim.py").read()
exec(src[:src.index("models = ")])          # the simulator's functions, without its main loop

cap = next(r for r in json.load(open("capacity.json")) if r["version"] == 10 and r["error"] == "L")
n_v2, n_v3 = cap["frames_20kb"]["v2"], cap["frames_20kb"]["ur3"]
TRIALS = 300
out = {"qr": "10-L", "message": "20 KB", "fragments": {"v2": n_v2, "ur3": n_v3},
       "fragment_bytes": {"v2": cap["v2_fragment"], "ur3": cap["ur3_fragment"]}, "trials": TRIALS, "rows": []}
for rate in (0.9, 0.7):
    row = {"read_rate": rate}
    for scheme, n in (("loop", n_v2), ("lt", n_v2), ("repair", n_v3)):
        xs = [run(n, scheme, ("iid", rate), 1000 * n + k) for k in range(TRIALS)]
        row[scheme] = round(statistics.mean(xs), 1)
    out["rows"].append(row)
    print(row, flush=True)
json.dump(out, open("chart_frames_data.json", "w"), indent=1)
