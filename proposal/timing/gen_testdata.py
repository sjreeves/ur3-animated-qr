"""Writes testdata.txt: inputs and expected outputs from ur_repair.py for the C kernels to match."""
import sys
sys.path.insert(0, "..")
import ur_repair as u

out = []
for label, msg in [("small", bytes([0x59, 0x01, 0x00]) + u.make_message(256)),
                   ("large", bytes([0x59, 0x27, 0x10]) + u.make_message(10000))]:
    enc = u.Encoder("bytes", msg, 30, schedule="repair")
    N, L = enc.seq_len, enc.fragment_len
    out.append("case %s %d %d %d" % (label, N, L, enc.checksum))
    for f in enc.fragments:
        out.append("frag " + f.hex())
    for k in (1, 2, 3, 4, 5, 400):
        out.append("repair %d %s" % (k, u.repair_data(enc.fragments, k).hex()))
    for s in list(range(N + 1, N + 31)) + [N + 1000, N + 100000]:
        idx = u.choose_fragments(s, N, enc.checksum)
        out.append("choose %d %d %s" % (s, len(idx), " ".join(map(str, idx))))
    cbor = enc.repair_cbor(1)
    out.append("bytewords %s %s" % (cbor.hex(), enc.repair_part(1).split("/")[-1]))
    out.append("end")
open("testdata.txt", "w").write("\n".join(out) + "\nstop\n")
print(len(out), "lines")
