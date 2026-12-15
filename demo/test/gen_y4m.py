"""Writes a fake-camera video (.y4m) of an animated UR stream, for Chromium's
--use-file-for-fake-video-capture. Usage: python3 gen_y4m.py <ur3|ur2> <out.y4m> [blank_share]"""
import os, random, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))  # the package folder, for ur_repair.py and ur3.py
import segno
import ur_repair as base, ur3

fmt, out = sys.argv[1], sys.argv[2]
blank = float(sys.argv[3]) if len(sys.argv) > 3 else 0.25
W, H, FRAMES_PER_PART = 640, 480, 4
body = base.make_message(2000, "camera test")
msg = base._head(2, len(body)) + body
enc = ur3.Encoder("bytes", msg, 100) if fmt == "ur3" else base.Encoder("bytes", msg, 100)
n = enc.seq_len
rng = random.Random(3)
with open(out, "wb") as f:
    f.write(b"YUV4MPEG2 W%d H%d F30:1 Ip A1:1 C420jpeg\n" % (W, H))
    for k in range(1, 4 * n + 1):
        y = bytearray([235]) * (W * H)
        if rng.random() >= blank:
            text = (enc.part(k) if fmt == "ur3" else enc.data_or_mixed_part(k)).upper()
            q = segno.make(text, error="l", mode="alphanumeric", boost_error=False, micro=False)
            rows = list(q.matrix_iter(scale=1, border=4))
            m = min(W, H) * 9 // 10 // len(rows)
            ox, oy = (W - m * len(rows)) // 2, (H - m * len(rows)) // 2
            for r, row in enumerate(rows):
                for c, dark in enumerate(row):
                    if dark:
                        for yy in range(oy + r * m, oy + r * m + m):
                            y[yy * W + ox + c * m: yy * W + ox + c * m + m] = b"\x10" * m
        frame = bytes(y) + bytes([128]) * (W * H // 2)
        for _ in range(FRAMES_PER_PART):
            f.write(b"FRAME\n" + frame)
print(fmt, "seqLen", n, "parts", 4 * n, "file", out)
