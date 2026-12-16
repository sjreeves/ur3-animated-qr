"""
ur_repair.py: reference implementation of Reed-Solomon repair parts for
Multipart UR, as proposed for UR 2.2.0 (BCR-2020-005) and its companion
implementation guide.

It implements the parts of BCR-2020-005 (UR), BCR-2020-012 (Bytewords) and
BCR-2024-001 (MUR) needed to produce and consume all three kinds of part:

  fixed-rate part  ur:<type>/<seqNum>-<seqLen>/<fragment>     seqNum <= seqLen  (UR 2.1, unchanged)
  mixed part       ur:<type>/<seqNum>-<seqLen>/<fragment>     seqNum >  seqLen  (UR 2.1, unchanged)
  repair part      ur:<type>/r<repairNum>-<seqLen>/<fragment>                   (new in 2.2)

Standard library only. Python 3.8 or later.
"""

import hashlib
import re
import zlib
from array import array

# ---------------------------------------------------------------------------
# Bytewords, minimal style (BCR-2020-012)
# ---------------------------------------------------------------------------

_WORDS = (
    "able acid also apex aqua arch atom aunt away axis back bald barn belt beta bias "
    "blue body brag brew bulb buzz calm cash cats chef city claw code cola cook cost "
    "crux curl cusp cyan dark data days deli dice diet door down draw drop drum dull "
    "duty each easy echo edge epic even exam exit eyes fact fair fern figs film fish "
    "fizz flap flew flux foxy free frog fuel fund gala game gear gems gift girl glow "
    "good gray grim guru gush gyro half hang hard hawk heat help high hill holy hope "
    "horn huts iced idea idle inch inky into iris iron item jade jazz join jolt jowl "
    "judo jugs jump junk jury keep keno kept keys kick kiln king kite kiwi knob lamb "
    "lava lazy leaf legs liar limp lion list logo loud love luau luck lung main many "
    "math maze memo menu meow mild mint miss monk nail navy need news next noon note "
    "numb obey oboe omit onyx open oval owls paid part peck play plus poem pool pose "
    "puff puma purr quad quiz race ramp real redo rich road rock roof ruby ruin runs "
    "rust safe saga scar sets silk skew slot soap solo song stub surf swan taco task "
    "taxi tent tied time tiny toil tomb toys trip tuna twin ugly undo unit urge user "
    "vast very veto vial vibe view visa void vows wall wand warm wasp wave waxy webs "
    "what when whiz wolf work yank yawn yell yoga yurt zaps zero zest zinc zone zoom "
).split()
_MINIMAL = [w[0] + w[-1] for w in _WORDS]
_MINIMAL_INDEX = {m: i for i, m in enumerate(_MINIMAL)}


def crc32(data):
    return zlib.crc32(data) & 0xFFFFFFFF


def bytewords_encode(data):
    body = bytes(data) + crc32(data).to_bytes(4, "big")
    return "".join(_MINIMAL[b] for b in body)


def bytewords_decode(text):
    text = text.lower()
    if len(text) % 2 or len(text) < 10:
        raise ValueError("bytewords: bad length")
    try:
        body = bytes(_MINIMAL_INDEX[text[i:i + 2]] for i in range(0, len(text), 2))
    except KeyError:
        raise ValueError("bytewords: unknown word")
    data, check = body[:-4], body[-4:]
    if crc32(data).to_bytes(4, "big") != check:
        raise ValueError("bytewords: checksum mismatch")
    return data


# ---------------------------------------------------------------------------
# Minimal CBOR, enough for part serialization
# ---------------------------------------------------------------------------

def _head(major, n):
    if n < 24:
        return bytes([major << 5 | n])
    for ai, size in ((24, 1), (25, 2), (26, 4), (27, 8)):
        if n < 1 << (8 * size):
            return bytes([major << 5 | ai]) + n.to_bytes(size, "big")
    raise ValueError("CBOR: integer too large")


def _read_head(buf, pos):
    if pos >= len(buf):
        raise ValueError("CBOR: truncated")
    ib = buf[pos]
    major, ai = ib >> 5, ib & 31
    pos += 1
    if ai < 24:
        return major, ai, pos
    size = {24: 1, 25: 2, 26: 4, 27: 8}.get(ai)
    if size is None or pos + size > len(buf):
        raise ValueError("CBOR: unsupported or truncated head")
    value = int.from_bytes(buf[pos:pos + size], "big")
    if value < (24 if size == 1 else 1 << (4 * size)):
        raise ValueError("CBOR: non-minimal integer")
    return major, value, pos + size


