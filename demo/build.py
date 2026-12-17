"""Builds ur3-demo.html: template.html with the two QR libraries, the codec, the reference vectors,
and the app inlined, so the page is one file that works offline and from a web host.
Run: python3 build.py"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
VENDOR = os.path.join(HERE, "vendor")
read = lambda p: open(p, encoding="utf-8").read()

v1 = json.load(open(os.path.join(HERE, "test/test-vectors.json")))
v3 = json.load(open(os.path.join(HERE, "test/test-vectors-ur3.json")))
py = json.load(open(os.path.join(HERE, "test/py_streams.json")))
vectors = {
    "gf": v1["gf"],
    "base32": v3["base32"],
    "small": {"stream_first_12": v3["small"]["stream_first_12"], "decode_from": v3["small"]["decode_from"],
              "prefix_hex": v3["small"]["prefix_hex"]},
    "ur2_bcur_first_30": py["ur2_bcur_first_30"],
    "large": {"part_1": v3["large"]["part_1"], "part_N_plus_1": v3["large"]["part_N_plus_1"],
              "part_N_plus_400": v3["large"]["part_N_plus_400"],
              "sha": v3["large"]["sha256_of_bytes_parts_1_to_N_plus_400"]},
}

qrgen = read(os.path.join(VENDOR, "qrcode-generator-1.4.4.js"))
jsqr = read(os.path.join(VENDOR, "jsQR-1.4.0.js"))
jsqr = ("/* jsQR 1.4.0, https://github.com/cozmo/jsQR. Copyright Cosmo Wolfe and Jefff Nelson.\n"
        "   Licensed under the Apache License, Version 2.0 (http://www.apache.org/licenses/LICENSE-2.0).\n"
        "   Distributed on an \"AS IS\" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND. Unmodified. */\n" + jsqr)
for name, src in (("qrcode-generator", qrgen), ("jsQR", jsqr)):
    assert "</script" not in src.lower(), name

page = read(os.path.join(HERE, "template.html"))
for key, src in (("QRGEN", qrgen), ("JSQR", jsqr), ("CODEC", read(os.path.join(HERE, "ur3codec.js"))),
                 ("VECTORS", "self.UR3_VECTORS = " + json.dumps(vectors, separators=(",", ":")) + ";"),
                 ("APP", read(os.path.join(HERE, "app.js")))):
    marker = "/*@" + key + "*/"
    assert page.count(marker) == 1, key
    page = page.replace(marker, src)
out = os.path.join(HERE, "ur3-demo.html")
open(out, "w", encoding="utf-8").write(page)
print(out, len(page.encode()), "bytes")
