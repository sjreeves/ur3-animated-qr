"""capture_analysis.py: best display period per format and camera, and the safe period for a
sender that does not know the camera (capture_sim.json). Writes capture_analysis.json."""
import json
D = json.load(open("capture_sim.json"))
P = D["meta"]["periods_ms"]
KEYS = ["loop", "bbqr", "lt", "repair"]
NAME = {"loop": "UR2 parts, looped", "bbqr": "BBQr (loop)", "lt": "UR2 fountain", "repair": "UR3"}
INF = float("inf")
val = lambda d, T: INF if d[str(T)] is None else d[str(T)]
out = {"best": {}, "safe": {}, "queue_gain": {}}
for cam, curves in D["curves"].items():
    for k in KEYS:
        T = min(P, key=lambda t: val(curves[k], t))
        out["best"].setdefault(cam, {})[k] = {"period_ms": T, "seconds": val(curves[k], T)}
for k in KEYS:
    worst = {}
    for T in P:
        r = 1.0
        for cam, g in D["grid"].items():
            best = min(val(g[k], t) for t in P)
            r = max(r, val(g[k], T) / best)
        worst[T] = r
    T = min(P, key=lambda t: worst[t])
    out["safe"][k] = {"period_ms": T, "worst_ratio": round(worst[T], 2),
                      "worst_ratio_at": {str(t): (None if worst[t] == INF else round(worst[t], 2)) for t in P}}
for k in KEYS:
    g, q = out["best"]["good"][k]["seconds"], out["best"]["queue"][k]["seconds"]
    out["queue_gain"][k] = round(g / q, 2)
json.dump(out, open("capture_analysis.json", "w"), indent=1)
for cam in D["curves"]:
    print(cam, {NAME[k]: (v["period_ms"], v["seconds"]) for k, v in out["best"][cam].items()})
for k in KEYS:
    s = out["safe"][k]
    print("safe", NAME[k], s["period_ms"], "ms, worst", s["worst_ratio"], "x best;", {t: s["worst_ratio_at"][str(t)] for t in (40, 50, 67, 85, 100, 133, 200)})
print("queue gain", out["queue_gain"])
