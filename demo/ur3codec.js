/*
 * ur3codec.js: multipart UR codec for the UR3 demo.
 *   UR2: Bytewords text, fixed-rate parts then LT fountain (mixed) parts (BCR-2020-005 2.1, BCR-2024-001).
 *   UR3: Base32 text, data parts then Reed-Solomon repair parts over GF(2^16) (proposal, draft 3).
 * A port of ur_repair.py and ur3.py. No dependencies. Works in browsers and in Node.
 */
(function (root) {
  'use strict';

  // ---------------------------------------------------------------- bytes
  function concat(...arrs) {
    let n = 0;
    for (const a of arrs) n += a.length;
    const out = new Uint8Array(n);
    let p = 0;
    for (const a of arrs) { out.set(a, p); p += a.length; }
    return out;
  }
  const u32be = n => new Uint8Array([(n >>> 24) & 255, (n >>> 16) & 255, (n >>> 8) & 255, n & 255]);
  const toHex = b => Array.from(b, x => x.toString(16).padStart(2, '0')).join('');
  function fromHex(h) {
    const out = new Uint8Array(h.length / 2);
    for (let i = 0; i < out.length; i++) out[i] = parseInt(h.substr(2 * i, 2), 16);
    return out;
  }
  function equalBytes(a, b) {
    if (a.length !== b.length) return false;
    for (let i = 0; i < a.length; i++) if (a[i] !== b[i]) return false;
    return true;
  }

  // ---------------------------------------------------------------- CRC-32
  const CRC_TABLE = new Uint32Array(256);
  for (let n = 0; n < 256; n++) {
    let c = n;
    for (let k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1;
    CRC_TABLE[n] = c >>> 0;
  }
  function crc32(b) {
    let c = 0xFFFFFFFF;
    for (let i = 0; i < b.length; i++) c = CRC_TABLE[(c ^ b[i]) & 255] ^ (c >>> 8);
    return (c ^ 0xFFFFFFFF) >>> 0;
  }

  // ---------------------------------------------------------------- SHA-256
  const SHA_K = new Uint32Array(64), SHA_H = new Uint32Array(8);
  {
    let found = 0;
    for (let c = 2; found < 64; c++) {
      let prime = true;
      for (let d = 2; d * d <= c; d++) if (c % d === 0) { prime = false; break; }
      if (!prime) continue;
      if (found < 8) SHA_H[found] = (Math.pow(c, 1 / 2) * 4294967296) | 0;
      SHA_K[found] = (Math.pow(c, 1 / 3) * 4294967296) | 0;
      found++;
    }
  }
  const rotr = (x, n) => (x >>> n) | (x << (32 - n));
  function sha256(data) {
    const l = data.length, size = ((l + 9 + 63) >> 6) << 6;
    const buf = new Uint8Array(size);
    buf.set(data);
    buf[l] = 0x80;
    const dv = new DataView(buf.buffer);
    dv.setUint32(size - 4, (l * 8) >>> 0);
    dv.setUint32(size - 8, Math.floor(l / 536870912));
    const H = SHA_H.slice(), w = new Uint32Array(64);
    for (let off = 0; off < size; off += 64) {
      for (let i = 0; i < 16; i++) w[i] = dv.getUint32(off + 4 * i);
      for (let i = 16; i < 64; i++) {
        const a = w[i - 15], b = w[i - 2];
        w[i] = (w[i - 16] + (rotr(a, 7) ^ rotr(a, 18) ^ (a >>> 3)) + w[i - 7] + (rotr(b, 17) ^ rotr(b, 19) ^ (b >>> 10))) >>> 0;
      }
      let a = H[0], b = H[1], c = H[2], d = H[3], e = H[4], f = H[5], g = H[6], h = H[7];
      for (let i = 0; i < 64; i++) {
        const t1 = (h + (rotr(e, 6) ^ rotr(e, 11) ^ rotr(e, 25)) + ((e & f) ^ (~e & g)) + SHA_K[i] + w[i]) >>> 0;
        const t2 = ((rotr(a, 2) ^ rotr(a, 13) ^ rotr(a, 22)) + ((a & b) ^ (a & c) ^ (b & c))) >>> 0;
        h = g; g = f; f = e; e = (d + t1) >>> 0; d = c; c = b; b = a; a = (t1 + t2) >>> 0;
      }
      H[0] += a; H[1] += b; H[2] += c; H[3] += d; H[4] += e; H[5] += f; H[6] += g; H[7] += h;
    }
    const out = new Uint8Array(32);
    for (let i = 0; i < 8; i++) out.set(u32be(H[i]), 4 * i);
    return out;
  }

  // ---------------------------------------------------------------- Bytewords (minimal)
  const WORDS = ('able acid also apex aqua arch atom aunt away axis back bald barn belt beta bias ' +
    'blue body brag brew bulb buzz calm cash cats chef city claw code cola cook cost ' +
    'crux curl cusp cyan dark data days deli dice diet door down draw drop drum dull ' +
    'duty each easy echo edge epic even exam exit eyes fact fair fern figs film fish ' +
    'fizz flap flew flux foxy free frog fuel fund gala game gear gems gift girl glow ' +
    'good gray grim guru gush gyro half hang hard hawk heat help high hill holy hope ' +
    'horn huts iced idea idle inch inky into iris iron item jade jazz join jolt jowl ' +
    'judo jugs jump junk jury keep keno kept keys kick kiln king kite kiwi knob lamb ' +
    'lava lazy leaf legs liar limp lion list logo loud love luau luck lung main many ' +
    'math maze memo menu meow mild mint miss monk nail navy need news next noon note ' +
    'numb obey oboe omit onyx open oval owls paid part peck play plus poem pool pose ' +
    'puff puma purr quad quiz race ramp real redo rich road rock roof ruby ruin runs ' +
    'rust safe saga scar sets silk skew slot soap solo song stub surf swan taco task ' +
    'taxi tent tied time tiny toil tomb toys trip tuna twin ugly undo unit urge user ' +
    'vast very veto vial vibe view visa void vows wall wand warm wasp wave waxy webs ' +
    'what when whiz wolf work yank yawn yell yoga yurt zaps zero zest zinc zone zoom').split(' ');
  const MINIMAL = WORDS.map(w => w[0] + w[3]);
  const MINIMAL_INDEX = new Map(MINIMAL.map((m, i) => [m, i]));
  function bytewordsEncode(data) {
    const body = concat(data, u32be(crc32(data)));
    let s = '';
    for (const b of body) s += MINIMAL[b];
    return s;
  }
  function bytewordsDecode(text) {
    const t = text.toLowerCase();
    if (t.length % 2 || t.length < 10) throw new Error('bytewords: bad length');
    const body = new Uint8Array(t.length / 2);
    for (let i = 0; i < body.length; i++) {
      const v = MINIMAL_INDEX.get(t.substr(2 * i, 2));
      if (v === undefined) throw new Error('bytewords: unknown word');
      body[i] = v;
    }
    const data = body.subarray(0, body.length - 4);
    if (!equalBytes(u32be(crc32(data)), body.subarray(body.length - 4))) throw new Error('bytewords: checksum mismatch');
    return data.slice();
  }

  // ---------------------------------------------------------------- Base32 (RFC 4648, no padding) + CRC-32
  const B32 = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567';
  const B32_INDEX = new Map(Array.from(B32, (c, i) => [c, i]));
  function base32Encode(data) {
    let out = '', buf = 0, bits = 0;
    for (const b of data) {
      buf = ((buf << 8) | b) & 0xFFF;
      bits += 8;
      while (bits >= 5) { bits -= 5; out += B32[(buf >> bits) & 31]; }
    }
    if (bits) out += B32[(buf << (5 - bits)) & 31];
    return out.toLowerCase();
  }
  function base32Decode(text) {
    const t = text.toUpperCase();
    if ([1, 3, 6].includes(t.length % 8)) throw new Error('Base32: impossible length');
    const out = new Uint8Array(Math.floor(t.length * 5 / 8));
    let buf = 0, bits = 0, p = 0;
    for (const ch of t) {
      const v = B32_INDEX.get(ch);
      if (v === undefined) throw new Error('Base32: character outside the alphabet');
      buf = (buf << 5) | v;
      bits += 5;
      if (bits >= 8) { bits -= 8; out[p++] = (buf >> bits) & 255; }
      buf &= (1 << bits) - 1;
    }
    if (buf) throw new Error('Base32: nonzero trailing bits');
    return out;
  }
  const payloadEncode = cbor => base32Encode(concat(cbor, u32be(crc32(cbor))));
  function payloadDecode(text) {
    const raw = base32Decode(text);
    if (raw.length < 5) throw new Error('payload too short');
    const cbor = raw.subarray(0, raw.length - 4);
    if (!equalBytes(u32be(crc32(cbor)), raw.subarray(raw.length - 4))) throw new Error('payload checksum mismatch');
    return cbor.slice();
  }

  // ---------------------------------------------------------------- minimal CBOR for parts
  function head(major, n) {
    if (n < 24) return new Uint8Array([(major << 5) | n]);
    if (n < 256) return new Uint8Array([(major << 5) | 24, n]);
    if (n < 65536) return new Uint8Array([(major << 5) | 25, n >> 8, n & 255]);
    if (n < 4294967296) return concat(new Uint8Array([(major << 5) | 26]), u32be(n));
    throw new Error('CBOR: integer too large');
  }
  function readHead(buf, pos) {
    if (pos >= buf.length) throw new Error('CBOR: truncated');
    const ib = buf[pos++], major = ib >> 5, ai = ib & 31;
    if (ai < 24) return [major, ai, pos];
    const size = { 24: 1, 25: 2, 26: 4, 27: 8 }[ai];
    if (!size || pos + size > buf.length) throw new Error('CBOR: unsupported or truncated head');
    let v = 0;
    for (let i = 0; i < size; i++) v = v * 256 + buf[pos + i];
    if (v < (size === 1 ? 24 : Math.pow(2, 4 * size))) throw new Error('CBOR: non-minimal integer');
    return [major, v, pos + size];
  }
  function encodePart(fields) {
    const parts = [head(4, fields.length)];
    fields.forEach((f, k) => parts.push(...(k === 4 ? [head(2, f.length), f] : [head(0, f)])));
    return concat(...parts);
  }
  function decodePart(buf) {
    let [major, n, pos] = readHead(buf, 0);
    if (major !== 4 || (n !== 5 && n !== 6)) throw new Error('CBOR: part must be an array of 5 or 6 elements');
    const fields = [];
    for (let k = 0; k < n; k++) {
      let v;
      [major, v, pos] = readHead(buf, pos);
      if (k === 4) {
        if (major !== 2 || pos + v > buf.length) throw new Error('CBOR: element 4 must be a byte string');
        fields.push(buf.slice(pos, pos + v));
        pos += v;
      } else {
        if (major !== 0) throw new Error('CBOR: element ' + k + ' must be an unsigned integer');
        fields.push(v);
      }
    }
    if (pos !== buf.length) throw new Error('CBOR: trailing bytes');
    return fields;
  }
  const cborBytes = msg => concat(head(2, msg.length), msg);     // wrap a message as a CBOR byte string

  // ---------------------------------------------------------------- MUR: Xoshiro256**, fragments, chooser
  const M64 = (1n << 64n) - 1n;
  const rotl = (x, k) => ((x << BigInt(k)) | (x >> BigInt(64 - k))) & M64;
  class Xoshiro256 {
    constructor(seedBytes) {
      const d = sha256(seedBytes);
      this.s = [0, 1, 2, 3].map(i => {
        let v = 0n;
        for (let j = 0; j < 8; j++) v = (v << 8n) | BigInt(d[8 * i + j]);
        return v;
      });
    }
    next() {
      const s = this.s;
      const result = (rotl((s[1] * 5n) & M64, 7) * 9n) & M64;
      const t = (s[1] << 17n) & M64;
      s[2] ^= s[0]; s[3] ^= s[1]; s[1] ^= s[2]; s[0] ^= s[3]; s[2] ^= t;
      s[3] = rotl(s[3], 45);
      return result;
    }
    nextDouble() { return Number(this.next()) / 18446744073709551616; }
    nextInt(low, high) { return Math.floor(this.nextDouble() * (high - low + 1)) + low; }
    nextData(n) { const out = new Uint8Array(n); for (let i = 0; i < n; i++) out[i] = this.nextInt(0, 255); return out; }
  }
  const utf8 = s => new TextEncoder().encode(s);
  const makeMessage = (length, seed = 'Wolf') => new Xoshiro256(utf8(seed)).nextData(length);

  class RandomSampler {
    constructor(probs) {
      const n = probs.length;
      let total = 0;
      for (const p of probs) total += p;
      const P = probs.map(p => p * n / total), S = [], L = [];
      for (let i = n - 1; i >= 0; i--) (P[i] < 1 ? S : L).push(i);
      this.probs = new Array(n).fill(0);
      this.aliases = new Array(n).fill(0);
      while (S.length && L.length) {
        const a = S.pop(), g = L.pop();
        this.probs[a] = P[a];
        this.aliases[a] = g;
        P[g] += P[a] - 1;
        (P[g] < 1 ? S : L).push(g);
      }
      while (L.length) this.probs[L.pop()] = 1;
      while (S.length) this.probs[S.pop()] = 1;
    }
    next(rng) {
      const r1 = rng.nextDouble(), r2 = rng.nextDouble();
      const i = Math.floor(this.probs.length * r1);
      return r2 < this.probs[i] ? i : this.aliases[i];
    }
  }
  const SAMPLERS = new Map();
  function chooseFragments(seqNum, seqLen, checksum) {
    if (seqNum <= seqLen) return [seqNum - 1];
    let sampler = SAMPLERS.get(seqLen);
    if (!sampler) {
      const probs = [];
      for (let d = 1; d <= seqLen; d++) probs.push(1 / d);
      SAMPLERS.set(seqLen, sampler = new RandomSampler(probs));
    }
    const rng = new Xoshiro256(concat(u32be(seqNum), u32be(checksum)));
    const degree = sampler.next(rng) + 1;
    const remaining = [];
    for (let i = 0; i < seqLen; i++) remaining.push(i);
    const chosen = [];
    while (chosen.length !== degree) chosen.push(remaining.splice(rng.nextInt(0, remaining.length - 1), 1)[0]);
    return chosen;
  }
  function findNominalFragmentLength(messageLen, minLen, maxLen) {
    const maxCount = Math.floor(messageLen / minLen);
    let fragLen = messageLen;
    for (let count = 1; count <= maxCount; count++) {
      fragLen = Math.ceil(messageLen / count);
      if (fragLen <= maxLen) break;
    }
    return fragLen;
  }
  function partition(message, fragLen) {
    const n = Math.ceil(message.length / fragLen), out = [];
    for (let i = 0; i < n; i++) {
      const f = new Uint8Array(fragLen);
      f.set(message.subarray(i * fragLen, Math.min(message.length, (i + 1) * fragLen)));
      out.push(f);
    }
    return out;
  }
  function xorInto(a, b) { for (let i = 0; i < a.length; i++) a[i] ^= b[i]; return a; }
  const xor = (a, b) => xorInto(a.slice(), b);

  // ---------------------------------------------------------------- GF(2^16), Cauchy rows
  const GF_POLY = 0x1100B, GF_ORDER = 65535, MAX_SEQ_LEN = 32768, MAX_PART_NUM = 65535, HEADER_LEN = 5, PREFIX_LEN = 8, CODE_LETTER = 'r';
  const GF_EXP = new Uint16Array(2 * GF_ORDER), GF_LOG = new Uint16Array(65536);
  {
    let x = 1;
    for (let i = 0; i < GF_ORDER; i++) {
      GF_EXP[i] = GF_EXP[i + GF_ORDER] = x;
      GF_LOG[x] = i;
      x <<= 1;
      if (x & 0x10000) x ^= GF_POLY;
    }
  }
  const gfMul = (a, b) => (a && b ? GF_EXP[GF_LOG[a] + GF_LOG[b]] : 0);
  function gfInv(a) { if (!a) throw new Error('GF(65536): 0 has no inverse'); return GF_EXP[GF_ORDER - GF_LOG[a]]; }
  const cauchy = (x, y) => gfInv(x ^ y);
  const partPoint = (partNum, seqLen) => partNum - 1;     // parts 1..65535; data parts 1..seqLen hold fragments 0..seqLen-1
  // The framed message: messageLen and the message's CRC-32, 4 bytes each, then the message.
  const frameMessage = message => concat(u32be(message.length), u32be(crc32(message)), message);
  const streamId = checksum => checksum >>> 24;
  function fragmentLength(framedLen, maxFragLen) {     // fewest fragments of at most maxFragLen (made even), shared evenly, made even
    const hi = Math.max(2, maxFragLen - (maxFragLen % 2)), count = Math.ceil(framedLen / hi), f = Math.ceil(framedLen / count);
    return f + (f % 2);
  }
  function toSymbols(data) {
    const n = Math.ceil(data.length / 2), out = new Uint16Array(n);
    for (let k = 0; k < n; k++) out[k] = (data[2 * k] << 8) | (2 * k + 1 < data.length ? data[2 * k + 1] : 0);
    return out;
  }
  function fromSymbols(sym, length) {
    const out = new Uint8Array(2 * sym.length);
    for (let k = 0; k < sym.length; k++) { out[2 * k] = sym[k] >> 8; out[2 * k + 1] = sym[k] & 255; }
    return out.slice(0, length);
  }
  function mulAdd(acc, c, sym) {           // acc[k] ^= c * sym[k]
    if (!c) return;
    const lc = GF_LOG[c];
    for (let k = 0; k < sym.length; k++) if (sym[k]) acc[k] ^= GF_EXP[lc + GF_LOG[sym[k]]];
  }
  function cauchyInverse(xs, ys) {          // inv[u][r], closed form
    const e = xs.length;
    const prod = vals => vals.reduce((p, v) => gfMul(p, v), 1);
    const aY = ys.map(y => prod(xs.map(x => y ^ x)));
    const bX = xs.map(x => prod(ys.map(y => x ^ y)));
    const da = xs.map((xr, r) => prod(xs.filter((_, k) => k !== r).map(xk => xr ^ xk)));
    const db = ys.map((yu, u) => prod(ys.filter((_, k) => k !== u).map(yk => yu ^ yk)));
    const inv = [];
    for (let u = 0; u < e; u++) {
      const row = new Uint16Array(e);
      for (let r = 0; r < e; r++) row[r] = gfMul(gfMul(aY[u], bX[r]), gfInv(gfMul(gfMul(xs[r] ^ ys[u], da[r]), db[u])));
      inv.push(row);
    }
    return inv;
  }

  // ---------------------------------------------------------------- encoders
  const TYPE_RE = /^[a-z0-9-]+$/;
  class BaseEncoder {
    constructor(type, message, maxFragLen, minFragLen = 10) {
      if (!TYPE_RE.test(type)) throw new Error('bad UR type');
      this.type = type;
      this.message = message;
      this.checksum = crc32(message);
      this.fragLen = findNominalFragmentLength(message.length, minFragLen, maxFragLen);
      this.fragments = partition(message, this.fragLen);
      this.seqLen = this.fragments.length;
    }
    single() { return 'ur:' + this.type + '/' + bytewordsEncode(this.message); }
  }
  class UR2Encoder extends BaseEncoder {
    partData(seqNum) {
      const data = new Uint8Array(this.fragLen);
      for (const i of chooseFragments(seqNum, this.seqLen, this.checksum)) xorInto(data, this.fragments[i]);
      return data;
    }
    partCbor(seqNum) { return encodePart([seqNum, this.seqLen, this.message.length, this.checksum, this.partData(seqNum)]); }
    part(seqNum) {
      if (this.seqLen === 1) return this.single();
      return 'ur:' + this.type + '/' + seqNum + '-' + this.seqLen + '/' + bytewordsEncode(this.partCbor(seqNum));
    }
  }
  class UR3Encoder {
    constructor(type, message, maxFragLen, minFragLen = 10) {
      if (!TYPE_RE.test(type)) throw new Error('bad UR type');
      this.type = type; this.message = message; this.checksum = crc32(message);
      if (message.length <= maxFragLen) { this.seqLen = 1; this.fragLen = message.length; this.fragments = [message]; return; }
      const framed = frameMessage(message);
      this.fragLen = fragmentLength(framed.length, maxFragLen);
      this.fragments = partition(framed, this.fragLen);
      this.seqLen = this.fragments.length;
      if (this.seqLen > MAX_SEQ_LEN) throw new Error('UR3 streams are limited to 32,768 fragments');
      this.streamId = streamId(this.checksum);
      this.logs = this.fragments.map(f => {             // log of each symbol, -1 for zero
        const sym = toSymbols(f), l = new Int32Array(sym.length);
        for (let k = 0; k < sym.length; k++) l[k] = sym[k] ? GF_LOG[sym[k]] : -1;
        return l;
      });
    }
    single() { return 'ur:' + this.type + '/' + bytewordsEncode(this.message); }
    partData(partNum) {
      if (partNum <= this.seqLen) return this.fragments[partNum - 1];
      const x = partPoint(partNum, this.seqLen), acc = new Uint16Array(this.fragLen / 2);
      for (let i = 0; i < this.seqLen; i++) {
        const lc = GF_LOG[gfInv(x ^ i)], lg = this.logs[i];
        for (let k = 0; k < lg.length; k++) if (lg[k] >= 0) acc[k] ^= GF_EXP[lc + lg[k]];
      }
      return fromSymbols(acc, this.fragLen);
    }
    partBytes(partNum) {                // partNum, seqLen, streamID, then the data; the CRC-32 follows in the text
      if (partNum < 1 || partNum > MAX_PART_NUM) throw new Error('part number out of range');
      return concat(new Uint8Array([partNum >> 8, partNum & 255, this.seqLen >> 8, this.seqLen & 255, this.streamId]), this.partData(partNum));
    }
    part(partNum) {
      if (this.seqLen === 1) return this.single();
      return 'ur:' + this.type + '/' + CODE_LETTER + '/' + payloadEncode(this.partBytes(partNum));
    }
  }

  // ---------------------------------------------------------------- parsing
  function parseNum(s) { if (s.length > 10) throw new Error('UR: number too long'); return parseInt(s, 10); }
  function parse(text) {
    const s = text.toLowerCase();
    if (!s.startsWith('ur:')) throw new Error('not a UR');
    const comps = s.slice(3).split('/');
    if (!TYPE_RE.test(comps[0])) throw new Error('UR: bad type');
    if (comps.length === 2) return { kind: 'single', type: comps[0], message: bytewordsDecode(comps[1]) };
    if (comps.length !== 3) throw new Error('UR: bad path length');
    if (comps[1] === CODE_LETTER) {
      const b = payloadDecode(comps[2]);
      if (b.length < HEADER_LEN + 2) throw new Error('UR3: part too short');
      const num = (b[0] << 8) | b[1], seqLen = (b[2] << 8) | b[3], data = b.slice(HEADER_LEN);
      if (num < 1 || seqLen < 2 || seqLen > MAX_SEQ_LEN) throw new Error('UR3: part number or part count out of range');
      if (data.length % 2) throw new Error('UR3: odd data length');
      return { kind: 'ur3', type: comps[0], num, seqLen, sid: b[4], data };
    }
    const m = /^([0-9]+)-([0-9]+)$/.exec(comps[1]);
    if (!m) throw new Error('UR: bad sequence component');
    const num = parseNum(m[1]), seqLen = parseNum(m[2]);
    if (num < 1 || seqLen < 1 || num > 0xFFFFFFFF) throw new Error('UR: bad sequence numbers');
    const f = decodePart(bytewordsDecode(comps[2]));
    if (f.length !== 5) throw new Error('UR: fixed-rate and mixed parts have 5 elements');
    if (f[0] !== num || f[1] !== seqLen) throw new Error('UR: sequence component disagrees with part');
    return { kind: num <= seqLen ? 'fixed' : 'mixed', type: comps[0], num, seqLen, fields: f };
  }

  // ---------------------------------------------------------------- decoder (UR2 and UR3)
  const keyOf = idx => idx.join(',');
  function properSubset(a, b) {        // sorted arrays, a strictly inside b
    if (a.length >= b.length) return false;
    let j = 0;
    for (const x of a) { while (j < b.length && b[j] < x) j++; if (j === b.length || b[j] !== x) return false; j++; }
    return true;
  }
  const minus = (b, a) => b.filter(x => !a.includes(x));

  class Decoder {
    constructor() {
      this.type = null; this.params = null;
      this.simple = new Map();     // fragment index -> {data, sym}
      this.mixed = new Map();      // key -> {idx, data}
      this.repairs = new Map();    // point -> Uint16Array
      this.queue = [];
      this.result = null; this.error = null;
      this.formats = new Set();
      this.mode = null;            // null, 'v2', or 'ur3': the first part accepted decides
    }
    isComplete() { return this.result !== null || this.error !== null; }
    // Returns {ok, kind, num, seqLen, reason}; never throws.
    receivePart(text) {
      if (this.isComplete()) return { ok: false, reason: 'complete' };
      let p;
      try { p = parse(text); } catch (e) { return { ok: false, reason: e.message }; }
      if (this.type !== null && p.type !== this.type) return { ok: false, reason: 'other type' };
      if (p.kind === 'single') {
        if (this.params !== null) return { ok: false, reason: 'single part during a multipart scan' };
        this.type = p.type; this.result = p.message; this.formats.add('single');
        return { ok: true, kind: 'single', num: 1, seqLen: 1 };
      }
      const mode = p.kind === 'ur3' ? 'ur3' : 'v2';
      if (this.mode !== null && mode !== this.mode) return { ok: false, reason: 'other stream kind' };
      let params, data;
      if (mode === 'ur3') {
        data = p.data;
        params = [p.seqLen, null, p.sid, data.length];      // messageLen and checksum come with the message
      } else {
        const [, , messageLen, checksum] = p.fields;
        data = p.fields[4];
        const fragLen = Math.ceil(messageLen / p.seqLen);
        if (messageLen < 1 || data.length !== fragLen) return { ok: false, reason: 'bad data length' };
        params = [p.seqLen, messageLen, checksum, fragLen];
      }
      if (this.params === null) { this.params = params; this.type = p.type; this.mode = mode; }
      else if (params.some((v, i) => v !== this.params[i])) return { ok: false, reason: 'other message' };
      const info = { ok: true, kind: p.kind, num: p.num, seqLen: p.seqLen };
      this.formats.add(mode === 'ur3' ? 'UR3' : 'UR2');
      if (mode === 'ur3') {
        const x = partPoint(p.num, p.seqLen);
        if (x < p.seqLen) this.queue.push({ idx: [x], data });
        else {
          if (this.repairs.has(x)) return { ok: false, reason: 'duplicate' };
          const row = toSymbols(data);       // remove the known fragments now, not at the end
          for (const [i, sv] of this.simple) { if (!sv.sym) sv.sym = toSymbols(sv.data); mulAdd(row, cauchy(x, i), sv.sym); }
          this.repairs.set(x, row);
        }
      } else {
        const checksum = p.fields[3];
        this.queue.push({ idx: chooseFragments(p.num, p.seqLen, checksum).sort((a, b) => a - b), data });
      }
      this.run();
      return info;
    }
    progress() {
      if (!this.params) return 0;
      if (this.isComplete()) return 1;
      return Math.min(1, (this.simple.size + this.repairs.size) / this.params[0]);
    }
    run() {
      let progress = true;
      while (progress && !this.isComplete()) {
        while (this.queue.length && !this.isComplete()) {
          const { idx, data } = this.queue.shift();
          if (idx.length === 1) this.addSimple(idx[0], data); else this.addMixed(idx, data);
        }
        progress = this.tryRepair();
      }
    }
    reduceBy(idx, data) {                     // reduce every mixed part that strictly contains idx
      const reduced = new Map();
      for (const [k, v] of this.mixed) {
        if (properSubset(idx, v.idx)) {
          const k2 = minus(v.idx, idx), v2 = xor(v.data, data);
          if (k2.length === 1) this.queue.push({ idx: k2, data: v2 }); else reduced.set(keyOf(k2), { idx: k2, data: v2 });
        } else reduced.set(k, v);
      }
      return reduced;
    }
    addSimple(i, data) {
      if (this.simple.has(i)) return;
      const entry = { data, sym: null };
      this.simple.set(i, entry);
      if (this.repairs.size) {                  // remove the new fragment from every repair row held
        entry.sym = toSymbols(data);
        for (const [x, row] of this.repairs) mulAdd(row, cauchy(x, i), entry.sym);
      }
      this.mixed = this.reduceBy([i], data);
      if (this.simple.size === this.params[0]) this.finish();
    }
    addMixed(idx, data) {
      if (this.mixed.has(keyOf(idx))) return;
      for (const i of idx.filter(i => this.simple.has(i))) { idx = idx.filter(j => j !== i); data = xor(data, this.simple.get(i).data); }
      for (const [, v] of this.mixed) if (properSubset(v.idx, idx)) { idx = minus(idx, v.idx); data = xor(data, v.data); }
      if (!idx.length) return;
      if (idx.length === 1) { this.queue.push({ idx, data }); return; }
      const reduced = this.reduceBy(idx, data);
      reduced.set(keyOf(idx), { idx, data });
      this.mixed = reduced;
    }
    tryRepair() {
      const [seqLen, , , fragLen] = this.params;
      const missing = [];
      for (let i = 0; i < seqLen; i++) if (!this.simple.has(i)) missing.push(i);
      if (!missing.length || this.repairs.size < missing.length) return false;
      const xs = [...this.repairs.keys()].sort((a, b) => a - b).slice(0, missing.length);
      const rhs = xs.map(x => this.repairs.get(x));        // known fragments already removed
      const inv = cauchyInverse(xs, missing), width = rhs[0].length;
      missing.forEach((i, u) => {
        const out = new Uint16Array(width);
        for (let r = 0; r < xs.length; r++) mulAdd(out, inv[u][r], rhs[r]);
        this.queue.push({ idx: [i], data: fromSymbols(out, fragLen) });
      });
      this.repairs.clear();
      return true;
    }
    finish() {
      if (this.mode === 'ur3') return this.finishUR3();
      const [seqLen, messageLen, checksum, fragLen] = this.params;
      const all = new Uint8Array(seqLen * fragLen);
      for (let i = 0; i < seqLen; i++) all.set(this.simple.get(i).data, i * fragLen);
      const message = all.slice(0, messageLen);
      if (crc32(message) !== checksum) this.error = 'checksum mismatch'; else this.result = message;
    }
    finishUR3() {
      const [seqLen, , sid, fragLen] = this.params;
      const framed = new Uint8Array(seqLen * fragLen);
      for (let i = 0; i < seqLen; i++) framed.set(this.simple.get(i).data, i * fragLen);
      const be = o => ((framed[o] << 24) | (framed[o + 1] << 16) | (framed[o + 2] << 8) | framed[o + 3]) >>> 0;
      const messageLen = be(0), checksum = be(4), end = PREFIX_LEN + messageLen;
      if (!((seqLen - 1) * fragLen < end && end <= seqLen * fragLen) || framed.subarray(end).some(b => b)) this.error = 'message length does not fit the parts';
      else if (streamId(checksum) !== sid) this.error = 'stream ID does not match the message checksum';
      else {
        const message = framed.slice(PREFIX_LEN, end);
        if (crc32(message) !== checksum) this.error = 'checksum mismatch'; else this.result = message;
      }
    }
  }

  // ---------------------------------------------------------------- BBQr (Coinkite), for comparison
  // Header: 'B$', encoding (H hex, 2 Base32, Z zlib then Base32), file type, part count and part index
  // in two base-36 digits each. Parts are a plain loop; there is no per-part checksum.
  const B36 = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ';
  const b36 = n => B36[Math.floor(n / 36)] + B36[n % 36];
  const BBQR_MAX_PARTS = 1295;
  class BBQrEncoder {
    // Base32 encoding; every part but the last carries a multiple of 5 bytes, as the spec requires.
    constructor(typeCode, raw, maxBytes) {
      this.typeCode = typeCode;
      this.message = raw;
      this.fragLen = Math.max(5, Math.floor(maxBytes / 5) * 5);
      const text = base32Encode(raw).toUpperCase(), per = this.fragLen * 8 / 5;
      this.chunks = [];
      for (let o = 0; o < text.length; o += per) this.chunks.push(text.slice(o, o + per));
      if (!this.chunks.length) this.chunks.push('');
      this.seqLen = this.chunks.length;
      if (this.seqLen > BBQR_MAX_PARTS) throw new Error('BBQr is limited to 1,295 parts: raise the fragment size');
    }
    part(k) {
      const i = (k - 1) % this.seqLen;
      return 'B$2' + this.typeCode + b36(this.seqLen) + b36(i) + this.chunks[i];
    }
    single() { return this.part(1); }
  }
  class BBQrDecoder {
    constructor() {
      this.header = null; this.params = null;
      this.simple = new Map(); this.repairs = new Map();
      this.result = null; this.error = null; this.inflating = null;
      this.formats = new Set();
    }
    isComplete() { return this.result !== null || this.error !== null || this.inflating !== null; }
    progress() { return this.params ? (this.isComplete() ? 1 : this.simple.size / this.params[0]) : 0; }
    receivePart(text) {
      if (this.isComplete()) return { ok: false, reason: 'complete' };
      const t = text.toUpperCase();
      if (!t.startsWith('B$') || t.length < 8) return { ok: false, reason: 'not BBQr' };
      const enc = t[2], counts = t.slice(4, 8);
      if (!'H2Z'.includes(enc)) return { ok: false, reason: 'unknown BBQr encoding' };
      if (!/^[0-9A-Z]{4}$/.test(counts)) return { ok: false, reason: 'bad BBQr header' };
      const total = parseInt(counts.slice(0, 2), 36), idx = parseInt(counts.slice(2), 36);
      if (total < 1 || idx >= total) return { ok: false, reason: 'bad BBQr part number' };
      if (this.header === null) { this.header = t.slice(0, 6); this.params = [total, 0, 0, 0]; }
      else if (t.slice(0, 6) !== this.header) return { ok: false, reason: 'other BBQr series' };
      const body = t.slice(8), info = { ok: true, kind: 'bbqr', num: idx + 1, seqLen: total };
      this.formats.add('BBQr');
      if (this.simple.has(idx)) return this.simple.get(idx).data === body ? info : { ok: false, reason: 'conflicting duplicate' };
      this.simple.set(idx, { data: body });
      if (this.simple.size === total) this.finish();
      return info;
    }
    finish() {
      const [total] = this.params, enc = this.header[2];
      try {
        const parts = [];
        for (let i = 0; i < total; i++) {
          const p = this.simple.get(i).data;
          parts.push(enc === 'H' ? fromHex(p) : base32Decode(p));
        }
        const raw = concat(...parts);
        this.params[3] = parts[0].length;
        if (enc === 'Z') {
          this.inflating = BBQrDecoder.inflate(raw).then(out => { this.result = out; this.params[1] = out.length; },
                                                         e => { this.error = 'decompression failed: ' + e.message; });
        } else { this.result = raw; this.params[1] = raw.length; }
      } catch (e) { this.error = e.message; }
    }
  }
  BBQrDecoder.inflate = async raw => {        // raw deflate (zlib wbits=-10)
    const out = new Blob([raw]).stream().pipeThrough(new DecompressionStream('deflate-raw'));
    return new Uint8Array(await new Response(out).arrayBuffer());
  };

  const api = {
    concat, u32be, toHex, fromHex, equalBytes, crc32, sha256, utf8,
    bytewordsEncode, bytewordsDecode, base32Encode, base32Decode, payloadEncode, payloadDecode,
    encodePart, decodePart, cborBytes, Xoshiro256, makeMessage, chooseFragments,
    findNominalFragmentLength, partition, GF_EXP, GF_LOG, gfMul, gfInv, cauchy, partPoint, frameMessage, streamId, fragmentLength,
    toSymbols, fromSymbols, cauchyInverse, UR2Encoder, UR3Encoder, parse, Decoder, MAX_SEQ_LEN, MAX_PART_NUM, CODE_LETTER,
    BBQrEncoder, BBQrDecoder, BBQR_MAX_PARTS,
  };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.URCodec = api;
})(typeof self !== 'undefined' ? self : this);
