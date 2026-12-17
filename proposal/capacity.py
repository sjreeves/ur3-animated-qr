"""
capacity.py: largest fragment that fits in one QR code, version 2 (Bytewords) against UR3 (Base32),
with BBQr (Coinkite's format, Base32 encoding) for comparison.

For each QR version and error-correction level, finds by search the largest fragment length whose
whole part text, upper case, fits in one QR symbol in alphanumeric mode, as encoded by the segno
library (pip install segno). The part headers are realistic for a large message: type psbt (the
name Blockchain Commons' registry recommends writing; the older crypto-psbt is 7 characters longer),
part number 1,234 (version 2) or 2,007 (UR3), seqLen 2,000, message length 60,000. A UR3 part's
header has fixed-width fields, so its size does not depend on these numbers. A BBQr part has an 8-character header
(B$, encoding, file type, two base-36 digits each for the part count and index) and, except for the
last part, a whole number of 5-byte Base32 groups; BBQr stops at 1,295 parts.

Writes capacity.json. Run: python3 capacity.py
"""

import base64
import json

import segno
from segno import DataOverflowError

import ur_repair as base
import ur3

SEQ_NUM, SEQ_LEN, MSG_LEN, CHECKSUM = 1234, 2000, 60000, 0xDEADBEEF


def v2_text(frag_len):
    cbor = base.encode_part_cbor([SEQ_NUM, SEQ_LEN, MSG_LEN, CHECKSUM, bytes(frag_len)])
    return ("ur:psbt/%d-%d/%s" % (SEQ_NUM, SEQ_LEN, base.bytewords_encode(cbor))).upper()


def v3_text(frag_len):
    """UR3 fragments have even length, so an odd frag_len is never used; it is measured as the next even length."""
    data = bytes(frag_len + frag_len % 2)
    body = (SEQ_LEN + 7).to_bytes(2, "big") + SEQ_LEN.to_bytes(2, "big") + bytes([CHECKSUM >> 24]) + data
    return ("ur:psbt/r/%s" % ur3.payload_encode(body)).upper()


def bbqr_text(frag_len):
    return "B$2P1J0Z" + base64.b32encode(bytes(frag_len)).decode().rstrip("=")


def fits(text, version, error):
    try:
        segno.make(text, version=version, error=error, mode="alphanumeric", boost_error=False, micro=False)
        return True
    except DataOverflowError:
        return False


def byte_mode_capacity(version, error):
    lo, hi = 0, 4000
    while lo < hi:
        mid = (lo + hi + 1) // 2
        try:
            segno.make(b"\xff" * mid, version=version, error=error, mode="byte", boost_error=False, micro=False)
            lo = mid
        except DataOverflowError:
            hi = mid - 1
    return lo


def largest(make_text, version, error):
    lo, hi = 0, 3000
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if fits(make_text(mid), version, error):
            lo = mid
        else:
            hi = mid - 1
    return lo


def frames(message_len, frag_len):
    return -(-message_len // frag_len)


rows = []
for version in (6, 10, 15, 20, 25):
    for error in ("L", "M"):
        v2 = largest(v2_text, version, error)
        v3 = largest(v3_text, version, error)
        bq = largest(bbqr_text, version, error) // 5 * 5
        rows.append({
            "version": version, "error": error,
            "byte_mode_bytes": byte_mode_capacity(version, error),
            "v2_fragment": v2, "ur3_fragment": v3, "gain": v3 / v2 if v2 else None, "bbqr_fragment": bq,
            "frames_20kb": {"v2": frames(20000, v2), "ur3": frames(20000 + ur3.PREFIX_LEN, v3), "bbqr": frames(20000, bq)},
            "frames_70kb": {"v2": frames(70000, v2), "ur3": frames(70000 + ur3.PREFIX_LEN, v3), "bbqr": frames(70000, bq)},
        })
        print("V%-2d-%s  byte mode %4d B | fragment: Bytewords %4d B, Base32 %4d B (+%.0f%%), BBQr %4d B | 20 KB: %4d vs %4d frames, BBQr %4d"
              % (version, error, rows[-1]["byte_mode_bytes"], v2, v3, 100 * (v3 / v2 - 1), bq,
                 frames(20000, v2), frames(20000 + ur3.PREFIX_LEN, v3), frames(20000, bq)))

json.dump(rows, open("capacity.json", "w"), indent=1)
