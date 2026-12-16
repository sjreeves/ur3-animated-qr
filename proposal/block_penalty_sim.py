"""Repair frames needed after the first pass: one GF(2^16) code versus 19 GF(256) blocks of ~128 fragments."""
import random, statistics
r = random.Random(5)
N, B, p = 2400, 19, 0.9
sizes = [N // B + (1 if b < N % B else 0) for b in range(B)]
blk, one = [], []
for t in range(4000):
    short = [sum(r.random() >= p for _ in range(s)) for s in sizes]
    need, frames = sum(short), 0
    while need > 0:
        frames += 1
        if r.random() < p: need -= 1
    one.append(frames)
    rem = short[:]; frames = 0
    while any(rem):                      # each cycle shows one repair part per block, in shuffled order
        order = list(range(B)); r.shuffle(order)
        for b in order:
            frames += 1
            if rem[b] and r.random() < p: rem[b] -= 1
            if not any(rem): break
    blk.append(frames)
print("one code: %.0f repair frames (%.3fx overall); 19 blocks: %.0f (%.3fx)" % (
    statistics.mean(one), (N + statistics.mean(one)) / N, statistics.mean(blk), (N + statistics.mean(blk)) / N))
