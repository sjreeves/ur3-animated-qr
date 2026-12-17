"""
capture_sim.py: transfer time against display period, with the camera's blur window.

The display shows frame k (k = 0, 1, 2, ...) from k*T to (k+1)*T milliseconds. The reader
looks at the screen every S milliseconds (+/-10% jitter): S is the camera's frame period,
or longer when reading an image takes longer than a camera frame. A capture at time c
records light from c - tau to c, where tau is the blur window (exposure plus sensor
readout). If the display changed frames inside that window, the capture holds parts of
two codes and reads nothing. Otherwise it reads the frame on screen with probability
P_READ. The display starts at frame 0 and the reader arrives at a random moment in
its first 10 looks, as a person does who raises a camera to an animation that has
just started (frame_rate_sim.py makes the same assumption).

Fitted to Stan Reeves's phone-to-laptop runs of the demo (December 16, 2026, jsQR at
1280 x 720): a 30 fps camera gave tau = 3 ms, S = 59 ms; a 15 fps camera gave
tau = 15.5 ms, S = 67 ms; P_READ = 0.90 in both. `python3 capture_sim.py check`
replays those runs.

Writes capture_sim.json. Standard library only. Run: python3 capture_sim.py
"""
import json, math, random, statistics, sys, zlib
from multiprocessing import Pool
from frame_rate_sim import Peeler
import ur_repair as u

P_READ, JITTER, ARRIVAL_LOOKS = 0.90, 0.10, 10
LIMIT_MS = 600_000                              # a transfer that takes over 10 minutes counts as failed


def reads(T, S, tau, rnd):
    """Yields (ms since arrival, frame index) for each capture that reads a code."""
    arrival = rnd.uniform(0, ARRIVAL_LOOKS * S)    # the stream starts at frame 0, as in frame_rate_sim.py
    c = arrival
    if T <= tau:                                # no capture can ever be clean
        return
    while c - arrival < LIMIT_MS:
        c += S * (1 + rnd.uniform(-JITTER, JITTER))
        k = math.floor(c / T)
        if math.floor((c - tau) / T) != k:      # the frame changed during the exposure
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


def check():
    """Replays Stan's UR3 runs (42 or 84 parts): measured seconds, from the first part read."""
    runs = [("30 fps", 3, 59, 42, 75, 3.38), ("30 fps", 3, 59, 42, 40, 2.93), ("30 fps", 3, 59, 42, 31, 2.97),
            ("30 fps", 3, 59, 84, 51, 5.66), ("15 fps", 15.5, 67, 84, 50, 8.74),
            ("15 fps", 15.5, 67, 42, 100, 4.68), ("15 fps", 15.5, 67, 42, 49, 4.30), ("15 fps", 15.5, 67, 42, 30, 6.62),
            ("15 fps", 15.5, 67, 42, 20, 14.08)]
    out = []
    for cam, tau, S, N, T, measured in runs:
        sim = mean_time((N, "repair", T, S, tau, 400, 1))
        out.append({"camera": cam, "tau": tau, "S": S, "parts": N, "period_ms": T, "measured_s": measured, "simulated_s": round(sim, 2)})
        print("%s  N %d  T %3d ms   measured %5.2f s   simulated %5.2f s" % (cam, N, T, measured, sim))
    return out


if __name__ == "__main__":
    cap = next(x for x in json.load(open("capacity.json")) if x["version"] == 10 and x["error"] == "L")
    n = cap["frames_20kb"]
    SCHEMES = [("loop", "loop", n["v2"]), ("bbqr", "loop", n["bbqr"]), ("lt", "lt", n["v2"]), ("repair", "repair", n["ur3"])]
    if sys.argv[1:] == ["check"]:
        check(); sys.exit()
    PERIODS = [20, 25, 30, 35, 40, 50, 60, 67, 75, 85, 100, 120, 133, 150, 175, 200]
    CAMERAS = {"good": (3, 59), "dim": (15.5, 67), "queue": (3, 33.3)}     # tau, S
    GRID_TAU, GRID_S = (0, 5, 10, 15, 20, 25, 30), (33.3, 50, 67, 100)
    TRIALS, GRID_TRIALS = 200, 40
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
                 "grid_tau_ms": GRID_TAU, "grid_S_ms": GRID_S, "p_read": P_READ}
    json.dump(R, open("capture_sim.json", "w"), indent=1)
    print("wrote capture_sim.json")
