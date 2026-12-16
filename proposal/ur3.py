"""
ur3.py: reference implementation of version 3 multi-part URs (proposal).

A UR3 part is

    ur:<type>/r<partNum>-<seqLen>/<payload>

where payload is Base32 (RFC 4648 alphabet, no padding) of the part's CBOR followed
by the CRC-32 of that CBOR. Part k carries the Reed-Solomon codeword symbol at point
k - 1: parts 1..seqLen (data parts) are the fragments themselves, and later parts
(repair parts) are Cauchy combinations of every fragment. Any seqLen distinct parts
rebuild the message. Single-part URs and version 2 multi-part URs are unchanged and
still use Bytewords.

Builds on ur_repair.py, which supplies Bytewords, CBOR, the MUR fragment chooser and
LT decoder, and the GF(65536) arithmetic. Standard library only.
"""

import re
import ur_repair as base

CODE_ID = 1
MAX_SEQ_LEN = 32768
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


def payload_encode(cbor):
    return base32_encode(cbor + base.crc32(cbor).to_bytes(4, "big"))


def payload_decode(text):
    raw = base32_decode(text)
    if len(raw) < 5:
        raise ValueError("payload too short")
    cbor, check = raw[:-4], raw[-4:]
    if base.crc32(cbor).to_bytes(4, "big") != check:
        raise ValueError("payload checksum mismatch")
    return cbor


# ---------------------------------------------------------------------------
# Points and symbols
# ---------------------------------------------------------------------------

def part_point(part_num, seq_len):
    """Evaluation point of UR3 part part_num (1-based): k - 1 for data parts;
    repair parts continue upward from seq_len and cycle after 65536 - seq_len of them."""
    k = part_num - 1
    if k < seq_len:
        return k
    return seq_len + (k - seq_len) % (65536 - seq_len)


def symbol_length(fragment_len):
    """Bytes of data in every UR3 part: the fragment length rounded up to even."""
    return fragment_len + fragment_len % 2


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------

_SEQ3_RE = re.compile(r"r([0-9]+)-([0-9]+)")


def parse(text):
    """('ur3', type, partNum, seqLen, fields) for a UR3 part; otherwise defers to
    ur_repair.parse_ur for single-part URs and version 2 parts."""
    s = text.lower()
    if not s.startswith("ur:"):
        raise ValueError("UR: bad scheme")
    comps = s[3:].split("/")
    if len(comps) == 3 and comps[1].startswith("r"):
        if not base._TYPE_RE.fullmatch(comps[0]):
            raise ValueError("UR: bad type")
        m = _SEQ3_RE.fullmatch(comps[1])
        if not m:
            raise ValueError("UR3: bad sequence component")
        num, seq_len = int(m.group(1)), int(m.group(2))
        if not (1 <= num <= 0xFFFFFFFF) or not (2 <= seq_len <= MAX_SEQ_LEN):
            raise ValueError("UR3: sequence numbers out of range")
        fields = base.decode_part_cbor(payload_decode(comps[2]))
        if len(fields) != 6 or fields[5] != CODE_ID:
            raise ValueError("UR3: not a part of code 1")
        if fields[0] != num or fields[1] != seq_len:
            raise ValueError("UR3: sequence component disagrees with part")
        return ("ur3", comps[0], num, seq_len, fields)
    return base.parse_ur(text)


# ---------------------------------------------------------------------------
# Encoder
# ---------------------------------------------------------------------------

class Encoder:
    """Emits UR3 parts 1, 2, 3, ... in order. A message that fits in one fragment
    is sent as a single-part UR, exactly as in version 2."""

    def __init__(self, ur_type, message, max_fragment_len, min_fragment_len=10):
        if not base._TYPE_RE.fullmatch(ur_type):
            raise ValueError("bad UR type")
        self.type = ur_type
        self.message = bytes(message)
        self.checksum = base.crc32(self.message)
        self.fragment_len = base.find_nominal_fragment_length(len(message), min_fragment_len, max_fragment_len)
        self.fragments = base.partition(self.message, self.fragment_len)
        self.seq_len = len(self.fragments)
        if self.seq_len > MAX_SEQ_LEN:
            raise ValueError("UR3 streams are limited to 32,768 fragments")
        self.part_num = 0

    def part_data(self, part_num):
        if part_num <= self.seq_len:
            frag = self.fragments[part_num - 1]
            return frag + bytes(symbol_length(self.fragment_len) - self.fragment_len)
        return base.repair_data(self.fragments, part_num - self.seq_len)

    def part_cbor(self, part_num):
        return base.encode_part_cbor([part_num, self.seq_len, len(self.message), self.checksum,
                                      self.part_data(part_num), CODE_ID])

    def part(self, part_num):
        if self.seq_len == 1:
            return "ur:%s/%s" % (self.type, base.bytewords_encode(self.message))
        return "ur:%s/r%d-%d/%s" % (self.type, part_num, self.seq_len, payload_encode(self.part_cbor(part_num)))

    def next_part(self):
        self.part_num += 1
        return self.part(self.part_num)


# ---------------------------------------------------------------------------
# Decoder
# ---------------------------------------------------------------------------

class Decoder(base.Decoder):
    """Reads UR3 parts, version 2 fixed-rate and mixed parts, and single-part URs.
    Parts of the same message may arrive in any order and in either version."""

    def receive_part(self, text):
        if self.result is not None or self.error is not None:
            return False
        try:
            parsed = parse(text)
        except ValueError:
            return False
        if parsed[0] != "ur3":
            return super().receive_part(text)
        _, ur_type, num, seq_len, fields = parsed
        if self.type is not None and ur_type != self.type:
            return False
        message_len, checksum, data = fields[2], fields[3], fields[4]
        if message_len < 1:
            return False
        fragment_len = -(-message_len // seq_len)
        if len(data) != symbol_length(fragment_len):
            return False
        params = (seq_len, message_len, checksum, fragment_len)
        if self.params is None:
            self.params, self.type = params, ur_type
        elif params != self.params:
            return False
        x = part_point(num, seq_len)
        if x < seq_len:
            if fragment_len % 2 and data[-1] != 0:
                return False
            self.queue.append((frozenset([x]), data[:fragment_len]))
        else:
            if x in self.repairs:
                return False
            self._add_repair(x, base.to_symbols(data))
        self._run()
        return True

    def progress(self):
        """Exact progress: (known fragments + repair rows held) / seqLen."""
        if self.params is None:
            return 0.0
        return min(1.0, (len(self.simple) + len(self.repairs)) / self.params[0])
