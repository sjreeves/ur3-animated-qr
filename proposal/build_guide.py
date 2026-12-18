"""Fills guide-template.md with code extracts from ur3.py and ur_repair.py and values
from the JSON results, writing bcr-2026-xxx-ur3-multipart.md.
Run after make_vectors.py, make_vectors_ur3.py, reception_sim.py, frame_rate_sim.py, capacity.py,
capture_sim.py, and capture_analysis.py."""
import inspect
import json
import re
import textwrap

import ur_repair as u
import ur3

src = open("ur_repair.py").read()
V2 = json.load(open("test-vectors.json"))       # GF vectors, unchanged from drafts 1 and 2
V = json.load(open("test-vectors-ur3.json"))
R = json.load(open("reception.json"))
F = json.load(open("frame_rate.json"))
CS, CA = json.load(open("capture_sim.json")), json.load(open("capture_analysis.json"))
C = json.load(open("capacity.json"))


def extract(name):
    if name == "gf_tables":
        a = src.index("GF_POLY = ")
        b = src.index("def gf_mul")
        keep = [l for l in src[a:b].rstrip().split("\n") if not l.startswith(("MAX_REPAIR_SEQ_LEN", "CODE_ID"))]
        return "\n".join(keep)
    obj = u
    parts = name.split(".")
    if parts[0] == "ur3":
        obj, parts = ur3, parts[1:]
    for part in parts:
        obj = getattr(obj, part)
    return textwrap.dedent(inspect.getsource(obj)).rstrip()


def reception_table():
    rows = ["| How frames are read | Parts | Loop of fixed-rate parts (or BBQr) | Version 2 LT stream | UR3 stream |",
            "|---|---:|---:|---:|---:|"]
    for x in R:
        f = lambda k: "%.2f (%.2f)" % tuple(x[k])
        rows.append("| %s | %s | %s | %s | %s |" % (x["model"], format(x["N"], ","), f("loop"), f("lt"), f("repair")))
    return "\n".join(rows)


def capture_tables():
    names = [("repair", "UR3"), ("lt", "Version 2 LT stream"), ("bbqr", "BBQr"), ("loop", "Loop of version 2 parts")]
    cams = [("30fps", "30 fps camera (blur 15 ms, looks every 39 ms)"), ("15fps", "15 fps camera (blur 15 ms, looks every 67 ms)")]
    rows = ["| Format | " + " | ".join(c for _, c in cams) + " |", "|---|" + "---:|" * len(cams)]
    for k, n in names:
        rows.append("| %s | " % n + " | ".join("%.1f s at %d ms" % (CA["best"][c][k]["seconds"], CA["best"][c][k]["period_ms"]) for c, _ in cams) + " |")
    best = "\n".join(rows)
    rows = ["| Format | Safe period | Worst case against that camera's best | At 67 ms | At 100 ms | At 200 ms |", "|---|---:|---:|---:|---:|---:|"]
    f = lambda v: "never finishes" if v is None else "%.1f×" % v
    for k, n in names:
        a = CA["safe"][k]
        rows.append("| %s | %d ms | %.1f× | %s | %s | %s |" % (n, a["period_ms"], a["worst_ratio"], f(a["worst_ratio_at"]["67"]), f(a["worst_ratio_at"]["100"]), f(a["worst_ratio_at"]["200"])))
    safe = "\n".join(rows)
    NM = dict(names)
    rows = ["| Session | Format | Display period | Parts | Measured | Simulated |", "|---|---|---:|---:|---:|---:|"]
    sim = lambda v: "over 10 minutes" if v is None else "%.2f s" % v
    for r in CS["check"]:
        rows.append("| %s (blur %g ms, looks every %g ms) | %s | %d ms | %d | %.2f s | %s |" % (r["session"], r["tau"], r["S"], NM[r["format"]], r["period_ms"], r["parts"], r["measured_s"], sim(r["simulated_s"])))
    check = "\n".join(rows)
    rows = ["| Format | 30 fps camera | 15 fps camera |", "|---|---:|---:|"]
    for k, n in names:
        cell = []
        for cam in ("Dec 17, 30 fps", "Dec 17, 15 fps"):
            rs = [r for r in CS["check"] if r["session"] == cam and r["format"] == k]
            b = min(rs, key=lambda r: r["measured_s"])
            cell.append("%.2f s at %d ms" % (b["measured_s"], b["period_ms"]))
        rows.append("| %s | %s |" % (n, " | ".join(cell)))
    measured = "\n".join(rows)
    return best, safe, check, measured


