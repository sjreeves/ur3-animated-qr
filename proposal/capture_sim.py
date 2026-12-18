"""
capture_sim.py: transfer time against display period, with the camera's blur window.

The sender asks for frame k (k = 0, 1, 2, ...) at k*T milliseconds, but a screen changes only
when it refreshes, every 1000/60 ms, so frame k appears at the first refresh at or after k*T
and stays until the next frame appears. The reader looks at the screen every S milliseconds
(+/-3% jitter): S is the camera's frame period, or longer when reading an image takes longer
than a camera frame. A capture at time c records light from c - tau to c, where tau is the
blur window: exposure, the sensor's row-by-row readout, and the screen's own top-to-bottom
redraw. If the frame on screen changed inside that window, the capture holds parts of two
codes and reads nothing. Otherwise it reads the frame with probability P_READ. On top of
that, the reader has blackouts: stretches of time in which it reads nothing at all, because
the camera is aimed away, moving, refocusing, or readjusting its exposure. Blackouts come at
random, on average once every BLACKOUT_EVERY_MS of reading time, and last BLACKOUT_MEAN_MS on
average (exponentially distributed), whatever the format and display period. The reader
arrives at a random moment in the first 5 seconds of the stream, as a person does who starts
the sender and then raises a camera to it. Times are counted from the reader's arrival.

Fitted to Stan Reeves's phone-to-laptop runs of the demo (jsQR at 1280 x 720, a 60 Hz phone
screen; camera-runs/ holds the December 17 runs). All four sessions fit a blur window of
about 15 ms, close to one screen refresh, with the reader looking at every camera frame:
about every 39 ms at 30 fps requested (the camera delivered about 25.5, measured on
December 17) and every 67 ms at 15 fps. The December 17 runs at 50 ms and slower give
P_READ = 0.97 from the runs without blind stretches, and 9 blind stretches of 1 s or more in
243 s of scanning, 2.8 s long on average (1.0 to 9.5 s). `python3 capture_sim.py check`
replays the UR3 runs and the December 17 runs of every format.

Writes capture_sim.json. Standard library only. Run: python3 capture_sim.py
"""
import json, math, random, statistics, sys, zlib
from multiprocessing import Pool
from frame_rate_sim import Peeler
import ur_repair as u

P_READ, JITTER, ARRIVAL_MS = 0.97, 0.03, 5000
BLACKOUT_EVERY_MS, BLACKOUT_MEAN_MS = 27_000, 2_800
REFRESH = 1000 / 60                             # the sending screen redraws 60 times a second
LIMIT_MS = 600_000                              # a transfer that takes over 10 minutes counts as failed


def shown(k, T):
    """When frame k appears: the first screen refresh at or after k*T."""
    return math.ceil(k * T / REFRESH - 1e-9) * REFRESH


