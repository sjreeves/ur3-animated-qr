"""Writes streams_ur3.json: UR3 streams for testing version 2 decoders.
A: a UR3 stream alone (parts 1..3N).
B: a version 2 stream with UR3 parts of the same message interleaved.
C: one UR3 part first, then a version 2 stream of the same message (does the UR3 part disturb the decoder?).
Run from the package folder: python3 compat/make_streams_ur3.py"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import ur_repair as base  # noqa: E402
import ur3  # noqa: E402

body = base.make_message(586, "Wolf")
msg = base._head(2, len(body)) + body
new = ur3.Encoder("bytes", msg, 60)
old = base.Encoder("bytes", msg, 60)
n = new.seq_len
A = [new.part(k) for k in range(1, 3 * n + 1)]
v2 = [old.next_part() for _ in range(3 * n)]
B = []
for i, p in enumerate(v2):
    B.append(p)
    if i % 2 == 0:
        B.append(new.part(n + 1 + i))
C = [new.part(n + 1)] + v2
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "streams_ur3.json")
json.dump({"message_cbor_hex": msg.hex(), "seq_len": n, "A": A, "B": B, "C": C}, open(out, "w"), indent=1)
print("seqLen", n, "A", len(A), "B", len(B), "C", len(C))