def frame_rate_table():
    rows = ["| Parts | Display speed | Loop of fixed-rate parts (or BBQr) | Version 2 LT stream | UR3 stream |",
            "|---:|---:|---:|---:|---:|"]
    for x in F:
        f = lambda k: "%.2f (%.2f)" % tuple(x[k])
        rows.append("| %s | %.1fx | %s | %s | %s |" % (format(x["N"], ","), x["speed"], f("loop"), f("lt"), f("repair")))
    return "\n".join(rows)


def capacity_table():
    rows = ["| QR version | Error correction | Byte mode, for reference (bytes) | Version 2 fragment, Bytewords (bytes) | UR3 fragment, Base32 (bytes) | Gain | BBQr part, Base32 (bytes) | Parts for 20 KB, version 2 / UR3 / BBQr |",
            "|---:|:---:|---:|---:|---:|---:|---:|---:|"]
    for x in C:
        rows.append("| %d | %s | %s | %s | %s | %+.0f%% | %s | %s / %s / %s |" % (
            x["version"], x["error"], format(x["byte_mode_bytes"], ","), format(x["v2_fragment"], ","),
            format(x["ur3_fragment"], ","), 100 * (x["gain"] - 1), format(x["bbqr_fragment"], ","),
            format(x["frames_20kb"]["v2"], ","), format(x["frames_20kb"]["ur3"], ","), format(x["frames_20kb"]["bbqr"], ",")))
    return "\n".join(rows)


def combined_text():
    row = next(x for x in C if x["version"] == 10 and x["error"] == "L")
    out = []
    for model in ("90% read", "70% read"):
        r = next(x for x in R if x["model"] == model and x["N"] == 100)
        v2 = row["frames_20kb"]["v2"] * r["lt"][0]
        v3 = row["frames_20kb"]["ur3"] * r["repair"][0]
        out.append((model.split()[0], v2, v3, 1 - v3 / v2))
    a, b = out
    return ("For a 20 KB message in version 10 QR codes at level L, read from the start, and using the "
            "100-part means above: at a %s read rate a version 2 LT stream needs about %d frames and a UR3 "
            "stream about %d, %.0f%% fewer; at %s, about %d against %d, %.0f%% fewer."
            % (a[0], round(a[1]), round(a[2]), 100 * a[3], b[0], round(b[1]), round(b[2]), 100 * b[3]))


def h(n):
    return "0x%04X" % n


