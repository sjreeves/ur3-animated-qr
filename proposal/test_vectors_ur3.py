"""Runs every assert-bearing Python block in a UR3 guide against the reference implementation.
Names from ur3.py take precedence over those from ur_repair.py (Encoder and Decoder are the UR3 ones).
Run: python3 test_vectors_ur3.py bcr-2026-xxx-ur3-multipart.md"""
import hashlib
import re
import sys

import ur_repair
import ur3

guide = open(sys.argv[1]).read()
blocks = [b for b in re.findall(r"```python\n(.*?)```", guide, re.S) if "assert" in b]
for b in blocks:
    ns = {k: getattr(ur_repair, k) for k in dir(ur_repair) if not k.startswith("__")}
    ns.update({k: getattr(ur3, k) for k in dir(ur3) if not k.startswith("__")})
    ns["hashlib"] = hashlib
    exec(b, ns)
print("guide vector blocks passed:", len(blocks))
