"""
Frames shown per frame needed, for three ways of sending N fragments over a lossy optical link:
  loop    UR 2.1 data parts repeated 1..N, 1..N, ...
  lt      UR 2.1 stream: data parts 1..N, then mixed parts (bc-ur fragment chooser, peeling decoder)
  repair  UR 2.2 repair stream: data parts 1..N, then repair parts; done at N distinct parts
Each displayed frame is read independently with probability p, or the reader takes every
second frame with +/-20% timing jitter. Standard library only.
"""
import random, statistics, sys, json
import ur_repair as u

def reads(model, rnd):
    t = -1
    if model[0] == "iid":
        while True:
            t += 1
            if rnd.random() < model[1]: yield t
    else:  # ("rate", r, p): reader samples every r frames with jitter
        time, last = rnd.random() * model[1], -1
        while True:
            frame = int(time); time += model[1] * (1 + 0.2 * (2 * rnd.random() - 1))
            if frame != last and rnd.random() < model[2]: last = frame; yield frame

class Peeler:  # symbolic version of the BCR-2024-001 decoder
    def __init__(self, n): self.n, self.have, self.mixed, self.q = n, set(), [], []
    def add(self, idx):
        self.q.append(set(idx))
        while self.q and len(self.have) < self.n:
            p = self.q.pop()
            p -= self.have
            for m in self.mixed:
                if m < p: p -= m
            if not p: continue
            if len(p) == 1:
                self.have |= p; keep = []
                for m in self.mixed:
                    m2 = m - p
                    (self.q.append(m2) if len(m2) == 1 else keep.append(m2))
                self.mixed = keep
            else:
                keep = []
                for m in self.mixed:
                    if p < m:
                        m2 = m - p; (self.q.append(m2) if len(m2) == 1 else keep.append(m2))
                    else: keep.append(m)
                keep.append(p); self.mixed = keep
        return len(self.have) == self.n

def run(N, scheme, model, seed):
    rnd = random.Random(seed); checksum = rnd.getrandbits(32)
    if scheme == "loop":
        have = set()
        for t in reads(model, rnd):
            have.add(t % N)
            if len(have) == N: return t + 1
    if scheme == "repair":
        got = 0
        for t in reads(model, rnd):
            got += 1
            if got == N: return t + 1
    if scheme == "lt":
        dec = Peeler(N)
        for t in reads(model, rnd):
            if dec.add(u.choose_fragments(t + 1, N, checksum)): return t + 1

models = {"90% read": ("iid", 0.9), "70% read": ("iid", 0.7), "reader 2x slower, 95% read": ("rate", 2.0, 0.95)}
out = []
for name, model in models.items():
    for N in (10, 100, 1000):
        trials = 400 if N < 1000 else 60
        row = {"model": name, "N": N}
        for scheme in ("loop", "lt", "repair"):
            xs = sorted(run(N, scheme, model, 1000 * N + k) / N for k in range(trials))
            row[scheme] = (round(statistics.mean(xs), 2), round(xs[int(0.95 * (len(xs) - 1))], 2))
        out.append(row); print(row, flush=True)
json.dump(out, open("reception.json", "w"), indent=1)
