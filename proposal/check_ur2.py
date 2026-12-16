import ur_repair as u
# MUR guide vectors
rng = u.Xoshiro256(b"Wolf")
assert [rng.next() % 100 for _ in range(10)] == [42, 81, 85, 8, 82, 84, 76, 73, 70, 88]
assert u.find_nominal_fragment_length(12345, 1005, 1955) == 1764
assert u.find_nominal_fragment_length(12345, 1005, 30000) == 12345
assert u.encode_part_cbor([12, 8, 100, 0x12345678, bytes([1,5,3,3,5])]).hex() == "850c0818641a12345678450105030305"
msg = u.make_message(256)
enc = u.Encoder("bytes", msg, 30, schedule="ur2")
cb = []
for n in range(1, 21):
    data = bytes(enc.fragment_len)
    for i in u.choose_fragments(n, enc.seq_len, enc.checksum): data = u._xor(data, enc.fragments[i])
    cb.append(u.encode_part_cbor([n, enc.seq_len, len(msg), enc.checksum, data]).hex())
assert cb[0] == "8501091901001a0167aa07581d916ec65cf77cadf55cd7f9cda1a1030026ddd42e905b77adc36e4f2d3c"
assert cb[9] == "850a091901001a0167aa07581d330f0f33a05eead4f331df229871bee733b50de71afd2e5a79f196de09"
assert cb[19] == "8514091901001a0167aa07581de055c2433562184fa71b4be94f262e200f01c6f74c284b0dc6fae6673f"
# bc-ur test_ur_encoder: message is the CBOR byte string of the 256-byte message
import sys, re
expected = re.findall(r'"(ur:bytes/[0-9]+-9/[a-z]+)"', open(sys.argv[1]).read())[:20]
ur_msg = bytes([0x59, 0x01, 0x00]) + msg
enc = u.Encoder("bytes", ur_msg, 30, schedule="ur2")
parts = [enc.next_part() for _ in range(20)]
assert parts == expected, [(a, b) for a, b in zip(parts, expected) if a != b][:2]
# bytewords spec vector
assert u.bytewords_encode(bytes.fromhex("d99d6ca20150c7098580125e2ab0981253468b2dbc5202c11947da")) == "tantjzoeadgdstaslplabghydrpfmkbggufgludprfgmaosecffltnsoaawkbd"
# decoder on the UR 2.1 stream, starting late
d = u.Decoder()
for p in parts[3:]:
    d.receive_part(p)
print("UR2 vectors OK; decoder from parts 4..20:", d.result == ur_msg)
