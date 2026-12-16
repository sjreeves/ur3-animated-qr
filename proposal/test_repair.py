import itertools, random, time
from array import array
import ur_repair as u

r = random.Random(7)

# 1. Field: x generates all 65535 nonzero elements; inverses check out
assert len(set(u.GF_EXP[:u.GF_ORDER])) == u.GF_ORDER
for a in r.sample(range(1, 65536), 2000): assert u.gf_mul(a, u.gf_inv(a)) == 1

# 2. Closed-form Cauchy inverse equals Gaussian elimination
for trial in range(300):
    N = r.choice([1, 2, 9, 50, 300, 2425])
    e = r.randint(1, min(N, 12))
    ys = r.sample(range(N), e); xs = [u.repair_point(k, N) for k in r.sample(range(1, 5000), e)]
    if len(set(xs)) < e: continue
    M = [[u.cauchy(x, y) for y in ys] for x in xs]
    rhs = [array("H", [r.randrange(65536) for _ in range(3)]) for _ in range(e)]
    inv = u.cauchy_inverse(xs, ys)
    closed = []
    for uu in range(e):
        out = array("H", [0, 0, 0])
        for rr in range(e): u._mul_add(out, inv[uu][rr], rhs[rr])
        closed.append(out)
    assert closed == u.gf_solve_gauss(M, rhs)
print("closed-form Cauchy inverse matches Gaussian elimination")

def frags_for(N, L, seed):
    q = random.Random(seed); return [bytes(q.randrange(256) for _ in range(L)) for _ in range(N)]

def recover(fr, have_data, repair_nums):
    N = len(fr); L = len(fr[0])
    d = u.Decoder(); d.params = (N, N * L, 0, L); d.type = "bytes"
    for i in have_data: d.simple[i] = fr[i]
    for rn in repair_nums:
        if u.repair_point(rn, N) not in d.repairs:
            d._add_repair(u.repair_point(rn, N), u.to_symbols(u.repair_data(fr, rn)))
    d._finish = lambda: None
    d._run()
    return all(d.simple.get(i) == fr[i] for i in range(N))

# 3. Exhaustive: every N-subset of N data + M repair parts decodes (odd and even fragment lengths)
t = time.time(); count = 0
for N, M, L in [(1, 6, 3), (2, 6, 4), (3, 6, 3), (4, 5, 2), (5, 5, 5), (6, 4, 1), (7, 4, 6), (8, 4, 3)]:
    fr = frags_for(N, L, N)
    items = [("d", i) for i in range(N)] + [("r", k) for k in range(1, M + 1)]
    for sub in itertools.combinations(items, N):
        assert recover(fr, [i for k, i in sub if k == "d"], [i for k, i in sub if k == "r"]), (N, sub)
        count += 1
print("exhaustive subsets OK:", count, "in %.1fs" % (time.time() - t))

# 4. Random large cases: any N distinct parts, chosen at random from a long stream
t = time.time()
for trial in range(12):
    N = r.choice([129, 300, 1000])
    fr = frags_for(N, r.choice([9, 10]), 100 + trial)
    keep = set(r.sample(range(N), int(N * r.uniform(0.6, 0.97))))
    reps = r.sample(range(1, 3 * N), N - len(keep))
    assert recover(fr, keep, reps)
print("random large recoveries OK in %.1fs" % (time.time() - t))

# 5. End to end through UR strings, all schedules, random losses
t = time.time()
for sched in ["repair", "ur2"]:
    for trial in range(25):
        size = r.choice([100, 259, 1000, 4000])
        msg = u.make_message(size, seed="T%d" % trial)
        enc = u.Encoder("bytes", msg, r.choice([30, 68, 138]), schedule=sched)
        d = u.Decoder(); shown = 0
        while not d.is_complete():
            p = enc.next_part(); shown += 1
            if r.random() < 0.75: d.receive_part(p)
            assert shown < 30 * enc.seq_len + 100
        assert d.result == msg and d.error is None
print("end-to-end decodes OK for all schedules in %.1fs" % (time.time() - t))

# 6. A decoder that sees only repair parts first, then a few data parts
msg = u.make_message(259)
enc = u.Encoder("bytes", msg, 30, schedule="repair")
d = u.Decoder()
for k in range(1, 6): assert d.receive_part(enc.repair_part(k))
for s in (2, 4, 6, 8): d.receive_part(enc.data_or_mixed_part(s))
assert d.result == msg
print("repair-first decode OK")
