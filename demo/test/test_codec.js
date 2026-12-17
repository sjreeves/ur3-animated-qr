// Checks ur3codec.js against the Python reference. Run: node test/test_codec.js (from /home/claude/urdemo)
'use strict';
const fs = require('fs');
const crypto = require('crypto');
const U = require('../ur3codec.js');
const V3 = JSON.parse(fs.readFileSync(__dirname + '/test-vectors-ur3.json'));
const V1 = JSON.parse(fs.readFileSync(__dirname + '/test-vectors.json'));
const PY = JSON.parse(fs.readFileSync(__dirname + '/py_streams.json'));
let passed = 0;
function check(cond, what) { if (!cond) throw new Error('FAIL: ' + what); passed++; }

// SHA-256 against Node's
for (const n of [0, 1, 55, 56, 63, 64, 65, 1000, 70000]) {
  const b = crypto.randomBytes(n);
  check(U.toHex(U.sha256(b)) === crypto.createHash('sha256').update(b).digest('hex'), 'sha256 ' + n);
}
// CRC-32 against zlib
check(U.crc32(U.utf8('123456789')) === 0xCBF43926, 'crc32 check value');

// GF vectors
const g = V1.gf;
check(U.GF_EXP[15] === g.exp_15 && U.GF_EXP[16] === g.exp_16, 'GF exp');
check(U.gfMul(0x1234, 0x5678) === g.mul_1234_5678, 'gf_mul');
check(U.gfInv(2) === g.inv_0002 && U.gfInv(0x1234) === g.inv_1234, 'gf_inv');
check(U.cauchy(9, 0) === g.cauchy_9_0 && U.cauchy(9, 1) === g.cauchy_9_1 && U.cauchy(9, 8) === g.cauchy_9_8, 'cauchy');

// Base32 and points
for (const [raw, text] of V3.base32) {
  check(U.base32Encode(U.fromHex(raw)) === text, 'base32 encode ' + raw);
  check(U.toHex(U.base32Decode(text.toUpperCase())) === raw, 'base32 decode ' + text);
}
for (const bad of ['M', 'MZX', 'MZXW6Y', 'MZ', 'MZXR', 'MY1', 'MY0', 'MY8', 'MY=']) {
  let threw = false;
  try { U.base32Decode(bad); } catch (e) { threw = true; }
  check(threw, 'base32 rejects ' + bad);
}

// Small UR3 vectors (the bc-ur message)
const msg = U.concat(new Uint8Array([0x59, 0x01, 0x00]), U.makeMessage(256));
const s = V3.small;
check(U.toHex(U.sha256(msg)) === s.message_cbor_sha256, 'make_message');
const e3 = new U.UR3Encoder('bytes', msg, 30);
check(e3.seqLen === s.seqLen && e3.fragLen === s.fragmentLen && e3.checksum === s.checksum && e3.streamId === s.streamID, 'small params');
check(U.toHex(U.frameMessage(msg).slice(0, 8)) === s.prefix_hex, 'small prefix');
check(U.toHex(e3.partBytes(1)) === s.part_1_bytes_hex && U.toHex(e3.partBytes(10)) === s.part_10_bytes_hex, 'small part bytes');
s.stream_first_12.forEach((p, i) => check(e3.part(i + 1) === p, 'small stream part ' + (i + 1)));
let d = new U.Decoder();
for (const p of s.decode_from) d.receivePart(p);
check(d.result && U.equalBytes(d.result, msg), 'small decode_from');

// UR2: bc-ur's own expected parts (fixed-rate and mixed)
const e2 = new U.UR2Encoder('bytes', msg, 30);
V1.small.stream_first_14.slice(0, 9).forEach((p, i) => check(e2.part(i + 1) === p, 'UR2 fixed part ' + (i + 1)));
PY.ur2_bcur_first_30.forEach((p, i) => check(e2.part(i + 1) === p, 'UR2 bc-ur part ' + (i + 1)));

