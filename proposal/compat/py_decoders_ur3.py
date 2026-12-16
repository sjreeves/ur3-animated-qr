"""Feeds streams_ur3.json to a version 2 Python decoder.
Usage: python3 -I compat/py_decoders_ur3.py <decoder source folder> compat/streams_ur3.json
  foundation-ur-py: the repository's top folder (it holds ur/); SeedSigner: the repository's src folder.
Expected for a version 2 decoder: A never completes and accepts no UR3 part; B and C complete
with the right message from the version 2 parts alone."""
import json
import sys

s = json.load(open(sys.argv[2]))
want = bytes.fromhex(s["message_cbor_hex"])
sys.path.insert(0, sys.argv[1])
if "seedsigner" in sys.argv[1].lower():
    from seedsigner.helpers.ur2.ur_decoder import URDecoder
else:
    from ur.ur_decoder import URDecoder

for name in ("A", "B", "C"):
    d = URDecoder()
    fed = raised = ur3_accepted = 0
    for p in s[name]:
        fed += 1
        try:
            ok = d.receive_part(p)
        except Exception:
            raised += 1
            ok = False
        if ok and p.split("/")[1].startswith("r"):
            ur3_accepted += 1
        if d.is_complete():
            break
    res = d.result if d.is_complete() and d.is_success() else None
    print("%s: parts fed %d, complete %s, message ok %s, UR3 parts accepted %d, exceptions %d"
          % (name, fed, d.is_complete(), (res.cbor == want) if res else None, ur3_accepted, raised))
