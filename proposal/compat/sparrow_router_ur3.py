"""How often would Sparrow send a UR3 part to its 2020-format decoder?

A Python transcription of Hummingbird's LegacyURDecoder.isLegacyURFragment (sparrowwallet/hummingbird
77025ee), which Sparrow 97b3044 calls on every scanned "ur:" text before its version 2 decoder
(QRScanDialog.java line 250). A part sent there makes the 2020 decoder report itself complete at once
(three path components), fail its digest check, and end the scan with an error.

Run from the package folder: python3 compat/sparrow_router_ur3.py"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import ur_repair as base  # noqa: E402
import ur3  # noqa: E402


def is_legacy_ur_fragment(fragment):
    components = fragment.split("/")
    if len(components) > 3:
        return True
    payload = components[-1].lower()
    if "b" in payload or "i" in payload or "o" in payload:
        return False
    return re.search(r"\d", payload) is not None


rows = []
for frag in (30, 68, 150, 300, 600):
    body = base.make_message(20000, "Sparrow")
    enc = ur3.Encoder("crypto-psbt", base._head(2, len(body)) + body, frag)
    parts = [enc.part(k) for k in range(1, 4001)]
    hits = sum(is_legacy_ur_fragment(p.upper()) for p in parts)
    chars = len(parts[0].split("/")[2])
    rows.append({"fragment_bytes": enc.fragment_len, "payload_chars": chars, "parts": len(parts),
                 "routed_to_2020_decoder": hits, "share": hits / len(parts),
                 "formula": (29 / 32) ** chars})
    print("fragment %4d B, %4d chars: %4d of %d parts (%.3f%%); (29/32)^chars = %.3f%%"
          % (enc.fragment_len, chars, hits, len(parts), 100 * hits / len(parts), 100 * (29 / 32) ** chars))

# Version 2 parts never route there: Bytewords text always contains b, i, or o? Check, do not assume.
body = base.make_message(20000, "Sparrow")
old = base.Encoder("crypto-psbt", base._head(2, len(body)) + body, 30)
v2_hits = sum(is_legacy_ur_fragment(old.next_part().upper()) for _ in range(4000))
print("version 2 parts routed there: %d of 4000" % v2_hits)
json.dump({"ur3": rows, "version2_routed_of_4000": v2_hits},
          open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "sparrow_router_ur3.json"), "w"),
          indent=1)
