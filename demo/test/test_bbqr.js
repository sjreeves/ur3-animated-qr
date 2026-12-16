// BBQr checks: Coinkite's real scanned series, round trips, part sizes, and the part limit.
// Run: node test/test_bbqr.js (from demo/). Uses BBQr's test_data/real-scan.txt if present.
'use strict';
const fs = require('fs'), zlib = require('zlib'), path = require('path');
const U = require('../ur3codec.js');
U.BBQrDecoder.inflate = async raw => new Uint8Array(zlib.inflateRawSync(raw));
let passed = 0;
const check = (c, w) => { if (!c) throw new Error('FAIL: ' + w); passed++; };
(async () => {
  const scan = process.argv[2] || path.join(__dirname, 'bbqr-real-scan.txt');
  const lines = fs.readFileSync(scan, 'utf8').split('\n').map(l => l.trim()).filter(Boolean);
  const d = new U.BBQrDecoder();
  for (const l of lines) { d.receivePart(l); if (d.isComplete()) break; }
  await d.inflating;
  const text = Buffer.from(d.result).toString('utf8');
  check(d.header[3] === 'U' && text.includes('Zlib compressed') && text.includes('PSBT'), 'real scan (zlib)');
  for (const n of [1, 4, 5, 6, 99, 1000, 5001]) {
    for (const frag of [5, 7, 30, 101]) {
      const raw = U.makeMessage(n, 'bbqr' + n);
      const e = new U.BBQrEncoder('B', raw, frag), dd = new U.BBQrDecoder();
      for (let k = 1; k <= e.seqLen; k++) {
        const p = e.part(k);
        check(/^B\$2B[0-9A-Z]{4}[A-Z2-7]*$/.test(p), 'part format');
        if (k < e.seqLen) check((p.length - 8) * 5 / 8 === e.fragLen && e.fragLen % 5 === 0, 'full parts are a multiple of 5 bytes');
      }
      for (let k = e.seqLen; k >= 1; k--) dd.receivePart(e.part(k + 7 * e.seqLen));
      check(dd.result && U.equalBytes(dd.result, raw), 'round trip ' + n + '/' + frag);
    }
  }
  let threw = false;
  try { new U.BBQrEncoder('B', new Uint8Array(1296 * 5), 5); } catch (e) { threw = true; }
  check(threw, '1,295-part limit');
  check(!new U.BBQrEncoder('B', new Uint8Array(1295 * 5), 5).part(1).includes('undefined'), 'exactly 1,295 parts allowed');
  const hx = new U.BBQrDecoder();
  check(hx.receivePart('B$HP0100' + 'DEADBEEF').ok && U.toHex(hx.result) === 'deadbeef', 'hex encoding');
  console.log('all ' + passed + ' BBQr checks passed');
})().catch(e => { console.error(e.message); process.exit(1); });
