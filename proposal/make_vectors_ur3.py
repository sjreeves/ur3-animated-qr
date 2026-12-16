"""Generates every UR3 test vector quoted in the guide (test-vectors-ur3.json).
test_vectors_ur3.py re-checks them against the guide. Run: python3 make_vectors_ur3.py"""
import hashlib
import json

import ur_repair as base
import ur3

V = {}

V["base32"] = [[raw.hex(), ur3.base32_encode(raw)] for raw in
               (b"", b"f", b"fo", b"foo", b"foob", b"fooba", b"foobar")]

V["points"] = {"seqLen": 9, "parts": [1, 9, 10, 11, 65536, 65537],
               "points": [ur3.part_point(k, 9) for k in (1, 9, 10, 11, 65536, 65537)]}

# The bc-ur message: CBOR byte string of makeMessage(256), maxFragmentLen 30.
msg = bytes([0x59, 0x01, 0x00]) + base.make_message(256)
enc = ur3.Encoder("bytes", msg, 30)
n = enc.seq_len
V["small"] = {
    "message_cbor_sha256": hashlib.sha256(msg).hexdigest(),
    "seqLen": n, "fragmentLen": enc.fragment_len, "symbolLen": ur3.symbol_length(enc.fragment_len),
    "checksum": enc.checksum,
    "part_1_cbor_hex": enc.part_cbor(1).hex(),
    "part_10_cbor_hex": enc.part_cbor(10).hex(),
    "stream_first_12": [enc.next_part() for _ in range(12)],
}
assert enc.part_data(10) == base.repair_data(enc.fragments, 1)
decode_from = [enc.part(k) for k in (1, 3, 5, 7, 9, 10, 11, 12, 13)]
d = ur3.Decoder()
for p in decode_from:
    d.receive_part(p)
assert d.result == msg
V["small"]["decode_from"] = decode_from

# A message too long for GF(256): CBOR byte string of makeMessage(10000), maxFragmentLen 30.
big = bytes([0x59, 0x27, 0x10]) + base.make_message(10000)
enc2 = ur3.Encoder("bytes", big, 30)
N = enc2.seq_len
V["large"] = {
    "seqLen": N, "fragmentLen": enc2.fragment_len, "checksum": enc2.checksum,
    "part_1": enc2.part(1), "part_N_plus_1": enc2.part(N + 1), "part_N_plus_400": enc2.part(N + 400),
    "sha256_of_cbor_parts_1_to_N_plus_400": hashlib.sha256(
        b"".join(enc2.part_cbor(k) for k in range(1, N + 401))).hexdigest(),
}
d = ur3.Decoder()
missing = 0
k = 0
while d.result is None:
    k += 1
    if k <= N and k % 7 == 0:
        missing += 1
        continue
    d.receive_part(enc2.part(k))
assert d.result == big and k - N == missing
V["large"]["decode_every_7th_missing"] = {"missing": missing, "last_part": k}

json.dump(V, open("test-vectors-ur3.json", "w"), indent=1)
print("points", V["points"]["points"], "small", n, enc.fragment_len, "large", N, "missing", missing)
print("\n".join(V["small"]["stream_first_12"][8:]))
