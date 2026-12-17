"""Tests for ur3.py. Run: python3 test_ur3.py"""

import itertools
import random
import re

import ur_repair as base
import ur3

CBOR_BYTES_HEAD = lambda n: base._head(2, n)


def message(n, seed="Wolf"):
    """A CBOR byte string of n random bytes, as in the MUR test vectors."""
    body = base.make_message(n, seed)
    return CBOR_BYTES_HEAD(len(body)) + body


def decode_all(parts):
    d = ur3.Decoder()
    used = 0
    for p in parts:
        d.receive_part(p)
        used += 1
        if d.is_complete():
            break
    return d, used


def test_base32_rfc4648():
    vectors = [(b"", ""), (b"f", "MY"), (b"fo", "MZXQ"), (b"foo", "MZXW6"), (b"foob", "MZXW6YQ"),
               (b"fooba", "MZXW6YTB"), (b"foobar", "MZXW6YTBOI")]
    for raw, text in vectors:
        assert ur3.base32_encode(raw) == text.lower()
        assert ur3.base32_decode(text) == raw
        assert ur3.base32_decode(text.lower()) == raw


def test_base32_rejects_noncanonical():
    for bad in ["M", "MZX", "MZXW6Y", "MZ", "MZXR", "MY1", "MY0", "MY8", "MY=", "MY "]:
        try:
            ur3.base32_decode(bad)
        except ValueError:
            continue
        raise AssertionError("accepted " + bad)


def test_base32_round_trip():
    rng = random.Random(1)
    for n in range(0, 200):
        raw = bytes(rng.randrange(256) for _ in range(n))
        assert ur3.base32_decode(ur3.base32_encode(raw)) == raw


def test_payload_checksum():
    text = ur3.payload_encode(bytes([0, 1, 0, 9, 0x2a]) + bytes(30))
    raw = bytearray(ur3.base32_decode(text))
    raw[2] ^= 1
    try:
        ur3.payload_decode(ur3.base32_encode(bytes(raw)))
    except ValueError:
        return
    raise AssertionError("checksum not checked")


def test_single_part_unchanged():
    msg = message(40)
    enc = ur3.Encoder("bytes", msg, 1000)
    assert enc.seq_len == 1
    assert enc.next_part() == "ur:bytes/" + base.bytewords_encode(msg)     # the version 2 single-part form
    d, _ = decode_all([enc.part(1)])
    assert d.result == msg


def test_part_shape_and_qr_alphanumeric():
    enc = ur3.Encoder("psbt", message(500), 60)
    assert enc.fragment_len % 2 == 0
    for k in (1, enc.seq_len, enc.seq_len + 1, 5 * enc.seq_len):
        p = enc.part(k)
        assert re.fullmatch(r"ur:psbt/r/[a-z2-7]+", p), p
        assert re.fullmatch(r"[0-9A-Z $%*+\-./:]+", p.upper())   # QR alphanumeric character set
        body = ur3.payload_decode(p.split("/")[2])
        assert int.from_bytes(body[0:2], "big") == k and int.from_bytes(body[2:4], "big") == enc.seq_len
        assert body[4] == enc.checksum >> 24 and len(body) == 5 + enc.fragment_len
        d = ur3.Decoder()
        assert d.receive_part(p.upper())                          # case-insensitive


def test_framing():
    msg = message(500)
    enc = ur3.Encoder("bytes", msg, 60)
    framed = b"".join(enc.fragments)
    assert framed[:4] == len(msg).to_bytes(4, "big") and framed[4:8] == enc.checksum.to_bytes(4, "big")
    assert framed[8:8 + len(msg)] == msg and not any(framed[8 + len(msg):])
    assert len(framed) == enc.seq_len * enc.fragment_len


def test_any_seq_len_parts_decode():
    """Exhaustive for small seqLen: every set of seqLen distinct parts among 1..3*seqLen decodes."""
    for msg_len, frag in [(30, 10), (31, 10), (45, 10), (59, 12)]:
        msg = message(msg_len - 2)
        enc = ur3.Encoder("bytes", msg, frag, min_fragment_len=frag)
        n = enc.seq_len
        parts = [enc.part(k) for k in range(1, 3 * n + 1)]
        for subset in itertools.combinations(range(3 * n), n):
            d, used = decode_all([parts[i] for i in subset])
            assert d.result == msg and used == n, (msg_len, frag, subset)


