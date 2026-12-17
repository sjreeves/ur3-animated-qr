{
  const U = self.URCodec;
  const $ = id => document.getElementById(id);
  const store = {
    get(k, d) { try { const v = localStorage.getItem('ur3demo.' + k); return v === null ? d : JSON.parse(v); } catch (e) { return d; } },
    set(k, v) { try { localStorage.setItem('ur3demo.' + k, JSON.stringify(v)); } catch (e) { /* storage unavailable */ } },
  };
  const num = (n, d = 0) => Number(n).toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d });
  const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const facts = (el, list) => { el.innerHTML = list.map(([k, v]) => '<div><dt>' + esc(k) + '</dt><dd>' + esc(v) + '</dd></div>').join(''); };
  const FMT = { loop: 'Loop', ur2: 'UR2 fountain', ur3: 'UR3 repair', bbqr: 'BBQr loop' };
  const ALL_FMTS = ['loop', 'bbqr', 'ur2', 'ur3'];
  const COLOR = { loop: 'var(--c-loop)', ur2: 'var(--c-ur2)', ur3: 'var(--c-ur3)', bbqr: 'var(--c-bbqr)' };
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  function mulberry32(a) {
    return () => { a |= 0; a = (a + 0x6D2B79F5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
  }

  // ------------------------------------------------------------------ QR helpers
  function makeQR(text, type, ecl) {
    const qr = qrcode(type, ecl);
    qr.addData(text, 'Alphanumeric');
    qr.make();
    return qr;
  }
  const qrVersion = qr => (qr.getModuleCount() - 17) / 4;
  function drawQR(canvas, qr, px, quiet = 4) {
    const n = qr.getModuleCount(), total = n + 2 * quiet;
    const m = Math.max(1, Math.floor(px / total)), size = m * total;
    if (canvas.width !== size) { canvas.width = size; canvas.height = size; }
    const ctx = canvas.getContext('2d');
    ctx.fillStyle = '#fff';
    ctx.fillRect(0, 0, size, size);
    ctx.fillStyle = '#000';
    for (let r = 0; r < n; r++) for (let c = 0; c < n; c++) if (qr.isDark(r, c)) ctx.fillRect((c + quiet) * m, (r + quiet) * m, m, m);
    return m;
  }
  function partText(enc, fmt, k) {
    if (enc.seqLen === 1) return enc.single();
    return enc.part(fmt === 'loop' ? ((k - 1) % enc.seqLen) + 1 : k);
  }
  // BBQr sends the raw message (no CBOR wrapper); `raw` defaults to the bytes given.
  function bbqrFileType(type, isText) { return isText ? 'U' : /psbt/.test(type) ? 'P' : 'B'; }
  function makeEncoder(fmt, type, cbor, maxFrag, raw, isText) {
    if (fmt === 'bbqr') return new U.BBQrEncoder(bbqrFileType(type, isText), raw || cbor, maxFrag);
    const minFrag = Math.min(10, maxFrag);
    return fmt === 'ur3' ? new U.UR3Encoder(type, cbor, maxFrag, minFrag) : new U.UR2Encoder(type, cbor, maxFrag, minFrag);
  }
  function lockVersion(enc, fmt, ecl) {        // the QR version that holds the longest part the stream will show
    const sample = enc.seqLen === 1 || fmt === 'bbqr' ? enc.single() : partText(enc, fmt, fmt === 'loop' ? enc.seqLen : Math.max(20 * enc.seqLen, 999));
    return qrVersion(makeQR(sample.toUpperCase(), 0, ecl));
  }
  let detectorPromise = null;
  function nativeDetector() {
    if (!detectorPromise) detectorPromise = (async () => {
      if (!('BarcodeDetector' in self)) return null;
      try {
        const f = await BarcodeDetector.getSupportedFormats();
        return f.includes('qr_code') ? new BarcodeDetector({ formats: ['qr_code'] }) : null;
      } catch (e) { return null; }
    })();
    return detectorPromise;
  }
  async function pickReader(choice) {           // -> {name, native}
    const det = choice === 'jsqr' ? null : await nativeDetector();
    if (choice === 'native' && !det) return { name: 'jsQR (built-in reader unavailable)', det: null };
    return det ? { name: "Browser's built-in", det } : { name: 'jsQR', det: null };
  }
  function jsqrRead(ctx, w, h) {
    const img = ctx.getImageData(0, 0, w, h);
    const r = jsQR(img.data, w, h, { inversionAttempts: 'dontInvert' });
    return r ? [r.data] : [];
  }

  // ------------------------------------------------------------------ views
  const VIEWS = ['send', 'receive', 'test'];
  function show(v) {
    if (!VIEWS.includes(v)) v = 'send';
    for (const x of VIEWS) { $('v-' + x).hidden = x !== v; $('t-' + x).setAttribute('aria-selected', String(x === v)); }
    if (v !== 'send') pauseSend();
    if (v !== 'receive') stopCamera();
    if (v === 'send') drawCurrent();
  }
  for (const x of VIEWS) $('t-' + x).addEventListener('click', () => { history.replaceState(null, '', '#' + x); show(x); });
  window.addEventListener('hashchange', () => show(location.hash.slice(1)));

  // ------------------------------------------------------------------ sender
  const S = { enc: null, fmt: 'ur3', ecl: 'L', type: 1, period: 200, scale: 1, k: 0, cur: null, next: null, running: false, nextAt: 0, shown: [], wake: null, msgInfo: [] };
  const sendIds = ['s-fmt', 's-period', 's-frag', 's-ecl', 's-scale', 's-type', 's-src', 's-size', 's-seed', 's-text'];
  const saved = store.get('send', {});
  for (const id of sendIds) if (saved[id] !== undefined) $(id).value = saved[id];
  let fileBytes = null;

  function srcFields() {
    const src = $('s-src').value;
    $('l-size').hidden = $('l-seed').hidden = src !== 'test';
    $('l-text').hidden = src !== 'text';
    $('l-file').hidden = src !== 'file';
  }
  $('s-src').addEventListener('change', srcFields);
  $('s-file').addEventListener('change', async () => {
    const f = $('s-file').files[0];
    fileBytes = f ? new Uint8Array(await f.arrayBuffer()) : null;
    applySend();
  });

  function frameFor(k) {
    const text = partText(S.enc, S.fmt, k).toUpperCase();
    let qr;
    try { qr = makeQR(text, S.type, S.ecl); } catch (e) { qr = makeQR(text, 0, S.ecl); S.type = Math.max(S.type, qrVersion(qr)); }
    return { k, text, qr };
  }
  function stagePx() {
    const st = $('s-stage'), dpr = self.devicePixelRatio || 1;
    const full = document.fullscreenElement === st;
    const w = full ? innerWidth : st.clientWidth - 28;
    const h = full ? innerHeight - 90 : Math.max(240, innerHeight * 0.68);
    return Math.floor(Math.min(w, h) * S.scale * dpr);
  }
  function drawCurrent() {
    if (!S.cur || $('v-send').hidden) return;
    const c = $('s-qr');
    drawQR(c, S.cur.qr, stagePx());
    c.style.width = c.width / (self.devicePixelRatio || 1) + 'px';
  }
  function sendBar() {
    const now = performance.now();
    S.shown = S.shown.filter(t => now - t < 2000);
    const fps = S.shown.length > 1 ? (S.shown.length - 1) / ((S.shown[S.shown.length - 1] - S.shown[0]) / 1000) : 0;
    const t = S.cur.text, label = S.enc.seqLen === 1 ? 'single part'
      : S.fmt === 'bbqr' ? (parseInt(t.slice(6, 8), 36) + 1) + ' of ' + parseInt(t.slice(4, 6), 36) + ' (' + t.slice(0, 8) + ')'
      : S.fmt === 'ur3' ? (() => { const p = U.parse(t); return p.num + ' of ' + p.seqLen + (p.num > p.seqLen ? ' (repair)' : ''); })() : t.split('/')[1].toLowerCase();
    $('s-bar').innerHTML = '<span>Frame <b>' + num(S.cur.k) + '</b></span><span>Part <b>' + esc(label) + '</b></span>' +
      '<span>QR <b>' + qrVersion(S.cur.qr) + '-' + S.ecl + '</b></span><span><b>' + num(S.cur.text.length) + '</b> characters</span>' +
      '<span><b>' + (S.running ? num(fps, 1) : '0') + '</b> frames/s</span>';
  }
  function showFrame(f) { S.cur = f; drawCurrent(); sendBar(); }
  function tick(now) {
    if (!S.running) return;
    if (now >= S.nextAt) {
      showFrame(S.next);
      S.shown.push(now);
      S.nextAt += S.period;
      if (S.nextAt < now) S.nextAt = now + S.period;
      S.next = frameFor(S.cur.k + 1);
    }
    requestAnimationFrame(tick);
  }
  async function startSend() {
    if (!S.enc) return;
    if ($('phone-dlg').open) $('phone-dlg').close();
    S.running = true;
    $('s-go').textContent = 'Pause';
    S.nextAt = performance.now();
    requestAnimationFrame(tick);
    try { if (navigator.wakeLock) S.wake = await navigator.wakeLock.request('screen'); } catch (e) { S.wake = null; }
  }
  function pauseSend() {
    S.running = false;
    $('s-go').textContent = 'Start';
    if (S.wake) { S.wake.release().catch(() => {}); S.wake = null; }
    if (S.cur && S.enc) sendBar();
  }
  function applySend() {
    const vals = {};
    for (const id of sendIds) vals[id] = $(id).value;
    store.set('send', vals);
    $('s-err').textContent = '';
    const wasRunning = S.running;
    pauseSend();
    try {
      const src = vals['s-src'];
      let msg;
      if (src === 'test') msg = U.makeMessage(Math.max(1, Math.min(200000, parseInt(vals['s-size'], 10) || 1)), vals['s-seed']);
      else if (src === 'text') msg = U.utf8(vals['s-text']);
      else msg = fileBytes || new Uint8Array(0);
      if (!msg.length) throw new Error(src === 'file' ? 'Choose a file to send.' : 'The message is empty.');
      const cbor = U.cborBytes(msg);
      S.fmt = vals['s-fmt'];
      S.ecl = vals['s-ecl'];
      S.period = Math.max(17, parseInt(vals['s-period'], 10) || 200);
      S.scale = Math.max(0.2, Math.min(1, (parseInt(vals['s-scale'], 10) || 100) / 100));
      S.enc = makeEncoder(S.fmt, vals['s-type'].trim().toLowerCase(), cbor, Math.max(1, parseInt(vals['s-frag'], 10) || 100), msg, src === 'text');
      S.type = lockVersion(S.enc, S.fmt, S.ecl);
      S.next = frameFor(1);
      showFrame(S.next);
      S.next = frameFor(2);
      S.msgLen = msg.length;
      S.sha = U.toHex(U.sha256(S.fmt === 'bbqr' ? msg : cbor));
      applySendFacts();
      if (wasRunning) startSend();
    } catch (e) {
      S.enc = null;
      $('s-err').textContent = e.message;
    }
  }
  function applySendFacts() {
      facts($('s-facts'), [
        ['Message', num(S.msgLen) + ' B'], ['Fragments (seqLen)', num(S.enc.seqLen)], ['Fragment', num(S.enc.fragLen) + ' B'],
        ['QR version', S.type + '-' + S.ecl], ['Frame period', num(S.period) + ' ms'], ['One pass', num(S.enc.seqLen * S.period / 1000, 1) + ' s'],
        [S.fmt === 'bbqr' ? 'SHA-256 of the data sent' : 'SHA-256 of the UR body', S.sha.slice(0, 16)],
      ]);
  }
  $('s-go').addEventListener('click', () => (S.running ? pauseSend() : startSend()));
  $('s-restart').addEventListener('click', () => { if (!S.enc) return; S.next = frameFor(1); showFrame(S.next); S.next = frameFor(2); if (S.running) S.nextAt = performance.now() + S.period; });
  $('s-apply').addEventListener('click', applySend);
  for (const id of ['s-fmt', 's-ecl', 's-src', 's-frag', 's-type', 's-size', 's-seed']) $(id).addEventListener('change', () => { if ($('s-src').value !== 'file' || fileBytes) applySend(); });
  $('s-period').addEventListener('change', () => {
    S.period = Math.max(17, parseInt($('s-period').value, 10) || 200);
    const vals = store.get('send', {}); vals['s-period'] = $('s-period').value; store.set('send', vals);
    if (S.enc) applySendFacts();
  });
  $('s-scale').addEventListener('change', () => {
    S.scale = Math.max(0.2, Math.min(1, (parseInt($('s-scale').value, 10) || 100) / 100));
    const vals = store.get('send', {}); vals['s-scale'] = $('s-scale').value; store.set('send', vals);
    drawCurrent();
  });
  $('s-full').addEventListener('click', async () => {
    try { if (document.fullscreenElement) await document.exitFullscreen(); else await $('s-stage').requestFullscreen(); } catch (e) { $('s-err').textContent = 'Full screen is not available here.'; }
  });
  document.addEventListener('fullscreenchange', drawCurrent);
  const stageWatch = new ResizeObserver(drawCurrent);
  stageWatch.observe($('s-stage'));
  document.addEventListener('keydown', e => {
    if (e.code === 'Space' && !$('v-send').hidden && !/INPUT|TEXTAREA|SELECT|BUTTON/.test(e.target.tagName)) { e.preventDefault(); S.running ? pauseSend() : startSend(); }
  });

  // ------------------------------------------------------------------ receiver
  const R = { stream: null, reader: null, dec: null, busy: false, done: false, runs: store.get('runs', []), cam: '', timer: 0, exposureMs: null, hasRvfc: false };
  const recvIds = ['r-res', 'r-fps', 'r-reader', 'r-scanw'];
  const rsaved = store.get('recv', {});
  for (const id of recvIds) if (rsaved[id] !== undefined) $(id).value = rsaved[id];
  const scanCanvas = document.createElement('canvas');
  const scanCtx = scanCanvas.getContext('2d', { willReadFrequently: true });

  function resetScan() {
    Object.assign(R, {
      dec: new U.Decoder(), done: false, firstAt: null, doneAt: null, lastText: '', reads: 0, repeats: 0, rejects: 0, lastReason: '',
      distinct: new Set(), offset: 0, minU: null, maxU: null, attempts: 0, decodeMs: 0, camFrames: 0, skipped: 0, camT0: performance.now(), sawMixed: false,
      qrScans: 0, newScans: 0, base: null, failAt: 0,   // base: counters at the first part read, so rates cover the transfer only
    });
    const fc = $('r-fail');
    fc.getContext('2d').clearRect(0, 0, fc.width, fc.height);
    $('r-fail-note').textContent = 'None yet.';
    $('r-result').innerHTML = '';
    $('r-prog').style.width = '0';
    drawMap();
    recvFacts();
  }
  function recvFacts() {
    const now = R.doneAt || performance.now();
    const p = R.dec.params;
    const b = R.base, secs = b ? (now - R.firstAt) / 1000 : 0;
    const scans = b ? R.attempts - b.attempts : 0, qr = b ? R.qrScans - b.qrScans : 0, fresh = b ? R.newScans - b.newScans : 0;
    const camFps = b && R.hasRvfc && secs > 0 ? (R.camFrames - b.camFrames) / secs : null;
    facts($('r-facts'), [
      ['Format', fmtName()], ['Fragments (seqLen)', p ? num(p[0]) : '–'],
      ['Progress', p ? num(100 * R.dec.progress()) + '%' : '–'], ['Time', R.firstAt !== null ? num((now - R.firstAt) / 1000, 1) + ' s' : '–'],
      ['Distinct parts', num(R.distinct.size)], ['Frames shown', R.minU !== null ? num(R.maxU - R.minU + 1) : '–'],
      ['Camera frames per second', camFps !== null ? num(camFps, 1) : '–'],
      ['Scans per second', secs > 0 ? num(scans / secs, 1) : '–'], ['Read time', R.attempts ? num(R.decodeMs / R.attempts, 1) + ' ms' : '–'],
      ['Scans that read a QR code', scans ? num(100 * qr / scans) + '%' : '–'], ['Scans that gave a new part', scans ? num(100 * fresh / scans) + '%' : '–'],
      ['Rejected', R.rejects ? num(R.rejects) + ' (' + R.lastReason + ')' : '0'],
    ]);
  }
  function fmtName() {
    const f = R.dec.formats;
    if (!f.size) return '–';
    if (f.has('BBQr')) return 'BBQr loop';
    if (f.has('single')) return 'Single part';
    if (f.has('UR3') && f.has('UR2')) return 'UR2 and UR3';
    if (f.has('UR3')) return 'UR3 repair';
    return R.offset > 0 ? 'Loop' : R.sawMixed ? 'UR2 fountain' : 'UR2';
  }
  function drawMap() {
    const c = $('r-map'), dpr = self.devicePixelRatio || 1;
    const w = Math.max(1, Math.floor(c.clientWidth * dpr)), h = Math.floor(56 * dpr);
    if (c.width !== w || c.height !== h) { c.width = w; c.height = h; }
    const ctx = c.getContext('2d');
    ctx.fillStyle = '#0e173a';
    ctx.fillRect(0, 0, w, h);
    const p = R.dec && R.dec.params;
    if (!p) return;
    const n = p[0], known = R.done && R.dec.result ? null : R.dec.simple;
    const cols = Math.min(n, Math.max(1, Math.floor(w / 3))), rows = Math.ceil(n / cols);
    const cw = w / cols, ch = h / rows;
    ctx.fillStyle = getComputedStyle(document.documentElement).getPropertyValue('--acc').trim() || '#4fc1c6';
    for (let i = 0; i < n; i++) if (!known || known.has(i)) ctx.fillRect((i % cols) * cw, Math.floor(i / cols) * ch, Math.max(1, cw - (cw > 4 ? 1 : 0)), Math.max(1, ch - (ch > 4 ? 1 : 0)));
    const held = R.dec.repairs.size;
    $('r-bar').innerHTML = '<span>Fragments known <b>' + num(known ? known.size : n) + '</b> of <b>' + num(n) + '</b></span>' + (held ? '<span>Repair parts held <b>' + num(held) + '</b></span>' : '');
  }
  function handleText(t) {
    if (t === R.lastText) { R.repeats++; return; }
    R.lastText = t;
    R.reads++;
    const now = performance.now();
    if (/^B\$/i.test(t) !== (R.dec instanceof U.BBQrDecoder)) {   // first part decides which decoder reads the stream
      if (R.dec.params) { R.rejects++; R.lastReason = 'other format'; return; }
      R.dec = /^B\$/i.test(t) ? new U.BBQrDecoder() : new U.Decoder();
    }
    const res = R.dec.receivePart(t);
    if (!res.ok) { R.rejects++; R.lastReason = res.reason; return; }
    if (R.firstAt === null) {
      R.firstAt = now;            // the scan that read this part counts as the first of the transfer
      R.base = { attempts: R.attempts - 1, qrScans: R.qrScans - 1, newScans: R.newScans, camFrames: R.camFrames };
    }
    const before = R.distinct.size;
    R.distinct.add(res.kind + ':' + res.num);
    if (R.distinct.size > before && !R.scanGaveNew) { R.scanGaveNew = true; R.newScans++; }   // counted before a finish can record the run
    if (res.kind === 'mixed') R.sawMixed = true;
    if (res.kind !== 'single') {
      let u = res.num + R.offset;
      if (R.maxU !== null && (res.kind === 'fixed' || res.kind === 'bbqr') && u < R.maxU - res.seqLen / 2) { R.offset += res.seqLen; u += res.seqLen; }
      if (R.minU === null) R.minU = u;
      R.maxU = Math.max(R.maxU === null ? u : R.maxU, u);
    } else { R.minU = R.maxU = 1; }
    $('r-prog').style.width = 100 * R.dec.progress() + '%';
    drawMap();
    if (R.dec.isComplete() && !R.done) {
      R.done = true;              // finish time is taken after the last part has been processed
      if (R.dec.inflating) R.dec.inflating.then(() => finishScan(performance.now())); else finishScan(performance.now());
    }
  }
  function finishScan(now) {
    R.done = true;
    R.doneAt = now;
    const d = R.dec, ok = d.result !== null, p = d.params || [1, ok ? d.result.length : 0, 0, ok ? d.result.length : 0];
    const span = R.maxU - R.minU + 1;
    const run = {
      when: new Date().toLocaleTimeString(), format: fmtName(), seqLen: p[0], fragment: p[3], bytes: ok ? d.result.length : 0,
      ok, sha: ok ? U.toHex(U.sha256(d.result)).slice(0, 16) : '', seconds: +((now - R.firstAt) / 1000).toFixed(2),
      framesShown: span, perFrameNeeded: +(span / p[0]).toFixed(3),
      periodMs: span > 1 ? Math.round((now - R.firstAt) / (span - 1)) : '', parts: R.distinct.size,
      readMs: R.attempts ? +(R.decodeMs / R.attempts).toFixed(1) : 0, reader: R.reader ? R.reader.name : '', camera: R.camLabel || '',
    };
    const b = R.base || { attempts: 0, qrScans: 0, newScans: 0, camFrames: R.camFrames }, secs = (now - R.firstAt) / 1000;
    Object.assign(run, {
      scans: R.attempts - b.attempts, qrScans: R.qrScans - b.qrScans, newScans: R.newScans - b.newScans,
      camFps: R.hasRvfc && secs > 0 ? +((R.camFrames - b.camFrames) / secs).toFixed(1) : '',
      exposureMs: R.exposureMs !== null ? R.exposureMs : '',
    });
    R.runs.unshift(run);
    R.runs = R.runs.slice(0, 50);
    store.set('runs', R.runs);
    $('r-prog').style.width = '100%';
    drawMap();
    recvFacts();
    $('r-result').innerHTML = '<div class="result' + (ok ? '' : ' bad') + '"><b>' + (ok ? 'Message received' : 'Failed: ' + esc(d.error)) + '</b><br>' +
      (ok ? (d instanceof U.BBQrDecoder ? num(run.bytes) + ' bytes, all parts joined (BBQr has no checksum). SHA-256 of the data <span class="mono">'
        : num(run.bytes) + '-byte UR body, checksum verified. SHA-256 of the UR body <span class="mono">') + run.sha + '</span>, which should match the sender.<br>' : '') +
      num(run.seconds, 1) + ' s; ' + num(run.framesShown) + ' frames shown for ' + num(run.seqLen) + ' fragments (' + num(run.perFrameNeeded, 2) + ' per fragment)' +
      (run.periodMs !== '' ? '; the sender showed a frame about every ' + num(run.periodMs) + ' ms' : '') + '.</div>';
    renderRuns();
  }
  const RUN_COLS = [['when', 'Time'], ['format', 'Format'], ['seqLen', 'seqLen'], ['fragment', 'Fragment'], ['seconds', 'Seconds'], ['framesShown', 'Frames shown'], ['perFrameNeeded', 'Per fragment'], ['periodMs', 'Sender ms per frame'], ['parts', 'Parts read'], ['scans', 'Scans'], ['qrScans', 'Scans with a QR'], ['newScans', 'Scans with a new part'], ['readMs', 'Read ms'], ['camFps', 'Camera fps measured'], ['exposureMs', 'Exposure ms'], ['reader', 'Reader'], ['camera', 'Camera'], ['ok', 'OK']];
  function renderRuns() {
    $('r-runs').innerHTML = '<thead><tr>' + RUN_COLS.map(c => '<th>' + c[1] + '</th>').join('') + '</tr></thead><tbody>' +
      (R.runs.length ? R.runs.map(r => '<tr>' + RUN_COLS.map(c => '<td>' + esc(typeof r[c[0]] === 'boolean' ? (r[c[0]] ? 'yes' : 'no') : r[c[0]] === undefined ? '' : r[c[0]]) + '</td>').join('') + '</tr>').join('')
        : '<tr><td colspan="' + RUN_COLS.length + '" class="dim">No scans yet. Start the camera and point it at a sender.</td></tr>') + '</tbody>';
  }
  async function scanOnce() {
    const v = $('r-video');
    if (!v.videoWidth) return;
    const t0 = performance.now();
    let texts = [], w = v.videoWidth, h = v.videoHeight;
    if (!R.reader.det) {          // jsQR reads a scaled copy
      const sw = parseInt($('r-scanw').value, 10) || v.videoWidth, scale = Math.min(1, sw / v.videoWidth);
      w = Math.round(v.videoWidth * scale); h = Math.round(v.videoHeight * scale);
    }
    if (scanCanvas.width !== w || scanCanvas.height !== h) { scanCanvas.width = w; scanCanvas.height = h; }
    scanCtx.drawImage(v, 0, 0, w, h);   // one capture: the reader and the failure snapshot see the same image
    if (R.reader.det) {
      try { texts = (await R.reader.det.detect(scanCanvas)).map(c => c.rawValue); } catch (e) { texts = []; }
    } else texts = jsqrRead(scanCtx, w, h);
    R.decodeMs += performance.now() - t0;
    R.attempts++;
    if (texts.length) R.qrScans++;
    R.scanGaveNew = false;
    for (const t of texts) if (!R.done) handleText(t);
    if (!texts.length && R.firstAt !== null && !R.done && t0 - R.failAt > 250) keepFailure(t0);
  }
  function keepFailure(t) {          // the last capture that read no QR code, during a transfer (at most 4 a second)
    R.failAt = t;
    const fc = $('r-fail'), scale = Math.min(1, 480 / scanCanvas.width);
    fc.width = Math.round(scanCanvas.width * scale); fc.height = Math.round(scanCanvas.height * scale);
    fc.getContext('2d').drawImage(scanCanvas, 0, 0, fc.width, fc.height);
    $('r-fail-note').textContent = 'Captured ' + num((t - R.firstAt) / 1000, 2) + ' s into the transfer. Two overlapping codes or a tear line means the camera caught a frame change.';
  }
  function frameLoop() {
    const v = $('r-video'), stream = R.stream;
    R.hasRvfc = !!v.requestVideoFrameCallback;   // then each call is one camera frame; otherwise a screen refresh
    const step = () => {
      if (R.stream !== stream) return;
      R.camFrames++;
      if (!R.busy && !R.done) { R.busy = true; scanOnce().finally(() => { R.busy = false; }); } else if (!R.done) R.skipped++;
      next();
    };
    const next = () => (v.requestVideoFrameCallback ? v.requestVideoFrameCallback(step) : requestAnimationFrame(step));
    next();
  }
  async function startCamera() {
    $('r-err').textContent = '';
    const vals = {};
    for (const id of recvIds) vals[id] = $(id).value;
    store.set('recv', vals);
    stopCamera();
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) { camBlocked('This browser offers this page no camera.'); return; }
    const [w, h] = vals['r-res'].split('x').map(Number);
    const video = { width: { ideal: w }, height: { ideal: h }, frameRate: { ideal: Number(vals['r-fps']) } };
    if ($('r-cam').value) video.deviceId = { exact: $('r-cam').value }; else video.facingMode = { ideal: 'environment' };
    try { R.stream = await navigator.mediaDevices.getUserMedia({ audio: false, video }); } catch (e) { camBlocked(e.name === 'NotAllowedError' ? 'Camera permission was refused.' : e.message); return; }
    const v = $('r-video');
    v.srcObject = R.stream;
    try { await v.play(); } catch (e) { /* autoplay of a muted stream normally succeeds */ }
    $('r-msg').hidden = true;
    const s = R.stream.getVideoTracks()[0].getSettings();
    R.camLabel = (s.width || '?') + '×' + (s.height || '?') + ' at ' + (s.frameRate ? num(s.frameRate) : '?') + ' fps';
    // The Image Capture spec gives exposureTime in units of 100 microseconds; most laptop browsers do not report it.
    R.exposureMs = typeof s.exposureTime === 'number' ? +(s.exposureTime / 10).toFixed(1) : null;
    if (R.exposureMs !== null) R.camLabel += ', exposure ' + num(R.exposureMs, 1) + ' ms' + (s.exposureMode ? ' (' + s.exposureMode + ')' : '');
    R.reader = await pickReader(vals['r-reader']);
    $('r-go').textContent = 'Stop camera';
    listCameras();
    resetScan();
    $('r-err').textContent = '';
    $('r-result').innerHTML = '<p class="note">Camera ' + esc(R.camLabel) + '. Reader: ' + esc(R.reader.name) + '.</p>';
    frameLoop();
    R.timer = setInterval(() => { if (!R.done) recvFacts(); }, 300);
  }
  function stopCamera() {
    if (R.stream) R.stream.getTracks().forEach(t => t.stop());
    R.stream = null;
    clearInterval(R.timer);
    $('r-video').srcObject = null;
    $('r-msg').hidden = false;
    $('r-go').textContent = 'Start camera';
  }
  function camBlocked(why) {
    const framed = self !== top;
    $('r-err').textContent = why + (framed ? ' Pages shown inside the claude.ai viewer cannot use the camera. Open ur3-demo.html directly in a browser to receive.' : '');
  }
  async function listCameras() {
    try {
      const devs = (await navigator.mediaDevices.enumerateDevices()).filter(d => d.kind === 'videoinput');
      const cur = $('r-cam').value;
      $('r-cam').innerHTML = '<option value="">Rear camera</option>' + devs.map((d, i) => '<option value="' + esc(d.deviceId) + '">' + esc(d.label || 'Camera ' + (i + 1)) + '</option>').join('');
      $('r-cam').value = cur;
    } catch (e) { /* camera list unavailable */ }
  }
  $('r-go').addEventListener('click', () => (R.stream ? stopCamera() : startCamera()));
  $('r-reset').addEventListener('click', () => { resetScan(); if (R.stream) $('r-result').innerHTML = ''; });
  $('r-cam').addEventListener('change', () => { if (R.stream) startCamera(); });
  for (const id of ['r-res', 'r-fps', 'r-reader']) $(id).addEventListener('change', () => { if (R.stream) startCamera(); });
  $('r-copy').addEventListener('click', async () => {
    const csv = [RUN_COLS.map(c => c[1]).join(',')].concat(R.runs.map(r => RUN_COLS.map(c => '"' + String(r[c[0]] === undefined ? '' : r[c[0]]).replace(/"/g, '""') + '"').join(','))).join('\n');
    try { await navigator.clipboard.writeText(csv); $('r-copy').textContent = 'Copied'; } catch (e) { $('r-copy').textContent = 'Copy refused'; }
    setTimeout(() => { $('r-copy').textContent = 'Copy as CSV'; }, 1500);
  });
  $('r-clear').addEventListener('click', () => { R.runs = []; store.set('runs', []); renderRuns(); });
  const mapWatch = new ResizeObserver(() => { if (R.dec) drawMap(); });
  mapWatch.observe($('r-map'));

  // ------------------------------------------------------------------ bars
  function bars(el, rows, max) {
    el.innerHTML = rows.map(r => '<div class="brow"><span>' + esc(r.label) + '</span><div class="btrack"><div class="bfill" style="width:' +
      Math.max(1, 100 * r.value / max) + '%;background:' + r.color + '"></div></div><span class="bval">' + esc(r.text) + '</span></div>').join('');
  }

  // ------------------------------------------------------------------ test: vectors
  function runVectors() {
    const V = self.UR3_VECTORS, out = [];
    let pass = 0, fail = 0;
    const check = (cond, what) => { if (cond) pass++; else { fail++; out.push('FAIL ' + what); } };
    const g = V.gf;
    check(U.GF_EXP[15] === g.exp_15 && U.GF_EXP[16] === g.exp_16 && U.gfMul(0x1234, 0x5678) === g.mul_1234_5678, 'GF(2^16) multiply');
    check(U.gfInv(2) === g.inv_0002 && U.gfInv(0x1234) === g.inv_1234 && U.cauchy(9, 8) === g.cauchy_9_8, 'GF(2^16) inverse and Cauchy');
    for (const [raw, text] of V.base32) check(U.base32Encode(U.fromHex(raw)) === text && U.toHex(U.base32Decode(text.toUpperCase())) === raw, 'Base32 ' + raw);
    check(U.toHex(U.frameMessage(U.concat(new Uint8Array([0x59, 1, 0]), U.makeMessage(256))).slice(0, 8)) === V.small.prefix_hex, 'UR3 framing');
    out.push('Base32, GF(2^16), and framing: ' + pass + ' passed');
    const msg = U.concat(new Uint8Array([0x59, 1, 0]), U.makeMessage(256));
    const e3 = new U.UR3Encoder('bytes', msg, 30);
    V.small.stream_first_12.forEach((p, i) => check(e3.part(i + 1) === p, 'UR3 part ' + (i + 1)));
    const d = new U.Decoder();
    V.small.decode_from.forEach(p => d.receivePart(p));
    check(d.result && U.equalBytes(d.result, msg), 'UR3 decode from 9 of 13 parts');
    out.push('UR3 small message: first 12 parts and decoding match');
    const e2 = new U.UR2Encoder('bytes', msg, 30);
    V.ur2_bcur_first_30.forEach((p, i) => check(e2.part(i + 1) === p, 'UR2 part ' + (i + 1)));
    out.push("UR2: Blockchain Commons' 30 expected parts match, fixed-rate and fountain");
    const L = V.large, lm = U.concat(new Uint8Array([0x59, 0x27, 0x10]), U.makeMessage(10000)), le = new U.UR3Encoder('bytes', lm, 30), n = le.seqLen;
    check(le.part(1) === L.part_1 && le.part(n + 1) === L.part_N_plus_1 && le.part(n + 400) === L.part_N_plus_400, 'UR3 large parts');
    const cbors = [];
    for (let k = 1; k <= n + 400; k++) cbors.push(le.partBytes(k));
    check(U.toHex(U.sha256(U.concat(...cbors))) === L.sha, 'UR3 large, 734 parts hashed');
    const dl = new U.Decoder();
    let k = 0, missed = 0;
    while (!dl.isComplete()) { k++; if (k <= n && k % 7 === 0) { missed++; continue; } dl.receivePart(le.part(k)); }
    check(dl.result && U.equalBytes(dl.result, lm) && k - n === missed, 'UR3 large decode, exactly as many repair parts as missed');
    out.push('UR3 10,000-byte message: parts, hash of 734 parts, and decoding match');
    out.push(fail ? fail + ' FAILED, ' + pass + ' passed' : 'All ' + pass + ' checks passed');
    $('x-out').textContent = out.join('\n');
  }
  $('x-go').addEventListener('click', () => { $('x-out').textContent = 'Running…'; setTimeout(runVectors, 20); });

  // ------------------------------------------------------------------ test: simulated reading
  const PY_REF = { '100:90': [2.46, 1.27, 1.11], '100:70': [4.36, 1.88, 1.43] };
  $('m-go').addEventListener('click', async () => {
    const N = Math.max(2, Math.min(5000, parseInt($('m-n').value, 10) || 100));
    const rate = Math.max(0.05, Math.min(1, (parseInt($('m-rate').value, 10) || 90) / 100));
    const trials = Math.max(1, Math.min(1000, parseInt($('m-trials').value, 10) || 20));
    const late = Math.max(0, parseInt($('m-late').value, 10) || 0);
    const res = { loop: [], bbqr: [], ur2: [], ur3: [] }, rnd = mulberry32(12345);
    $('m-go').disabled = true;
    for (let t = 0; t < trials; t++) {
      const msg = U.makeMessage(10 * N, 'sim' + t);
      for (const fmt of ALL_FMTS) {
        if (fmt === 'bbqr' && N > U.BBQR_MAX_PARTS) continue;
        const enc = makeEncoder(fmt, 'bytes', msg, 10), dec = fmt === 'bbqr' ? new U.BBQrDecoder() : new U.Decoder();
        let k = late, shown = 0;
        while (!dec.isComplete() && shown < 200 * N) { k++; shown++; if (rnd() < rate) dec.receivePart(partText(enc, fmt, k)); }
        res[fmt].push(shown / N);
      }
      $('m-status').textContent = 'Trial ' + (t + 1) + ' of ' + trials;
      bars($('m-bars'), simRows(res), Math.max(...Object.values(res).map(a => Math.max(...a))));
      await sleep(0);
    }
    $('m-go').disabled = false;
    $('m-status').textContent = trials + ' trials, ' + N + ' parts, ' + Math.round(rate * 100) + '% read. Frames shown per fragment: mean (95th percentile).';
    const ref = late === 0 && PY_REF[N + ':' + Math.round(rate * 100)];
    $('m-ref').textContent = (ref ? 'Python simulation for the same case: loop ' + ref[0] + ', UR2 ' + ref[1] + ', UR3 ' + ref[2] + '. ' : '') +
      'BBQr is a loop like the first bar, so its bar should match it' + (N > U.BBQR_MAX_PARTS ? '; it is left out here because BBQr stops at 1,295 parts.' : '.');
  });
  function simRows(res) {
    return ALL_FMTS.filter(f => res[f].length).map(f => {
      const a = res[f].slice().sort((x, y) => x - y);
      const mean = a.reduce((s, x) => s + x, 0) / a.length, p95 = a[Math.min(a.length - 1, Math.ceil(0.95 * a.length) - 1)];
      return { label: FMT[f], value: mean, color: COLOR[f], text: num(mean, 2) + ' (' + num(p95, 2) + ')' };
    });
  }

  // ------------------------------------------------------------------ test: loopback through QR images
  $('k-go').addEventListener('click', async () => {
    const size = Math.max(1, Math.min(100000, parseInt($('k-size').value, 10) || 3000));
    const frag = Math.max(1, parseInt($('k-frag').value, 10) || 100);
    const drop = Math.max(0, Math.min(0.95, (parseInt($('k-drop').value, 10) || 0) / 100));
    const reader = await pickReader($('k-reader').value);
    const msg = U.cborBytes(U.makeMessage(size, 'loopback')), rnd = mulberry32(777), c = $('k-canvas');
    const ctx = c.getContext('2d', { willReadFrequently: true });
    const rows = [];
    $('k-go').disabled = true;
    for (const fmt of ALL_FMTS) {
      let enc;
      try { enc = makeEncoder(fmt, 'bytes', msg, frag); } catch (e) { $('k-status').textContent = e.message; break; }
      const type = lockVersion(enc, fmt, 'L'), dec = fmt === 'bbqr' ? new U.BBQrDecoder() : new U.Decoder();
      let k = 0, unread = 0, renderMs = 0, readMs = 0;
      while (!dec.isComplete() && k < 30 * enc.seqLen + 50) {
        k++;
        const t0 = performance.now();
        drawQR(c, makeQR(partText(enc, fmt, k).toUpperCase(), type, 'L'), 3 * (type * 4 + 17 + 8), 4);
        renderMs += performance.now() - t0;
        if (rnd() < drop) continue;
        const t1 = performance.now();
        const texts = reader.det ? (await reader.det.detect(c)).map(x => x.rawValue) : jsqrRead(ctx, c.width, c.height);
        readMs += performance.now() - t1;
        if (!texts.length) unread++;
        for (const t of texts) dec.receivePart(t);
        if (k % 8 === 0) { $('k-status').textContent = FMT[fmt] + ': frame ' + k + ', ' + num(100 * dec.progress()) + '%'; await sleep(0); }
      }
      const ok = dec.result !== null && U.equalBytes(dec.result, msg);
      rows.push({ label: FMT[fmt], value: k / enc.seqLen, color: COLOR[fmt], text: num(k / enc.seqLen, 2) });
      bars($('k-bars'), rows, Math.max(...rows.map(r => r.value)));
      rows[rows.length - 1].note = FMT[fmt] + ': ' + (ok ? 'message verified' : 'NOT decoded') + ', ' + k + ' frames for ' + enc.seqLen + ' fragments, QR version ' + type +
        ', ' + num(renderMs / k, 1) + ' ms to draw a frame, ' + num(readMs / Math.max(1, k), 1) + ' ms to read one' + (unread ? ', ' + unread + ' unreadable' : '');
    }
    $('k-go').disabled = false;
    $('k-status').textContent = rows.map(r => r.note).join('. ') + '. Reader: ' + reader.name + '. Bars: frames shown per fragment.';
  });

  // ------------------------------------------------------------------ open on a phone
  // Shown only when the page comes from a web address a phone can open, and only on request:
  // a second QR code on screen can capture a receiver's camera while the animation plays.
  const pageUrl = location.href.split('#')[0];
  if (/^https?:$/.test(location.protocol) && self === top) $('t-phone').hidden = false;
  $('t-phone').addEventListener('click', () => {
    pauseSend();
    const qr = qrcode(0, 'M');
    qr.addData(pageUrl);
    qr.make();
    const c = $('phone-qr'), dpr = self.devicePixelRatio || 1;
    drawQR(c, qr, Math.floor(Math.min(320, innerWidth * 0.7) * dpr));
    c.style.width = c.width / dpr + 'px';
    $('phone-url').textContent = pageUrl;
    $('phone-dlg').showModal();
  });
  $('phone-close').addEventListener('click', () => $('phone-dlg').close());

  // ------------------------------------------------------------------ start
  srcFields();
  renderRuns();
  R.dec = new U.Decoder();
  resetScan();
  applySend();
  if (self !== top) $('r-err').textContent = 'Pages shown inside the claude.ai viewer cannot use the camera, so receiving works only when ur3-demo.html is opened directly in a browser. Sending and the tests work here.';
  show(location.hash.slice(1));
}
