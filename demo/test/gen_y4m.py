"""Writes a fake-camera video (.y4m) of an animated UR or BBQr stream, for Chromium's
--use-file-for-fake-video-capture. Usage: python3 gen_y4m.py <ur3|ur2|bbqr|bbqrz> <out.y4m> [miss_share] [blank|tear]
A missed part is a blank frame, or with tear, the top half of that part over the bottom half of the next,
as a rolling-shutter camera sees a frame change.
bbqr is Base32 (encoding 2); bbqrz is zlib then Base32 (encoding Z), both built as BBQr's reference code builds them."""
import base64, os, random, sys, zlib
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "proposal"))  # for ur_repair.py and ur3.py
import segno
import ur_repair as base, ur3

fmt, out = sys.argv[1], sys.argv[2]
blank = float(sys.argv[3]) if len(sys.argv) > 3 else 0.25
tear = len(sys.argv) > 4 and sys.argv[4] == "tear"
W, H, FRAMES_PER_PART = 640, 480, 4
body = base.make_message(2000, "camera test")
msg = base._head(2, len(body)) + body
if fmt.startswith("bbqr"):
    data = msg
    if fmt == "bbqrz":
        z = zlib.compressobj(wbits=-10)
        data = z.compress(data) + z.flush()
    b32 = base64.b32encode(data).decode().rstrip("=")
    per = 100 * 8 // 5                                     # 100 bytes per part, a multiple of 5
    chunks = [b32[o:o + per] for o in range(0, len(b32), per)]
    b36 = lambda v: "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"[v // 36] + "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"[v % 36]
    parts = ["B$" + ("Z" if fmt == "bbqrz" else "2") + "B" + b36(len(chunks)) + b36(i) + c for i, c in enumerate(chunks)]
    n = len(parts)
    part_text = lambda k: parts[(k - 1) % n]               # BBQr is shown as a loop
else:
    enc = ur3.Encoder("bytes", msg, 100) if fmt == "ur3" else base.Encoder("bytes", msg, 100)
    n = enc.seq_len
    part_text = lambda k: enc.part(k) if fmt == "ur3" else enc.data_or_mixed_part(k)
rng = random.Random(3)
with open(out, "wb") as f:
    f.write(b"YUV4MPEG2 W%d H%d F30:1 Ip A1:1 C420jpeg\n" % (W, H))
    for k in range(1, 4 * n + 1):
        y = bytearray([235]) * (W * H)
        def draw(kk, y0, y1):
            q = segno.make(part_text(kk).upper(), error="l", mode="alphanumeric", boost_error=False, micro=False)
            rows = list(q.matrix_iter(scale=1, border=4))
            m = min(W, H) * 9 // 10 // len(rows)
            ox, oy = (W - m * len(rows)) // 2, (H - m * len(rows)) // 2
            for r, row in enumerate(rows):
                for c, dark in enumerate(row):
                    if dark:
                        for yy in range(max(y0, oy + r * m), min(y1, oy + r * m + m)):
                            y[yy * W + ox + c * m: yy * W + ox + c * m + m] = b"\x10" * m
        if rng.random() >= blank:
            draw(k, 0, H)
        elif tear:
            draw(k, 0, H // 2)
            draw(k + 1, H // 2, H)
        frame = bytes(y) + bytes([128]) * (W * H // 2)
        for _ in range(FRAMES_PER_PART):
            f.write(b"FRAME\n" + frame)
print(fmt, "seqLen", n, "parts", 4 * n, "file", out)