def vectors(which):
    if which == "gf":
        g = V2["gf"]
        return "```python\n" + "\n".join([
            "assert GF_EXP[15] == %s" % h(g["exp_15"]),
            "assert GF_EXP[16] == %s  # x^16 reduced by the polynomial" % h(g["exp_16"]),
            "assert gf_mul(0x1234, 0x5678) == %s" % h(g["mul_1234_5678"]),
            "assert gf_inv(0x0002) == %s" % h(g["inv_0002"]),
            "assert gf_inv(0x1234) == %s" % h(g["inv_1234"]),
            "assert cauchy(9, 0) == %s" % h(g["cauchy_9_0"]),
            "assert cauchy(9, 1) == %s" % h(g["cauchy_9_1"]),
            "assert cauchy(9, 8) == %s" % h(g["cauchy_9_8"]),
        ]) + "\n```"
    if which == "base32":
        lines = ['assert base32_encode(bytes.fromhex("%s")) == "%s"' % (raw, text) for raw, text in V["base32"]]
        lines += ['assert base32_decode("MZXW6YTBOI") == b"foobar"   # either case',
                  'for bad in ["MZXW6Y", "MZ", "MY1"]:   # impossible length, nonzero trailing bits, bad character',
                  "    try:",
                  "        base32_decode(bad)",
                  "        raise AssertionError(bad)",
                  "    except ValueError:",
                  "        pass"]
        return "```python\n" + "\n".join(lines) + "\n```"
    if which == "small":
        s = V["small"]
        stream = ",\n".join('    "%s"' % x for x in s["stream_first_12"])
        dec = ",\n".join('    "%s"' % x for x in s["decode_from"])
        return "\n".join([
            "```python",
            "message = bytes([0x59, 0x01, 0x00]) + make_message(256)",
            'assert hashlib.sha256(message).hexdigest() == "%s"' % s["message_cbor_sha256"],
            'encoder = Encoder("bytes", message, 30)',
            "assert (encoder.seq_len, encoder.fragment_len, encoder.checksum, encoder.stream_id) == (%d, %d, %d, %d)"
            % (s["seqLen"], s["fragmentLen"], s["checksum"], s["streamID"]),
            "",
            "# The framed message begins with messageLen and the checksum.",
            'assert frame_message(message)[:8].hex() == "%s"' % s["prefix_hex"],
            "",
            "# Part bytes before the CRC-32: partNum, seqLen, streamID, then the data.",
            'assert encoder.part_bytes(1).hex() == "%s"' % s["part_1_bytes_hex"],
            'assert encoder.part_bytes(10).hex() == "%s"' % s["part_10_bytes_hex"],
            "assert encoder.part_data(10) == repair_data(encoder.fragments, 1)",
            "",
            "# The first 12 frames of the stream: nine data parts, then three repair parts.",
            "assert [encoder.next_part() for _ in range(12)] == [",
            stream,
            "]",
            "",
            "# Data parts 1, 3, 5, 7, and 9 plus repair parts 10 to 13 rebuild the message.",
            "decoder = Decoder()",
            "for part in [",
            dec,
            "]:",
            "    decoder.receive_part(part)",
            "assert decoder.result == message",
            "```"])
    if which == "large":
        l = V["large"]
        return "\n".join([
            "```python",
            "message = bytes([0x59, 0x27, 0x10]) + make_message(10000)",
            'encoder = Encoder("bytes", message, 30)',
            "n = encoder.seq_len",
            "assert (n, encoder.fragment_len, encoder.checksum) == (%d, %d, %d)" % (l["seqLen"], l["fragmentLen"], l["checksum"]),
            'assert encoder.part(1) == "%s"' % l["part_1"],
            'assert encoder.part(n + 1) == "%s"' % l["part_N_plus_1"],
            'assert encoder.part(n + 400) == "%s"' % l["part_N_plus_400"],
            'assert hashlib.sha256(b"".join(encoder.part_bytes(k) for k in range(1, n + 401))).hexdigest() == "%s"'
            % l["sha256_of_bytes_parts_1_to_N_plus_400"],
            "",
            "# With every seventh data part missed, exactly that many repair parts finish the message.",
            "decoder = Decoder()",
            "missed = k = 0",
            "while decoder.result is None:",
            "    k += 1",
            "    if k <= n and k % 7 == 0:",
            "        missed += 1",
            "    else:",
            "        decoder.receive_part(encoder.part(k))",
            "assert decoder.result == message and k - n == missed == %d" % l["decode_every_7th_missing"]["missing"],
            "```"])
    raise KeyError(which)


t = open("guide-template.md").read()
t = re.sub(r"\{\{src:([\w.]+)\}\}", lambda m: extract(m.group(1)), t)
t = t.replace("{{table:reception}}", reception_table())
t = t.replace("{{table:frame_rate}}", frame_rate_table())
_b, _s, _c, _m = capture_tables()
t = t.replace("{{table:capture_best}}", _b).replace("{{table:capture_safe}}", _s).replace("{{table:capture_check}}", _c).replace("{{table:capture_measured}}", _m)
t = t.replace("{{table:capacity}}", capacity_table())
t = t.replace("{{text:combined}}", combined_text())
t = re.sub(r"\{\{vectors:(\w+)\}\}", lambda m: vectors(m.group(1)), t)
assert "{{" not in t
open("bcr-2026-xxx-ur3-multipart.md", "w").write(t)
print(len(t.splitlines()), "lines")
print(combined_text())