def test_losses_complete_after_seq_len_parts():
    rng = random.Random(7)
    for trial in range(60):
        msg = message(rng.randrange(200, 3000), seed="t%d" % trial)
        enc = ur3.Encoder("bytes", msg, rng.choice([31, 64, 101, 200]))
        n = enc.seq_len
        start = rng.randrange(1, 3 * n)                    # reader arrives mid-stream
        loss = rng.choice([0.0, 0.1, 0.3, 0.6])
        d = ur3.Decoder()
        k, received = start, 0
        while not d.is_complete():
            if rng.random() >= loss:
                assert d.receive_part(enc.part(k))
                received += 1
            k += 1
        assert d.result == msg and received == n, (trial, received, n)


def test_part_number_wraps():
    enc = ur3.Encoder("bytes", message(28), 10)
    n = enc.seq_len
    enc.part_num = 65534
    assert enc.next_part() == enc.part(65535)
    assert enc.next_part() == enc.part(n + 1)               # after 65535, the repair parts start again
    try:
        enc.part(65536)
    except ValueError:
        pass
    else:
        raise AssertionError("part 65536 encoded")
    d = ur3.Decoder()
    assert d.receive_part(enc.part(n + 1))
    assert not d.receive_part(enc.part(n + 1))              # same row, ignored


def test_reads_version_2_streams():
    msg = message(900)
    old = base.Encoder("bytes", msg, 100)
    d = ur3.Decoder()
    for i in range(20 * old.seq_len):
        p = old.next_part()
        if i % 3 == 0:
            continue
        d.receive_part(p)
        if d.is_complete():
            break
    assert d.result == msg


def test_one_stream_kind_per_decoder():
    msg = message(900)
    new, old = ur3.Encoder("bytes", msg, 100), base.Encoder("bytes", msg, 100)
    d = ur3.Decoder()
    assert d.receive_part(new.part(1)) and not d.receive_part(old.data_or_mixed_part(1))
    d = ur3.Decoder()
    assert d.receive_part(old.data_or_mixed_part(1)) and not d.receive_part(new.part(1))


def test_rejects():
    msg = message(500)
    enc = ur3.Encoder("bytes", msg, 60)
    n = enc.seq_len
    good = enc.part(n + 2)
    body = enc.part_bytes(n + 2)
    def with_header(num, seq):
        return "ur:bytes/r/" + ur3.payload_encode(num.to_bytes(2, "big") + seq.to_bytes(2, "big") + body[4:])
    bad = [
        with_header(0, n),                                          # part number 0
        with_header(n + 2, 1),                                      # seqLen 1
        with_header(n + 2, 32769),                                  # seqLen above the limit
        "ur:bytes/r/" + ur3.payload_encode(body + b"\x00"),          # odd data length
        "ur:bytes/r%d-%d/%s" % (n + 2, n, good.split("/")[2]),      # old-style seq component
        "ur:bytes/s/" + good.split("/")[2],                         # another code letter
        good[:-1],                                                   # truncated payload
        good[:-1] + ("a" if good[-1] != "a" else "b"),              # changed last character
        "ur:bytes/r/" + base.bytewords_encode(body),                 # Bytewords payload
    ]
    for p in bad:
        d = ur3.Decoder()
        assert not d.receive_part(p), p
    # A part of another type, part count, fragment length, or stream ID is ignored once the decoder has locked.
    d = ur3.Decoder()
    assert d.receive_part(good)
    assert not d.receive_part(ur3.Encoder("psbt", msg, 60).part(1))
    assert not d.receive_part(ur3.Encoder("bytes", message(900), 60).part(1))
    assert not d.receive_part(ur3.Encoder("bytes", msg, 40).part(1))
    other = ur3.Encoder("bytes", message(500, seed="other"), 60)
    assert other.seq_len == n and other.stream_id != enc.stream_id
    assert not d.receive_part(other.part(1))


def test_stream_id_collision_caught_at_end():
    """Two messages whose parts look alike (same part count, length, and stream ID) end in an error, not a wrong result."""
    msg, k = message(500), 0
    enc = ur3.Encoder("bytes", msg, 60)
    while True:
        other = ur3.Encoder("bytes", message(500, seed="c%d" % k), 60)
        if other.stream_id == enc.stream_id:
            break
        k += 1
    n = enc.seq_len
    d = ur3.Decoder()
    for j in range(1, n + 1):
        d.receive_part((other if j == 2 else enc).part(j))
    assert d.result is None and d.error is not None


def test_seq_len_limit():
    try:
        ur3.Encoder("bytes", message(32769 * 10), 10, min_fragment_len=1)
    except ValueError:
        return
    raise AssertionError("seqLen above 32,768 accepted")


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print("ok", t.__name__)
    print("all %d tests passed" % len(tests))