def frame_at(c, T):
    """The frame on screen at time c (ms since the stream started)."""
    k = int(c // T)
    while shown(k + 1, T) <= c:
        k += 1
    while k > 0 and shown(k, T) > c:
        k -= 1
    return k


def reads(T, S, tau, rnd):
    """Yields (ms since arrival, frame index) for each capture that reads a code."""
    arrival = rnd.uniform(0, ARRIVAL_MS)        # the stream started at frame 0, before the reader arrived
    c = arrival
    if max(T, REFRESH) <= tau:                  # no capture can ever be clean
        return
    blind_from = arrival + rnd.expovariate(1 / BLACKOUT_EVERY_MS)
    blind_to = blind_from + rnd.expovariate(1 / BLACKOUT_MEAN_MS)
    while c - arrival < LIMIT_MS:
        c += S * (1 + rnd.uniform(-JITTER, JITTER))
        while c >= blind_to:                    # the next blackout
            blind_from = blind_to + rnd.expovariate(1 / BLACKOUT_EVERY_MS)
            blind_to = blind_from + rnd.expovariate(1 / BLACKOUT_MEAN_MS)
        if c >= blind_from:                     # blind: reads nothing
            continue
        k = frame_at(c, T)
        if frame_at(c - tau, T) != k:           # the frame changed inside the blur window
            continue
        if rnd.random() < P_READ:
            yield c - arrival, k


def run(N, scheme, T, S, tau, seed):
    """Returns (seconds from arrival, seconds from the first part read), or None after 10 minutes."""
    rnd = random.Random(seed)
    checksum = rnd.getrandbits(32)
    first = None
    if scheme in ("loop", "repair"):
        have = set()
        for t, k in reads(T, S, tau, rnd):
            if first is None:
                first = t
            have.add(k % N if scheme == "loop" else k)
            if len(have) == N:
                return t / 1000, (t - first) / 1000
    if scheme == "lt":
        dec, seen = Peeler(N), set()
        for t, k in reads(T, S, tau, rnd):
            if first is None:
                first = t
            f = k % 100000
            if f in seen:
                continue
            seen.add(f)
            if dec.add(u.choose_fragments(f + 1, N, checksum)):
                return t / 1000, (t - first) / 1000
    return None


def mean_time(args):
    N, scheme, T, S, tau, trials, which = args
    xs = []
    for k in range(trials):
        r = run(N, scheme, T, S, tau, zlib.crc32(repr((N, scheme, T, S, tau, k)).encode()))
        if r is None:
            return None                         # at least one transfer did not finish in 10 minutes
        xs.append(r[which])
    return statistics.mean(xs)


def dec17_runs():
    """Stan's December 17 runs, every format: (camera, format key, period ms, measured seconds, parts read)."""
    import csv
    KEY = {"UR3 repair": "repair", "UR2 fountain": "lt", "Loop": "loop", "BBQr loop": "bbqr"}
    out = []
    for cam, f in (("30 fps", "camera-runs/runs-2026-12-17-30fps.tsv"), ("15 fps", "camera-runs/runs-2026-12-17-15fps.tsv")):
        for r in csv.DictReader(open(f, encoding="utf-8"), delimiter="\t"):
            out.append((cam, KEY[r["Format"]], float(r["Sender ms per frame"]), float(r["Seconds"]), int(r["Parts read"])))
    return out


SESSIONS = {"Dec 16, 30 fps": (15, 39.2), "Dec 16, 15 fps": (15, 67), "Dec 17, 30 fps": (15, 39.2), "Dec 17, 15 fps": (15, 67)}  # tau, S


def check():
    """Replays Stan's runs (42 or 84 parts): measured against simulated seconds, from the first part read."""
    runs = [("Dec 16, 30 fps", "repair", 42, 75, 3.38), ("Dec 16, 30 fps", "repair", 42, 40, 2.93), ("Dec 16, 30 fps", "repair", 42, 31, 2.97),
            ("Dec 16, 30 fps", "repair", 84, 51, 5.66), ("Dec 16, 15 fps", "repair", 84, 50, 8.74),
            ("Dec 16, 15 fps", "repair", 42, 100, 4.68), ("Dec 16, 15 fps", "repair", 42, 49, 4.30), ("Dec 16, 15 fps", "repair", 42, 30, 6.62),
            ("Dec 16, 15 fps", "repair", 42, 20, 14.08)]
    runs += [("Dec 17, " + cam, key, 42, T, m) for cam, key, T, m, _ in dec17_runs()]
    scheme = {"repair": "repair", "lt": "lt", "loop": "loop", "bbqr": "loop"}
    out = []
    for sess, key, N, T, measured in runs:
        tau, S = SESSIONS[sess]
        sim = mean_time((N, scheme[key], T, S, tau, 200, 1))
        out.append({"session": sess, "format": key, "tau": tau, "S": S, "parts": N, "period_ms": T, "measured_s": measured,
                    "simulated_s": None if sim is None else round(sim, 2)})
        print("%s %-6s N %d  T %3d ms   measured %6.2f s   simulated %s" % (sess, key, N, T, measured, "-" if sim is None else "%6.2f s" % sim))
    return out


if __name__ == "__main__":
    cap = next(x for x in json.load(open("capacity.json")) if x["version"] == 10 and x["error"] == "L")
    n = cap["frames_20kb"]
    SCHEMES = [("loop", "loop", n["v2"]), ("bbqr", "loop", n["bbqr"]), ("lt", "lt", n["v2"]), ("repair", "repair", n["ur3"])]
    if sys.argv[1:] == ["check"]:
        check(); sys.exit()
    PERIODS = [20, 25, 30, 35, 40, 50, 60, 67, 75, 85, 100, 120, 133, 150, 175, 200]
    CAMERAS = {"30fps": (15, 39.2), "15fps": (15, 67)}     # tau, S
    GRID_TAU, GRID_S = (0, 5, 10, 15, 20, 25, 30), (33.3, 50, 67, 100)
    TRIALS, GRID_TRIALS = 400, 60
    jobs = []
    for cam, (tau, S) in CAMERAS.items():
        for key, scheme, N in SCHEMES:
            for T in PERIODS:
                jobs.append((("curve", cam, key, T), (N, scheme, T, S, tau, TRIALS, 0)))
    for tau in GRID_TAU:
        for S in GRID_S:
            for key, scheme, N in SCHEMES:
                for T in PERIODS:
                    jobs.append((("grid", tau, S, key, T), (N, scheme, T, S, tau, GRID_TRIALS, 0)))
    with Pool(2) as pool:
        results = pool.map(mean_time, [a for _, a in jobs], chunksize=4)
    R = {"curves": {}, "grid": {}}
    for (kind, *k), v in zip([j for j, _ in jobs], results):
        if kind == "curve":
            cam, key, T = k
            R["curves"].setdefault(cam, {}).setdefault(key, {})[T] = None if v is None else round(v, 2)
        else:
            tau, S, key, T = k
            R["grid"].setdefault("%g/%g" % (tau, S), {}).setdefault(key, {})[T] = None if v is None else round(v, 2)
    R["check"] = check()
    R["meta"] = {"message_bytes": 20000, "qr": "version 10, level L", "fragments": {k: N for k, _, N in SCHEMES},
                 "cameras": CAMERAS, "periods_ms": PERIODS, "trials": TRIALS, "grid_trials": GRID_TRIALS,
                 "grid_tau_ms": GRID_TAU, "grid_S_ms": GRID_S, "p_read": P_READ, "blackout_every_ms": BLACKOUT_EVERY_MS, "blackout_mean_ms": BLACKOUT_MEAN_MS, "jitter": JITTER, "arrival_ms": ARRIVAL_MS, "refresh_hz": 60}
    json.dump(R, open("capture_sim.json", "w"), indent=1)
    print("wrote capture_sim.json")