def encode_part_cbor(fields):
    """fields: [uint, uint, uint, uint, bytes] or [uint, uint, uint, uint, bytes, uint]."""
    out = bytearray(_head(4, len(fields)))
    for k, f in enumerate(fields):
        out += (_head(2, len(f)) + bytes(f)) if k == 4 else _head(0, f)
    return bytes(out)


def decode_part_cbor(buf):
    major, n, pos = _read_head(buf, 0)
    if major != 4 or n not in (5, 6):
        raise ValueError("CBOR: part must be an array of 5 or 6 elements")
    fields = []
    for k in range(n):
        major, v, pos = _read_head(buf, pos)
        if k == 4:
            if major != 2 or pos + v > len(buf):
                raise ValueError("CBOR: element 4 must be a byte string")
            fields.append(bytes(buf[pos:pos + v]))
            pos += v
        else:
            if major != 0:
                raise ValueError("CBOR: element %d must be an unsigned integer" % k)
            fields.append(v)
    if pos != len(buf):
        raise ValueError("CBOR: trailing bytes")
    return fields


# ---------------------------------------------------------------------------
# MUR consensus stack (BCR-2024-001), unchanged
# ---------------------------------------------------------------------------

_M64 = (1 << 64) - 1


def _rotl(x, k):
    return ((x << k) | (x >> (64 - k))) & _M64


class Xoshiro256:
    def __init__(self, seed):
        d = hashlib.sha256(seed).digest()
        self.s = [int.from_bytes(d[8 * i:8 * i + 8], "big") for i in range(4)]

    def next(self):
        s = self.s
        result = (_rotl((s[1] * 5) & _M64, 7) * 9) & _M64
        t = (s[1] << 17) & _M64
        s[2] ^= s[0]
        s[3] ^= s[1]
        s[1] ^= s[2]
        s[0] ^= s[3]
        s[2] ^= t
        s[3] = _rotl(s[3], 45)
        return result

    def next_double(self):
        return self.next() / 18446744073709551616.0

    def next_int(self, low, high):  # inclusive
        return int(self.next_double() * (high - low + 1)) + low

    def next_data(self, count):
        return bytes(self.next_int(0, 255) for _ in range(count))


def make_message(length, seed="Wolf"):
    return Xoshiro256(seed.encode()).next_data(length)


class _RandomSampler:
    def __init__(self, probs):
        n = len(probs)
        total = sum(probs)
        P = [p * n / total for p in probs]
        S, L = [], []
        for i in range(n - 1, -1, -1):
            (S if P[i] < 1 else L).append(i)
        self.probs = [0.0] * n
        self.aliases = [0] * n
        while S and L:
            a, g = S.pop(), L.pop()
            self.probs[a] = P[a]
            self.aliases[a] = g
            P[g] += P[a] - 1
            (S if P[g] < 1 else L).append(g)
        while L:
            self.probs[L.pop()] = 1.0
        while S:
            self.probs[S.pop()] = 1.0

    def next(self, rng):
        r1, r2 = rng.next_double(), rng.next_double()
        i = int(len(self.probs) * r1)
        return i if r2 < self.probs[i] else self.aliases[i]


_SAMPLERS = {}


def choose_fragments(seq_num, seq_len, checksum):
    """Fragment indexes (0-based) combined in fixed-rate or mixed part seq_num."""
    if seq_num <= seq_len:
        return [seq_num - 1]
    sampler = _SAMPLERS.get(seq_len)
    if sampler is None:
        sampler = _SAMPLERS[seq_len] = _RandomSampler([1 / d for d in range(1, seq_len + 1)])
    rng = Xoshiro256(seq_num.to_bytes(4, "big") + checksum.to_bytes(4, "big"))
    degree = sampler.next(rng) + 1
    remaining = list(range(seq_len))
    chosen = []
    while len(chosen) != degree:
        chosen.append(remaining.pop(rng.next_int(0, len(remaining) - 1)))
    return chosen


