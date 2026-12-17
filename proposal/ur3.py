"""
ur3.py: reference implementation of version 3 multi-part URs (proposal).

A UR3 part is

    ur:<type>/r/<payload>

where payload is Base32 (RFC 4648 alphabet, no padding) of a 5-byte header (part number,
part count, stream ID), the part's data, and a CRC-32 of those bytes. The message is
first framed: its length and CRC-32 are put in front of it, so they are protected by the
code like the message itself and need not be repeated in every frame. The framed message
is cut into fragments of even length. Part k carries the Reed-Solomon codeword symbol at
point k - 1: parts 1..seqLen (data parts) are the fragments themselves, and later parts
(repair parts) are Cauchy combinations of every fragment. Any seqLen distinct parts
rebuild the message. Single-part URs and version 2 multi-part URs are unchanged and
still use Bytewords.

Builds on ur_repair.py, which supplies Bytewords, the version 2 parts and LT decoder,
and the GF(65536) arithmetic. Standard library only.
"""

import ur_repair as base

CODE_LETTER = "r"          # the seq component of a part of code 1 (Cauchy Reed-Solomon over GF(65536))
MAX_SEQ_LEN = 32768
MAX_PART_NUM = 65535
HEADER_LEN = 5             # partNum (2 bytes), seqLen (2), streamID (1)
PREFIX_LEN = 8             # messageLen (4 bytes), checksum (4), in front of the message
B32 = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567"
_B32_INDEX = {c: i for i, c in enumerate(B32)}


# ---------------------------------------------------------------------------
# Base32 text with a CRC-32, for UR3 parts
# ---------------------------------------------------------------------------

def base32_encode(data):
    """RFC 4648 Base32 without padding, lower case (the canonical UR form)."""
    out, buf, bits = [], 0, 0
    for b in data:
        buf = (buf << 8) | b
        bits += 8
        while bits >= 5:
            bits -= 5
            out.append(B32[(buf >> bits) & 31])
        buf &= (1 << bits) - 1
    if bits:
        out.append(B32[(buf << (5 - bits)) & 31])
    return "".join(out).lower()


def base32_decode(text):
    """Inverse of base32_encode. Case-insensitive; rejects non-canonical input."""
    t = text.upper()
    if len(t) % 8 in (1, 3, 6):
        raise ValueError("Base32: impossible length")
    out, buf, bits = bytearray(), 0, 0
    for ch in t:
        v = _B32_INDEX.get(ch)
        if v is None:
            raise ValueError("Base32: character outside the alphabet")
        buf = (buf << 5) | v
        bits += 5
        if bits >= 8:
            bits -= 8
            out.append((buf >> bits) & 0xFF)
        buf &= (1 << bits) - 1
    if buf:
        raise ValueError("Base32: nonzero trailing bits")
    return bytes(out)


def payload_encode(body):
    """Base32 of the part's bytes followed by their CRC-32, big-endian."""
    return base32_encode(body + base.crc32(body).to_bytes(4, "big"))


def payload_decode(text):
    raw = base32_decode(text)
    if len(raw) < HEADER_LEN + 2 + 4:
        raise ValueError("payload too short")
    body, check = raw[:-4], raw[-4:]
    if base.crc32(body).to_bytes(4, "big") != check:
        raise ValueError("payload checksum mismatch")
    return body


# ---------------------------------------------------------------------------
# Framing, fragments, and points
# ---------------------------------------------------------------------------

def frame_message(message):
    """The framed message: messageLen and the message's CRC-32 (4 bytes each, big-endian), then the message."""
    return len(message).to_bytes(4, "big") + base.crc32(message).to_bytes(4, "big") + bytes(message)


def stream_id(checksum):
    """The stream ID: the first byte of the message's CRC-32."""
    return checksum >> 24