// Larger streams, exact strings
const big = U.fromHex(PY.big_hex);
const b2 = new U.UR2Encoder('crypto-psbt', big, 100), b3 = new U.UR3Encoder('crypto-psbt', big, 100);
const nums2 = [...Array(60).keys()].map(i => i + 1).concat([100, 500, 4000]);
PY.ur2_5000_parts.forEach((p, i) => check(b2.part(nums2[i]) === p, 'UR2 5000 part ' + nums2[i]));
const nums3 = nums2.concat([65000]);
PY.ur3_5000_parts.forEach((p, i) => check(b3.part(nums3[i]) === p, 'UR3 5000 part ' + nums3[i]));

// Large UR3 vectors
const L = V3.large;
const lm = U.concat(new Uint8Array([0x59, 0x27, 0x10]), U.makeMessage(10000));
const le = new U.UR3Encoder('bytes', lm, 30);
const n = le.seqLen;
check(n === L.seqLen && le.fragLen === L.fragmentLen && le.checksum === L.checksum, 'large params');
check(le.part(1) === L.part_1 && le.part(n + 1) === L.part_N_plus_1 && le.part(n + 400) === L.part_N_plus_400, 'large parts');
const cbors = [];
for (let k = 1; k <= n + 400; k++) cbors.push(le.partBytes(k));
check(U.toHex(U.sha256(U.concat(...cbors))) === L.sha256_of_bytes_parts_1_to_N_plus_400, 'large sha256 of parts');
d = new U.Decoder();
let missed = 0, k = 0;
while (!d.isComplete()) {
  k++;
  if (k <= n && k % 7 === 0) { missed++; continue; }
  d.receivePart(le.part(k));
}
check(d.result && U.equalBytes(d.result, lm) && k - n === missed && missed === L.decode_every_7th_missing.missing, 'large decode');

// Python-encoded lossy streams: the JS decoder must finish on exactly the last part Python needed
for (const [t, L2] of PY.lossy.entries()) {
  const m = U.fromHex(L2.message_hex);
  const dd = new U.Decoder();
  L2.parts.forEach((p, i) => {
    const before = dd.isComplete();
    dd.receivePart(p);
    if (i < L2.parts.length - 1) check(!dd.isComplete() || before, 'lossy ' + t + ' finished early');
  });
  check(dd.result && U.equalBytes(dd.result, m), 'lossy ' + t + ' ' + L2.fmt);
}

// JS-encoded streams for the Python decoder
const out = [];
let seed = 1;
const rnd = () => (seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648;
for (let t = 0; t < 10; t++) {
  const len = [400, 1500, 6000][t % 3], frag = [23, 50, 99][t % 3];
  const m = U.cborBytes(U.makeMessage(len, 'J' + t));
  const fmt = t % 2 ? 'ur2' : 'ur3';
  const enc = fmt === 'ur2' ? new U.UR2Encoder('bytes', m, frag) : new U.UR3Encoder('bytes', m, frag);
  const dec = new U.Decoder(), parts = [];
  let kk = Math.floor(rnd() * 15);
  while (!dec.isComplete()) {
    kk++;
    if (rnd() < 0.25) continue;
    const p = enc.part(kk);
    parts.push(p);
    dec.receivePart(p);
  }
  check(U.equalBytes(dec.result, m), 'js roundtrip ' + t);
  out.push({ fmt, message_hex: U.toHex(m), parts });
}
fs.writeFileSync(__dirname + '/js_streams.json', JSON.stringify(out));

// Rejects
const good = b3.part(b3.seqLen + 2);
const bad = [good.slice(0, -1), good.replace('/r/', '/'), good.replace('/r/', '/r5-9/'), good.replace('/r/', '/s/'), 'ur:bytes/r/aaaa', 'hello'];
for (const p of bad) check(!new U.Decoder().receivePart(p).ok, 'reject ' + p.slice(0, 30));
const dl = new U.Decoder();
check(dl.receivePart(good).ok && !dl.receivePart(good).ok, 'duplicate repair part rejected');

console.log('all ' + passed + ' checks passed');
