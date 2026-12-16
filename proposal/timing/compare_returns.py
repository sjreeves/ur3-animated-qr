"""Checks that every emulated kernel returned the same value as the same code run natively."""
import json, sys
host = {}
for line in open("host_driver.out"):
    f = line.split()
    if f[0] == "text": host[("text", int(f[1]), int(f[2]))] = int(f[3])
    elif f[0] == "lt": host[("lt", int(f[1]), int(f[2]))] = int(f[3])
    elif f[0] == "enc": host[("enc", int(f[1]), int(f[2]), int(f[3]))] = int(f[4])
    elif f[0] in ("row", "solve"): host[(f[0], int(f[1]), int(f[2]), int(f[3]), int(f[4]))] = int(f[5])
M = {"tables": 0, "nibble": 1, "bitwise": 2}
for path in sys.argv[1:]:
    ok = bad = 0
    for line in open(path):
        r = json.loads(line); k = r["kernel"]
        if k == "table_init": continue
        if k in ("bytewords_part", "base32_part"): key = ("text", r["frag"], 1 if k == "base32_part" else 0)
        elif k == "lt_mixed_part": key = ("lt", r["payload"], r["frag"])
        elif k == "encode_repair_part": key = ("enc", r["payload"], r["frag"], M[r["method"]])
        else: key = ("row" if k == "row_update" else "solve", r["payload"], r["frag"], 0 if r["loss"] < 0.2 else 1, M[r["method"]])
        if host[key] == r["ret"]: ok += 1
        else: bad += 1; print("MISMATCH", path, key, host[key], r["ret"])
    print(path, "matches:", ok, "mismatches:", bad)
