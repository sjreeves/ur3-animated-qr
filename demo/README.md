# UR3 animated QR demo

`ur3-demo.html` is one self-contained web page for showing and scanning animated QR codes in three formats: UR3 repair frames, the UR2 fountain, and a plain loop of fixed parts. It needs no install and no network connection once opened. It works in current Chrome, Edge, Firefox, and Safari, on phones and desktops.

## Using it

Two screens: one sends, one receives.

* **Send.** Pick the format, frame period, maximum fragment size, error-correction level, QR size, and the message (a test message of any size, your own text, or a file). Press Start. Full screen helps a phone camera. The SHA-256 shown at the bottom should match the one the receiver reports.
* **Receive.** Press Start camera and point the camera at the sender. The page reports progress, time from the first part read, distinct parts read, and frames shown (worked out from the part numbers it read). It verifies the CRC-32 checksum and keeps a table of scans that you can copy as CSV. "Per fragment" is frames shown divided by seqLen: 1.00 means nothing was missed, so a UR3 scan sits at 1 divided by the read rate while the others run higher.
* **Test.** Three checks that need no camera: the codec against the Python reference vectors; a simulation of lossy reading through the real encoder and decoder; and a loopback that draws every frame as a QR image and reads it back.

The QR reader is the browser's built-in one where it exists (Chrome on Android and macOS), otherwise jsQR. The built-in reader is much faster.

## Where it can run

| Where | Send | Receive |
|---|---|---|
| https://sjreeves.github.io/ur3-animated-qr/ | Yes | Yes, on phones and desktops |
| This file opened in a desktop browser | Yes | Yes, with the webcam |
| A plain `http://` address on your network | Yes | Only with Chrome's developer flag (below) |

Browsers allow the camera only on secure pages: HTTPS, or a file opened on a desktop.

For a private test on your own network: run `python3 -m http.server 8000` in this folder on a laptop, then on the phone open `chrome://flags/#unsafely-treat-insecure-origin-as-secure`, add `http://<laptop address>:8000`, relaunch Chrome, and open `http://<laptop address>:8000/ur3-demo.html`.

## How it was checked

`test/make_py_streams.py` and `test/gen_y4m.py` need the Python reference implementation (`ur_repair.py`, `ur3.py`), which will be added to this repository with the specification. The other checks run from this folder as it is.

* `node test/test_codec.js`: 1,260 checks of `ur3codec.js` against the Python reference (`ur_repair.py`, `ur3.py`), including Blockchain Commons' own UR2 test parts, exact UR2 and UR3 part strings, and Python-made lossy streams that the JavaScript decoder must finish on the same part as Python. It also writes `test/js_streams.json`, which the Python decoder reads back.
* `python3 test/browser_test.py`: the page in headless Chromium, with no script errors. The simulation reproduces the Python reception results (loop 2.46, UR2 1.27, UR3 1.11 frames per fragment at 90% reads, 100 parts), and the loopback decodes all three formats through real QR images.
* `python3 test/camera_test.py`: the receiver scanning a fake camera, a 30-frame-per-second video of an animation with a quarter of its parts blanked (`test/gen_y4m.py` makes it). UR3 finished on exactly 21 distinct parts for 21 fragments; UR2 needed 29.

Not yet checked: real phones and real cameras. That is what the page is for.

## Rebuilding

Edit `template.html` (layout and styles), `app.js` (the page's behavior), or `ur3codec.js` (the codec), then run `python3 build.py`, which inlines them with the two libraries in `vendor/` into `ur3-demo.html`.

## Licenses

The page includes qrcode-generator 1.4.4 by Kazuhiko Arase (MIT license) and jsQR 1.4.0 by Cosmo Wolfe and Jefff Nelson (Apache License 2.0, copy in `vendor/jsQR-LICENSE.txt`), both unmodified. "QR Code" is a registered trademark of DENSO WAVE INCORPORATED.
