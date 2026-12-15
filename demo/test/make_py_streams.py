"""Writes py_streams.json: reference UR2 and UR3 streams from the Python implementation, which
test_codec.js compares the JavaScript codec against. Run from demo/: python3 test/make_py_streams.py"""
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", ".."))  # the package folder, for ur_repair.py and ur3.py
import ur_repair as base  # noqa: E402
import ur3  # noqa: E402

out = {}
msg = bytes([0x59, 0x01, 0x00]) + base.make_message(256)
e = base.Encoder("bytes", msg, 30)
out["ur2_bcur_first_30"] = [e.next_part() for _ in range(30)]
big = base._head(2, 5000) + base.make_message(5000, "Demo")
e2 = base.Encoder("crypto-psbt", big, 100)
out["ur2_5000_parts"] = [e2.data_or_mixed_part(k) for k in list(range(1, 61)) + [100, 500, 4000]]
e3 = ur3.Encoder("crypto-psbt", big, 100)
out["ur3_5000_parts"] = [e3.part(k) for k in list(range(1, 61)) + [100, 500, 4000, 65000]]
out["big_hex"] = big.hex()
rng = random.Random(5)
lossy = []
for t in range(12):
    n = rng.choice([300, 1000, 2500, 7000])
    m = base._head(2, n) + base.make_message(n, "L%d" % t)
    frag = rng.choice([17, 30, 64, 101])
    fmt = rng.choice(["ur2", "ur3"])
    enc = base.Encoder("bytes", m, frag) if fmt == "ur2" else ur3.Encoder("bytes", m, frag)
    dec = ur3.Decoder()
    parts = []
    k = rng.randrange(0, 20)
    while not dec.is_complete():
        k += 1
        if rng.random() < 0.3:
            continue
        p = enc.data_or_mixed_part(k) if fmt == "ur2" else enc.part(k)
        parts.append(p)
        dec.receive_part(p)
    lossy.append({"fmt": fmt, "message_hex": m.hex(), "parts": parts})
out["lossy"] = lossy
json.dump(out, open(os.path.join(HERE, "py_streams.json"), "w"))
print("wrote py_streams.json")
