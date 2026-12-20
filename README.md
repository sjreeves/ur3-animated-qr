# UR3: repair frames for animated QR codes

Status: draft proposal, not adopted by Blockchain Commons.

Post-quantum signatures will turn signed PSBTs into hundreds or thousands of QR frames, and today's animated QR formats make every missed frame expensive. UR3 sends Reed–Solomon repair frames after the data frames: any N distinct frames rebuild an N-frame message, so missed frames cost nothing extra. Each format has a best display speed, set by the reading camera. At each format's best, phone-to-laptop runs of the demo with equal-size parts gave UR3 1.3 to 2.9 times the speed of UR2, BBQr, or a loop; for a 20 KB PSBT, where UR3 also needs fewer parts, a simulation fitted to those runs gives 1.7 to 2.9 times.

![Seconds to receive a 20 KB PSBT against display period, for two cameras: every format has a best display speed, and UR3's is fastest and lowest](proposal/charts/ur3-display-speed-chart.png)

![Frames to send a 20 KB PSBT: UR3 needs 35% to 46% fewer than UR2, and fewer than a UR2 loop or BBQr](proposal/charts/ur3-frames-20kb-chart.png)

UR3's gain has two parts. Base32 text and a 5-byte part header fit 230 bytes of message in a version 10 QR code where UR2's Bytewords and CBOR fields fit 167, so there are fewer frames to send. And with repair frames, fewer of the frames shown go to waste. The frame counts are simulated; the speeds come from phone-to-laptop runs of the demo and a simulation fitted to them. Details are in the guide's Section 2.

## Try it

**https://sjreeves.github.io/ur3-animated-qr/**

Open it on a desktop, use "Open on phone" to load it on a phone, and send from one to the other. Compare UR3 with the UR2 fountain, a plain loop, and BBQr at the same settings; the receiver reports time, frames shown, and frames shown per fragment (1.00 means nothing was missed). The page is one self-contained file, `demo/ur3-demo.html`; see `demo/README.md`.

## Read more

- What changes in the UR specification: [`proposal/bcr-2020-005-ur-v3.0.0.md`](proposal/bcr-2020-005-ur-v3.0.0.md) and [the diff from 2.1.0](proposal/bcr-2020-005-ur-2.1.0-to-3.0.0.diff)
- How to implement it: [the implementation guide](proposal/bcr-2026-xxx-ur3-multipart.md), Sections 3 to 5, with test vectors in Section 7
- What it costs against UR2, a loop, and BBQr: the guide's Section 2, and [`proposal/timing/`](proposal/timing/timing-report-2026-12-14.md)
- Why these choices, including why not BBQr: the Q&A sections of the guide and the specification
- What breaks if a UR3 stream is sent to an older reader: the guide's Section 6, and [`proposal/compat/`](proposal/compat/)
- What wallets show and read today: [the wallet survey](proposal/wallet-animated-qr-survey-2026-12-14.md)

## What it costs

![Up to 2½ minutes less scanning for under 3 seconds of computing](proposal/charts/ur3-time-vs-compute-chart.png)

A repair frame takes more computing than a UR2 frame, because it combines every fragment. The extra work fits inside real frame periods, and the time saved scanning is far larger. The device figures are emulator estimates; details are in the guide's Section 2 and [`proposal/timing/`](proposal/timing/timing-report-2026-12-14.md).

## Check it

```
cd proposal
python3 test_ur3.py
python3 test_vectors_ur3.py bcr-2026-xxx-ur3-multipart.md
```

The reference code uses only the Python standard library. `capacity.py` needs `pip install segno`; the chart scripts need matplotlib.

## License

BSD-2-Clause-Patent (see `LICENSE`), the license of Blockchain Commons' Research repository. The demo includes qrcode-generator 1.4.4 (MIT) and jsQR 1.4.0 (Apache License 2.0), unmodified; their notices are in `demo/vendor/` and in the page.
