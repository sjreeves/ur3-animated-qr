"""
End-to-end decoder and encoder CPU time in pure Python, UR 2.1 (LT fountain) versus a repair
stream, for the same message and the same read pattern. Both run in the same interpreter,
so the ratio between them should carry over to slower machines running Python, such as a Pi Zero.
"""
import json, random, sys, time
sys.path.insert(0, "..")
import ur_repair as u

def run(msg, frag, schedule, read_rate, seed):
    enc = u.Encoder("bytes", msg, frag, schedule=schedule)
    rnd = random.Random(seed)
    parts, t_enc = [], 0.0
    d = u.Decoder(); t_dec = 0.0; shown = 0
    while not d.is_complete():
        t = time.perf_counter(); p = enc.next_part(); t_enc += time.perf_counter() - t
        shown += 1
        if rnd.random() < read_rate:
            t = time.perf_counter(); d.receive_part(p); t_dec += time.perf_counter() - t
    assert d.result == msg
    return dict(N=enc.seq_len, frames_shown=shown, encode_seconds=t_enc, decode_seconds=t_dec,
                encode_per_frame=t_enc / shown)

out = []
for payload, frag in [(3000, 30), (20000, 68), (20000, 30), (70000, 138), (70000, 68)]:
    msg = u.make_message(payload, seed="P%d" % payload)
    for rate in (0.9, 0.7):
        for schedule in ("ur2", "repair"):
            r = run(msg, frag, schedule, rate, seed=payload + frag)
            r.update(payload=payload, frag=frag, read_rate=rate, schedule=schedule)
            out.append(r); print(json.dumps(r), flush=True)
json.dump(out, open("python_e2e.json", "w"), indent=1)
