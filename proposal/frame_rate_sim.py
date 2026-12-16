"""
frame_rate_sim.py: how long a transfer takes when the display runs slower or faster
than the reader can decode, for a loop of fixed-rate parts, a version 2.1 LT stream,
and a repair stream.

The reader makes one decode attempt per decode period T (with +/-10% timing jitter),
reads whatever frame is on screen at that moment, and succeeds with probability 0.9.
It arrives at a random moment in the first 10 decode periods, as a person does who
raises a camera to an animation that has already started. The display shows `speed`
frames per decode period. Time is counted from the reader's arrival, in units of
N x T: 1.00 means the reader finished in exactly one decode attempt per fragment.

Not modeled: torn captures when the screen changes during a camera exposure, which
cap useful speed at roughly half the camera's frame rate. Standard library only.
"""
import json, random, statistics, sys
import ur_repair as u

P_READ, JITTER, ARRIVAL = 0.9, 0.10, 10.0
SPEEDS = (0.5, 1.0, 1.5, 2.0, 3.0)


class Peeler:  # symbolic version of the BCR-2024-001 peeling decoder
    def __init__(self, n):
        self.n, self.have, self.mixed, self.q = n, set(), [], []

    def add(self, idx):
        self.q.append(set(idx))
        while self.q and len(self.have) < self.n:
            p = self.q.pop()
            p -= self.have
            for m in self.mixed:
                if m < p:
                    p -= m
            if not p:
                continue
            keep = []
            if len(p) == 1:
                self.have |= p
                for m in self.mixed:
                    m2 = m - p
                    (self.q.append(m2) if len(m2) == 1 else keep.append(m2))
            else:
                for m in self.mixed:
                    if p < m:
                        m2 = m - p
                        (self.q.append(m2) if len(m2) == 1 else keep.append(m2))
                    else:
                        keep.append(m)
                keep.append(p)
            self.mixed = keep
        return len(self.have) == self.n


def frames_read(speed, rnd):
    """Yields (time since arrival, index of the frame on screen) for each successful read."""
    arrival = rnd.uniform(0, ARRIVAL)
    t = arrival
    while True:
        t += 1.0 + rnd.uniform(-JITTER, JITTER)
        if rnd.random() < P_READ:
            yield t - arrival, int(t * speed)


def run(N, scheme, speed, seed):
    rnd = random.Random(seed)
    checksum = rnd.getrandbits(32)
    if scheme == "loop":
        have = set()
        for t, f in frames_read(speed, rnd):
            have.add(f % N)
            if len(have) == N:
                return t / N
    if scheme == "repair":
        have = set()
        for t, f in frames_read(speed, rnd):
            have.add(f)                      # every frame index is a distinct part
            if len(have) == N:
                return t / N
    if scheme == "lt":
        dec, seen = Peeler(N), set()
        for t, f in frames_read(speed, rnd):
            if f in seen:
                continue
            seen.add(f)
            if dec.add(u.choose_fragments(f + 1, N, checksum)):
                return t / N


if __name__ == "__main__":
    out = []
    for N, trials in ((100, 300), (1000, 40)):
        for speed in SPEEDS:
            row = {"N": N, "speed": speed}
            for scheme in ("loop", "lt", "repair"):
                xs = sorted(run(N, scheme, speed, 7919 * N + 31 * k + int(speed * 10)) for k in range(trials))
                row[scheme] = (round(statistics.mean(xs), 2), round(xs[int(0.95 * (len(xs) - 1))], 2))
            out.append(row)
            print(json.dumps(row), flush=True)
    json.dump(out, open("frame_rate.json", "w"), indent=1)