def fragment_length(framed_len, max_fragment_len):
    """The fewest fragments of at most max_fragment_len bytes (rounded down to even), with the framed
    message shared evenly among them and the length rounded up to even."""
    hi = max(2, max_fragment_len - max_fragment_len % 2)
    count = -(-framed_len // hi)
    f = -(-framed_len // count)
    return f + f % 2


def part_point(part_num, seq_len):
    """Evaluation point of UR3 part part_num (1 to 65535): part_num - 1. Data parts
    1..seq_len have the fragment points 0..seq_len - 1; repair parts have the points above."""
    return part_num - 1


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------

def parse(text):
    """('ur3', type, partNum, seqLen, streamID, data) for a UR3 part; otherwise defers to
    ur_repair.parse_ur for single-part URs and version 2 parts."""
    s = text.lower()
    if not s.startswith("ur:"):
        raise ValueError("UR: bad scheme")
    comps = s[3:].split("/")
    if len(comps) == 3 and comps[1] == CODE_LETTER:
        if not base._TYPE_RE.fullmatch(comps[0]):
            raise ValueError("UR: bad type")
        body = payload_decode(comps[2])
        num = int.from_bytes(body[0:2], "big")
        seq_len = int.from_bytes(body[2:4], "big")
        sid, data = body[4], body[HEADER_LEN:]
        if not (1 <= num <= MAX_PART_NUM) or not (2 <= seq_len <= MAX_SEQ_LEN):
            raise ValueError("UR3: part number or part count out of range")
        if len(data) % 2:
            raise ValueError("UR3: odd data length")
        return ("ur3", comps[0], num, seq_len, sid, data)
    return base.parse_ur(text)


# ---------------------------------------------------------------------------
# Encoder
# ---------------------------------------------------------------------------

class Encoder:
    """Emits UR3 parts 1, 2, 3, ... in order. A message that fits in one fragment
    is sent as a single-part UR, exactly as in version 2."""

    def __init__(self, ur_type, message, max_fragment_len, min_fragment_len=None):
        """min_fragment_len is accepted for symmetry with version 2 and not used."""
        if not base._TYPE_RE.fullmatch(ur_type):
            raise ValueError("bad UR type")
        self.type = ur_type
        self.message = bytes(message)
        self.checksum = base.crc32(self.message)
        self.part_num = 0
        if len(self.message) <= max_fragment_len:           # single-part UR, as in version 2
            self.seq_len, self.fragment_len, self.fragments = 1, len(self.message), [self.message]
            return
        framed = frame_message(self.message)
        self.fragment_len = fragment_length(len(framed), max_fragment_len)
        self.fragments = base.partition(framed, self.fragment_len)
        self.seq_len = len(self.fragments)
        if self.seq_len > MAX_SEQ_LEN:
            raise ValueError("UR3 streams are limited to 32,768 fragments")
        self.stream_id = stream_id(self.checksum)

    def part_data(self, part_num):
        if part_num <= self.seq_len:
            return self.fragments[part_num - 1]
        return base.repair_data(self.fragments, part_num - self.seq_len)

    def part_bytes(self, part_num):
        """The part's header and data, before the CRC-32 and Base32."""
        if not 1 <= part_num <= MAX_PART_NUM:
            raise ValueError("part number out of range")
        return (part_num.to_bytes(2, "big") + self.seq_len.to_bytes(2, "big") + bytes([self.stream_id])
                + self.part_data(part_num))

    def part(self, part_num):
        if self.seq_len == 1:
            return "ur:%s/%s" % (self.type, base.bytewords_encode(self.message))
        return "ur:%s/%s/%s" % (self.type, CODE_LETTER, payload_encode(self.part_bytes(part_num)))

    def next_part(self):
        """Parts 1, 2, 3, ...; after part 65535 the repair parts start again at seqLen + 1."""
        self.part_num = self.part_num + 1 if self.part_num < MAX_PART_NUM else self.seq_len + 1
        return self.part(self.part_num)


# ---------------------------------------------------------------------------
# Decoder
# ---------------------------------------------------------------------------

class Decoder(base.Decoder):
    """Reads one UR3 stream, one version 2 stream, or a single-part UR. The first part
    accepted decides which; parts of the other kind are then ignored."""

    def __init__(self):
        super().__init__()
        self.mode = None                  # None, "v2", or "ur3"

    def receive_part(self, text):
        if self.result is not None or self.error is not None:
            return False
        try:
            parsed = parse(text)
        except ValueError:
            return False
        if parsed[0] != "ur3":
            if self.mode == "ur3":
                return False
            ok = super().receive_part(text)
            if ok and self.params is not None:
                self.mode = "v2"
            return ok
        if self.mode == "v2":
            return False
        _, ur_type, num, seq_len, sid, data = parsed
        if self.type is not None and ur_type != self.type:
            return False
        params = (seq_len, None, sid, len(data))        # messageLen and checksum come with the message
        if self.params is None:
            self.params, self.type, self.mode = params, ur_type, "ur3"
        elif params != self.params:
            return False
        x = part_point(num, seq_len)
        if x < seq_len:
            self.queue.append((frozenset([x]), data))
        else:
            if x in self.repairs:
                return False
            self._add_repair(x, base.to_symbols(data))
        self._run()
        return True

    def _finish(self):
        if self.mode != "ur3":
            return super()._finish()
        seq_len, _, sid, _ = self.params
        framed = b"".join(self.simple[i] for i in range(seq_len))
        message_len = int.from_bytes(framed[0:4], "big")
        checksum = int.from_bytes(framed[4:8], "big")
        end = PREFIX_LEN + message_len
        frag = len(self.simple[0])
        if not (seq_len - 1) * frag < end <= seq_len * frag or any(framed[end:]):
            self.error = "message length does not fit the parts"
        elif stream_id(checksum) != sid:
            self.error = "stream ID does not match the message checksum"
        elif base.crc32(framed[PREFIX_LEN:end]) != checksum:
            self.error = "checksum mismatch"
        else:
            self.result = framed[PREFIX_LEN:end]

    def progress(self):
        """Exact progress: (known fragments + repair rows held) / seqLen."""
        if self.params is None:
            return 0.0
        return min(1.0, (len(self.simple) + len(self.repairs)) / self.params[0])
