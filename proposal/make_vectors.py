"""Generates every test vector quoted in the proposal; test_vectors.py re-checks them."""
import hashlib, json
import ur_repair as u

V = {}
# GF(65536)
V["gf"] = {
    "exp_15": u.GF_EXP[15], "exp_16": u.GF_EXP[16],
    "mul_1234_5678": u.gf_mul(0x1234, 0x5678),
    "inv_0002": u.gf_inv(0x0002), "inv_1234": u.gf_inv(0x1234),
    "cauchy_9_0": u.cauchy(9, 0), "cauchy_9_1": u.cauchy(9, 1), "cauchy_9_8": u.cauchy(9, 8),
}
# Points
V["points"] = {"seqLen": 9, "repair_points_r1_r3": [u.repair_point(k, 9) for k in (1, 2, 3)],
               "repair_point_r65527": u.repair_point(65527, 9), "repair_point_r65528": u.repair_point(65528, 9)}
# The bc-ur message: CBOR byte string of makeMessage(256), maxFragmentLen 30
msg = bytes([0x59, 0x01, 0x00]) + u.make_message(256)
enc = u.Encoder("bytes", msg, 30, schedule="repair")
V["small"] = {
    "message_cbor_sha256": hashlib.sha256(msg).hexdigest(),
    "seqLen": enc.seq_len, "fragmentLen": enc.fragment_len, "messageLen": len(msg), "checksum": enc.checksum,
    "symbols_fragment_9": [format(s, "04x") for s in u.to_symbols(enc.fragments[8])],
    "repair_r1_data_hex": u.repair_data(enc.fragments, 1).hex(),
    "repair_r1_cbor_hex": enc.repair_cbor(1).hex(),
    "stream_first_14": [enc.next_part() for _ in range(14)],
}
# Decode scenario: data parts 1,3,5,7,9 and repair parts r1..r4
parts = [enc.data_or_mixed_part(n) for n in (1, 3, 5, 7, 9)] + [enc.repair_part(k) for k in (1, 2, 3, 4)]
d = u.Decoder()
for p in parts: d.receive_part(p)
assert d.result == msg
V["small"]["decode_from"] = parts
# A message too long for GF(256): CBOR byte string of makeMessage(10000), maxFragmentLen 30
big = bytes([0x59, 0x27, 0x10]) + u.make_message(10000)
enc2 = u.Encoder("bytes", big, 30, schedule="repair")
N = enc2.seq_len
V["large"] = {"seqLen": N, "fragmentLen": enc2.fragment_len, "checksum": enc2.checksum,
              "repair_r1": enc2.repair_part(1), "repair_r400": enc2.repair_part(400),
              "sha256_of_repair_cbor_r1_to_r400": hashlib.sha256(b"".join(enc2.repair_cbor(k) for k in range(1, 401))).hexdigest()}
# Decode with every 7th data part missing, then repair parts in order
d = u.Decoder(); missing = 0
for n in range(1, N + 1):
    if n % 7 == 0: missing += 1
    else: d.receive_part(enc2.data_or_mixed_part(n))
used = 0
while d.result is None:
    used += 1; d.receive_part(enc2.repair_part(used))
assert d.result == big and used == missing
V["large"]["decode_every_7th_missing"] = {"missing": missing, "repair_parts_used": used}
json.dump(V, open("test-vectors.json", "w"), indent=1)
print(json.dumps(V["gf"]), V["points"], N, missing)
print(V["small"]["stream_first_14"][9:])
