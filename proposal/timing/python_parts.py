"""Times one version 2.1 mixed part and one repair part in the Python reference, CBOR and Bytewords included."""
import json, sys, time
sys.path.insert(0, "..")
import ur_repair as u
res = {}
for payload, frag in [(3000, 30), (20000, 68), (20000, 30), (70000, 138), (70000, 68)]:
    enc = u.Encoder("bytes", u.make_message(payload, seed="P%d" % payload), frag)
    N = enc.seq_len
    t = time.perf_counter()
    for k in range(1, 101): enc.data_or_mixed_part(N + k)
    mixed = (time.perf_counter() - t) / 100
    t = time.perf_counter()
    for k in range(1, 6): enc.repair_part(k)
    res["%d/%d" % (payload, frag)] = dict(N=N, mixed_part_s=mixed, repair_part_s=(time.perf_counter() - t) / 5)
json.dump(res, open("python_parts.json", "w"), indent=1)