def find_nominal_fragment_length(message_len, min_fragment_len, max_fragment_len):
    max_count = message_len // min_fragment_len
    fragment_len = message_len
    for count in range(1, max_count + 1):
        fragment_len = -(-message_len // count)
        if fragment_len <= max_fragment_len:
            break
    return fragment_len


def partition(message, fragment_len):
    padded = message + bytes(-len(message) % fragment_len)
    return [padded[i:i + fragment_len] for i in range(0, len(padded), fragment_len)]


def _xor(a, b):
    return (int.from_bytes(a, "big") ^ int.from_bytes(b, "big")).to_bytes(len(a), "big")


# ---------------------------------------------------------------------------
# New in this proposal: GF(65536) and the Cauchy repair rows
# ---------------------------------------------------------------------------

GF_POLY = 0x1100B        # x^16 + x^12 + x^3 + x + 1, primitive
GF_ORDER = 65535
MAX_REPAIR_SEQ_LEN = 32768
CODE_ID = 1

GF_EXP = array("H", bytes(2 * 2 * GF_ORDER))
GF_LOG = array("H", bytes(2 * 65536))
_x = 1
for _i in range(GF_ORDER):
    GF_EXP[_i] = GF_EXP[_i + GF_ORDER] = _x
    GF_LOG[_x] = _i
    _x <<= 1
    if _x & 0x10000:
        _x ^= GF_POLY


def gf_mul(a, b):
    if a == 0 or b == 0:
        return 0
    return GF_EXP[GF_LOG[a] + GF_LOG[b]]


def gf_inv(a):
    if a == 0:
        raise ZeroDivisionError("GF(65536): 0 has no inverse")
    return GF_EXP[GF_ORDER - GF_LOG[a]]


def data_point(index):
    """Evaluation point of fragment `index` (0-based)."""
    return index


def repair_point(repair_num, seq_len):
    """Evaluation point of repair part `repair_num` (1-based)."""
    return seq_len + (repair_num - 1) % (65536 - seq_len)


def cauchy(x, y):
    """Coefficient of the data fragment at point y in the repair row at point x."""
    return gf_inv(x ^ y)


def to_symbols(data):
    """Big-endian 16-bit symbols; an odd-length fragment gets one zero byte inside the math."""
    if len(data) % 2:
        data = bytes(data) + b"\x00"
    return array("H", [(data[k] << 8) | data[k + 1] for k in range(0, len(data), 2)])


def from_symbols(symbols, length):
    out = bytearray()
    for s in symbols:
        out += bytes((s >> 8, s & 0xFF))
    return bytes(out[:length])


def repair_length(fragment_len):
    return fragment_len + fragment_len % 2


def _mul_add(acc, c, symbols):
    """acc[k] ^= c * symbols[k]"""
    lc = GF_LOG[c]
    for k, s in enumerate(symbols):
        if s:
            acc[k] ^= GF_EXP[lc + GF_LOG[s]]


def repair_symbols(fragments, repair_num):
    seq_len = len(fragments)
    x = repair_point(repair_num, seq_len)
    acc = array("H", bytes(repair_length(len(fragments[0]))))
    for i, frag in enumerate(fragments):
        _mul_add(acc, cauchy(x, data_point(i)), to_symbols(frag))
    return acc


def repair_data(fragments, repair_num):
    sym = repair_symbols(fragments, repair_num)
    return from_symbols(sym, 2 * len(sym))


def cauchy_inverse(xs, ys):
    """Inverse of the e x e Cauchy matrix M[r][u] = 1/(xs[r] ^ ys[u]), in closed form.
    Returns Minv with Minv[u][r]."""
    e = len(xs)
    def prod(vals):
        p = 1
        for v in vals:
            p = gf_mul(p, v)
        return p
    a_y = [prod(y ^ x for x in xs) for y in ys]                       # a(y_u)
    b_x = [prod(x ^ y for y in ys) for x in xs]                       # b(x_r)
    da = [prod(xs[r] ^ xs[k] for k in range(e) if k != r) for r in range(e)]   # a'(x_r)
    db = [prod(ys[u] ^ ys[k] for k in range(e) if k != u) for u in range(e)]   # b'(y_u)
    inv = [[0] * e for _ in range(e)]
    for u in range(e):
        for r in range(e):
            num = gf_mul(a_y[u], b_x[r])
            den = gf_mul(gf_mul(xs[r] ^ ys[u], da[r]), db[u])
            inv[u][r] = gf_mul(num, gf_inv(den))
    return inv


def gf_solve_gauss(matrix, rhs):
    """Gaussian elimination, used only to cross-check cauchy_inverse in tests."""
    e = len(matrix)
    A = [list(row) for row in matrix]
    R = [array("H", r) for r in rhs]
    for col in range(e):
        pivot = next(r for r in range(col, e) if A[r][col])
        A[col], A[pivot] = A[pivot], A[col]
        R[col], R[pivot] = R[pivot], R[col]
        inv = gf_inv(A[col][col])
        A[col] = [gf_mul(inv, v) for v in A[col]]
        R[col] = array("H", [gf_mul(inv, v) for v in R[col]])
        for r in range(e):
            if r != col and A[r][col]:
                f = A[r][col]
                A[r] = [v ^ gf_mul(f, w) for v, w in zip(A[r], A[col])]
                _mul_add(R[r], f, R[col])
    return R


# ---------------------------------------------------------------------------
# UR strings
# ---------------------------------------------------------------------------

_TYPE_RE = re.compile(r"[a-z0-9-]+")
_SEQ_RE = re.compile(r"(r?)([0-9]+)-([0-9]+)")


def parse_ur(text):
    """Returns ('single', type, cbor) or (kind, type, num, seq_len, fields), kind in fixed/mixed/repair."""
    s = text.lower()
    if not s.startswith("ur:"):
        raise ValueError("UR: bad scheme")
    comps = s[3:].split("/")
    if not _TYPE_RE.fullmatch(comps[0]):
        raise ValueError("UR: bad type")
    if len(comps) == 2:
        return ("single", comps[0], bytewords_decode(comps[1]))
    if len(comps) != 3:
        raise ValueError("UR: bad path length")
    m = _SEQ_RE.fullmatch(comps[1])
    if not m:
        raise ValueError("UR: bad sequence component")
    is_repair, num, seq_len = m.group(1) == "r", int(m.group(2)), int(m.group(3))
    if num < 1 or seq_len < 1 or num > 0xFFFFFFFF:
        raise ValueError("UR: bad sequence numbers")
    fields = decode_part_cbor(bytewords_decode(comps[2]))
    if is_repair:
        if len(fields) != 6 or fields[5] != CODE_ID:
            raise ValueError("UR: not a repair part of code 1")
    elif len(fields) != 5:
        raise ValueError("UR: fixed-rate and mixed parts have 5 elements")
    if fields[0] != num or fields[1] != seq_len:
        raise ValueError("UR: sequence component disagrees with part")
    kind = "repair" if is_repair else ("fixed" if num <= seq_len else "mixed")
    return (kind, comps[0], num, seq_len, fields)


class Encoder:
    """
    schedule:
      'ur2'     fixed-rate parts 1..N, then mixed parts N+1, N+2, ...  (UR 2.1 behavior, any receiver)
      'repair'  fixed-rate parts 1..N, then repair parts r1, r2, ...     (only for receivers known to support UR 2.2)
    """

    def __init__(self, ur_type, message, max_fragment_len, min_fragment_len=10,
                 schedule="ur2"):
        if not _TYPE_RE.fullmatch(ur_type):
            raise ValueError("bad UR type")
        self.type = ur_type
        self.message = bytes(message)
        self.checksum = crc32(self.message)
        self.fragment_len = find_nominal_fragment_length(len(message), min_fragment_len, max_fragment_len)
        self.fragments = partition(self.message, self.fragment_len)
        self.seq_len = len(self.fragments)
        self.schedule = schedule
        self.frames = 0
        self.mixed_sent = 0
        self.repairs_sent = 0

    def _header(self, num):
        return [num, self.seq_len, len(self.message), self.checksum]

    def data_or_mixed_part(self, seq_num):
        data = bytes(self.fragment_len)
        for i in choose_fragments(seq_num, self.seq_len, self.checksum):
            data = _xor(data, self.fragments[i])
        return self.data_or_mixed_cbor(seq_num, data)

    def data_or_mixed_cbor(self, seq_num, data):
        cbor = encode_part_cbor(self._header(seq_num) + [data])
        return "ur:%s/%d-%d/%s" % (self.type, seq_num, self.seq_len, bytewords_encode(cbor))

    def repair_cbor(self, repair_num):
        return encode_part_cbor(self._header(repair_num) + [repair_data(self.fragments, repair_num), CODE_ID])

    def repair_part(self, repair_num):
        return "ur:%s/r%d-%d/%s" % (self.type, repair_num, self.seq_len,
                                    bytewords_encode(self.repair_cbor(repair_num)))

    def next_part(self):
        k = self.frames
        self.frames += 1
        if k < self.seq_len:
            return self.data_or_mixed_part(k + 1)
        k -= self.seq_len
        if self.schedule == "repair":
            self.repairs_sent += 1
            return self.repair_part(self.repairs_sent)
        if self.schedule != "ur2":
            raise ValueError("unknown schedule")
        self.mixed_sent += 1
        return self.data_or_mixed_part(self.seq_len + self.mixed_sent)


class Decoder:
    """Accepts fixed-rate, mixed, and repair parts in any order. receive_part never raises."""

    def __init__(self):
        self.type = None
        self.params = None            # (seq_len, message_len, checksum, fragment_len)
        self.simple = {}              # fragment index -> bytes
        self.mixed = {}               # frozenset of indexes -> bytes
        self.repairs = {}             # evaluation point x -> symbols, known fragments already subtracted
        self.queue = []
        self.result = None            # (type, message) once complete
        self.error = None

    # -- public API --
    def receive_part(self, text):
        if self.result is not None or self.error is not None:
            return False
        try:
            parsed = parse_ur(text)
        except ValueError:
            return False
        if self.type is not None and parsed[1] != self.type:
            return False
        if parsed[0] == "single":
            if self.params is not None:
                return False
            self.type, self.result = parsed[1], parsed[2]
            return True
        kind, ur_type, num, seq_len, fields = parsed
        message_len, checksum, data = fields[2], fields[3], fields[4]
        fragment_len = -(-message_len // seq_len)       # always equals the encoder's fragment length
        expected = repair_length(fragment_len) if kind == "repair" else fragment_len
        if message_len < 1 or len(data) != expected:
            return False
        if kind == "repair" and seq_len > MAX_REPAIR_SEQ_LEN:
            return False
        params = (seq_len, message_len, checksum, fragment_len)
        if self.params is None:
            self.params, self.type = params, ur_type
        elif params != self.params:
            return False
        if kind == "repair":
            x = repair_point(num, seq_len)
            if x in self.repairs:
                return False
            self._add_repair(x, to_symbols(data))
        else:
            self.queue.append((frozenset(choose_fragments(num, seq_len, checksum)), data))
        self._run()
        return True

    def is_complete(self):
        return self.result is not None or self.error is not None

    # -- LT peeling, as in BCR-2024-001 section 6 --
    def _run(self):
        progress = True
        while progress and self.result is None and self.error is None:
            while self.queue and self.result is None and self.error is None:
                idx, data = self.queue.pop(0)
                if len(idx) == 1:
                    self._simple(idx, data)
                else:
                    self._mixed(idx, data)
            progress = self._try_repair()

    def _add_repair(self, x, symbols):
        """Keep a repair row with the known fragments' contributions already removed,
        so the work is done as parts arrive and not at the end."""
        for i, frag in self.simple.items():
            _mul_add(symbols, cauchy(x, data_point(i)), to_symbols(frag))
        self.repairs[x] = symbols

    def _simple(self, idx, data):
        (i,) = idx
        if i in self.simple:
            return
        self.simple[i] = data
        if self.repairs:                  # remove the new fragment from every row held
            sym = to_symbols(data)
            for x, row in self.repairs.items():
                _mul_add(row, cauchy(x, data_point(i)), sym)
        reduced = {}
        for k, v in self.mixed.items():
            if idx < k:
                k2, v2 = k - idx, _xor(v, data)
                if len(k2) == 1:
                    self.queue.append((k2, v2))
                else:
                    reduced[k2] = v2
            else:
                reduced[k] = v
        self.mixed = reduced
        if len(self.simple) == self.params[0]:
            self._finish()

    def _mixed(self, idx, data):
        if idx in self.mixed:
            return
        for i in [i for i in idx if i in self.simple]:
            idx, data = idx - {i}, _xor(data, self.simple[i])
        for k, v in self.mixed.items():
            if k < idx:
                idx, data = idx - k, _xor(data, v)
        if not idx:
            return
        if len(idx) == 1:
            self.queue.append((idx, data))
            return
        reduced = {}
        for k, v in self.mixed.items():
            if idx < k:
                k2, v2 = k - idx, _xor(v, data)
                if len(k2) == 1:
                    self.queue.append((k2, v2))
                else:
                    reduced[k2] = v2
            else:
                reduced[k] = v
        reduced[idx] = data
        self.mixed = reduced

    # -- New: once known fragments plus repair parts reach seqLen, solve for the rest --
    def _try_repair(self):
        seq_len, _, _, fragment_len = self.params
        missing = [i for i in range(seq_len) if i not in self.simple]
        if not missing or len(self.repairs) < len(missing):
            return False
        xs = sorted(self.repairs)[:len(missing)]
        ys = [data_point(i) for i in missing]
        # Each row already has the known fragments removed (_add_repair, _simple):
        # what remains is a combination of the missing fragments only.
        rhs = [self.repairs[x] for x in xs]
        inv = cauchy_inverse(xs, ys)
        width = len(rhs[0])
        for u, i in enumerate(missing):
            out = array("H", bytes(2 * width))
            for r in range(len(xs)):
                _mul_add(out, inv[u][r], rhs[r])
            self.queue.append((frozenset([i]), from_symbols(out, fragment_len)))
        self.repairs.clear()
        return True

    def _finish(self):
        seq_len, message_len, checksum, _ = self.params
        message = b"".join(self.simple[i] for i in range(seq_len))[:message_len]
        if crc32(message) != checksum:
            self.error = "checksum mismatch"
        else:
            self.result = message
