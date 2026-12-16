"""Times the pure-Python reference (ur_repair.py) on this computer for the same workloads."""
import json, random, sys, time
sys.path.insert(0, "..")
import ur_repair as u

def best(fn, reps=3):
    b = 1e9
    for _ in range(reps):
        t = time.perf_counter(); fn(); b = min(b, time.perf_counter() - t)
    return b

out = []
for payload, frag in [(3000, 30), (3000, 68), (20000, 30), (20000, 68), (20000, 138), (70000, 68), (70000, 138), (70000, 465)]:
    N = -(-payload // frag)
    r = random.Random(N)
    fr = [bytes(r.randrange(256) for _ in range(frag)) for _ in range(N)]
    t_enc = best(lambda: u.repair_data(fr, 1))
    for loss in (0.10, 0.30):
        e = max(1, int(N * loss + 0.5))
        miss = set(r.sample(range(N), e))
        reps = {u.repair_point(k, N): u.to_symbols(u.repair_data(fr, k)) for k in range(1, e + 1)}
        def decode():
            d = u.Decoder(); d.params = (N, N * frag, 0, frag); d.type = "bytes"
            for i in range(N):
                if i not in miss: d.simple[i] = fr[i]
            d.repairs = dict(reps)
            d._finish = lambda: None
            d._run()
            assert all(d.simple[i] == fr[i] for i in miss)
        t_dec = best(decode, reps=1)
        out.append(dict(payload=payload, frag=frag, N=N, loss=loss, e=e, encode_seconds=t_enc, decode_seconds=t_dec))
        print(json.dumps(out[-1]), flush=True)
json.dump(out, open("python_results.json", "w"), indent=1)
