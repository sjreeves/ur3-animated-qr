# What animated QR codes wallets actually show and read (December 14, 2026)

A survey of the source code of 15 open-source wallets and signing devices: what each one *displays* when a payload needs more than one QR code, and which animated formats its scanner *reads*. Everything here comes from reading the code at the commits listed. Nothing was run on a device.

## Terms

* **Fountain (true UR2):** the encoder keeps calling `next_part()`, so after the `seqLen` fixed-rate parts it emits an endless stream of new mixed parts. Each mixed part is the XOR of a random set of fragments. This is the "rateless" behavior that UR2 and the MUR guide describe.
* **Finite list, looped:** the app makes a fixed number of UR2 parts once (all `seqLen` fixed-rate parts plus a few mixed ones), then repeats that list. Every part is valid UR2, but the stream is not rateless: after one pass, a reader sees only repeats.
* **Loop:** only the `seqLen` fixed-rate parts, repeated. A missed part comes back one full pass later.
* **BBQr:** Coinkite's "Better Bitcoin QR" format: numbered parts with a small header (`B$…`), always looped.
* **pMofN:** Specter's older text format, `p1of3 <chunk>`, looped.
* **UR1:** the 2020 UR format (`ur:type/1of3/…`), looped.

## Verdict

Of the seven phone and desktop wallets here with a UR2 encoder, three show a true fountain: Sparrow, Specter Desktop, and Envoy. The other four loop: BlueWallet and Bitcoin Safe loop the fixed-rate parts, and Nunchuk and Green loop a short finite list. Signing devices mostly do run the fountain; Jade is the exception. Your suspicion about Nunchuk is right: it builds a list of 2 × `seqLen` parts (every fixed-rate part plus an equal number of mixed parts), then repeats that list once a second.

## Display

| Wallet | Commit | What it shows for a multipart UR | Frame period | Default fragment | Other animated formats it can show | Source |
|---|---|---|---|---|---|---|
| **Nunchuk** (Android + libnunchuk) | f0a11dd, 00126ed | **Finite list, looped:** parts 1 to 2 × `seqLen` (`while (encoder.seq_num() <= 2 * encoder.seq_len())`), then repeats | 1,000 ms | 200 B ("high"); 50, 100, 1,000 selectable | BBQr | libnunchuk `src/nunchukutils.cpp:991-996`; android `ExportTransactionActivity.kt:111-116, 166`; `core/util/Util.kt:111-116` |
| **BlueWallet** | bd2afce | **Loop** of the `seqLen` fixed-rate parts only (`allParts`: `for c = 1 … fragmentsLength`) | 1,000 ms | 175 B | BBQr (per wallet), UR1 (setting) | `blue_modules/ur/index.ts:98-104, 166, 182`; `components/DynamicQRCode.tsx:116` |
| **Blockstream Green** (Android, via GDK) | 8ca18d2, bb7830d | **Finite list, looped:** 3 × `seqLen` parts (`num_parts = 3 * seq_len`), then repeats | 500 ms | 50 B | none | gdk `src/bcur_auth_handlers.cpp:235-238`; green `JadeQRViewModel.kt:227-241`; `BcurEncodeParams.kt:22` |
| **Bitcoin Safe** (bitcoin-qr-tools) | 793b007, 789a065 | **Loop** of the `seqLen` fixed-rate parts (`while not encoder.is_complete()`, which ends at `seqLen`) | 700 ms | 50 B (`max_qr_size`) | BBQr, Coldcard and Specter text formats | qr-tools `unified_encoder.py:51-56`, `ur/fountain_encoder.py:142-143`, `gui/qr_widgets.py:257, 317` |
| **Sparrow** | 97b3044 | **Fountain** (Hummingbird `urEncoder.nextPart()`, unbounded) | 200 ms, user-adjustable 100 ms–2 s | 400 B (Medium) on a fresh install, 80 B if an older Low setting is carried over; 1,000 B High. BBQr: High on a fresh install | BBQr (loop), UR1 (loop) | `control/QRDisplayDialog.java:45, 108, 251-266`; `QRDensity.java:8-10` |
| **Specter Desktop** | 764b5a1 | **Fountain** (`encoder.nextPart()` every frame) | 300 ms | 100 B (the bundled library's default) | pMofN text, UR1 (loops) | `templates/includes/qr-code.html:186, 211-242` |
| **Envoy** (Passport's app) | 6733f28 | **Fountain** (Rust `foundation-ur` `next_part`) | 333 ms (3 fps; 5 fps in one view) | 100 B | none | `lib/ui/animated_qr_image.dart:31-32, 82-106`; `packages/ur/rust/src/api/ur.rs:42-45` |
| **Electrum** | 4d2f2f7 | No animated QR | — | — | — | no encoder in `electrum/` |
| **SeedSigner** | 2cd00e2 | **Fountain** (`ur2_encode.next_part()`) | about 167 ms plus drawing time | 30 B (medium); 10, 120 | pMofN for Specter xpubs | `models/encode_qr.py:282-325, 400` |
| **Keystone 3** | fa6f690 | **Fountain** (`get_next_part` → `KeystoneUREncoder::next_part`); a cyclic list only for Monero | 200 ms | 200 B | none for bitcoin | `rust/rust_c/src/common/ur.rs:162, 1278-1293`; `src/ui/gui_model/gui_model.c:955-982`; `gui_animating_qrcode.h:8` |
| **Passport** | f51b2ca4 | **Fountain** (Rust `ur_encoder_next_part`) | 300 ms | about 49 B: sized to fit QR version 7 (about 104 B at version 9, 204 B at version 12) | none | `modules/data_codecs/ur2_codec.py:84-87`; `pages/show_qr_page.py:18, 217` |
| **Jade** | f68906d | **Finite list, looped:** `seqLen` fixed-rate parts plus one mixed part per three (`4N/3`, at most `N + 100`), precomputed as images, then repeated | 270 / 450 (default) / 800 ms | sized to QR version 4, 6 (default), or 12: about 24, 65, or 235 B for `crypto-psbt` | none | `main/bcur.c:63-67, 800-841`; `main/qrmode.c` |
| **Krux** | 659df8d | **Fountain** when replying in UR (`encoder.next_part()` in `while True`) | 300 ms | fitted to the screen: about 10 B (M5StickV), 83 B (240-pixel screens), 110 B (Amigo) | BBQr, pMofN (loops) | `src/krux/qr.py:256-312`; `src/krux/input.py:47` |
| **Specter DIY** | ddef2c3 | **Fountain** when replying in UR2 (`CryptoPSBTEncoder.is_infinite = True`, parts by index) | — | — | pMofN (base64), UR1 (loops) | `src/qrencoder.py:7-140`; `src/hosts/qr.py:1092-1097` |
| **Coldcard Q** | 182bcbc | No UR; **BBQr loop** | 200 ms | QR version 15 if the file fits in 12 frames (about 465 B each), else version 25 (about 1,150 B), else 40 (about 2,680 B) | BBQr only | `shared/ux_q1.py:1220-1330` |

Default fragment sources beyond the table's: Passport `show_qr_page.py` with foundation-ur 0.5.1 `src/len.rs` (`max_fragment_len`, 32-bit `usize`); Jade `main/bcur.c` (`BCUR_MAX_FRAGMENT_SIZE`) and `main/qrmode.c` (`qr_version_from_flags`); Krux `src/krux/qr.py` (`find_min_num_parts`) and `src/krux/display.py` (`qr_data_width`); Specter Desktop `static/bcur/urlib.min.js` (`FountainEncoder` default 100); Coldcard `shared/bbqr.py` (`num_qr_needed`); Sparrow `QRDensity.java` and `QRDisplayDialog.java`. Sizes marked "about" were computed from those rules.

Krux, Specter DIY, and SeedSigner choose their reply format from the format the request arrived in: a UR2 request gets a UR2 reply.

## Reading

Every wallet with a UR2 decoder uses a full fountain decoder (bc-ur, Hummingbird, foundation-ur, cUR, `ur` crate, or ngraveio). So each one can use mixed parts if it is shown them.

| Wallet | Reads |
|---|---|
| Nunchuk | UR2, BBQr |
| BlueWallet | UR2, UR1, BBQr |
| Blockstream Green | UR2 |
| Bitcoin Safe | UR2, BBQr, Specter DIY text |
| Sparrow | UR2, UR1, BBQr |
| Specter Desktop | UR2, UR1, pMofN |
| Envoy | UR2 |
| SeedSigner | UR2, BBQr, pMofN, base43, base64 |
| Keystone 3 | UR2 |
| Passport | UR2, UR1 |
| Jade | UR2 |
| Krux | UR2, BBQr, pMofN |
| Specter DIY | UR2, UR1, pMofN |
| Coldcard Q | BBQr |

## What this means for UR3

1. **The fountain's benefit reaches readers only from Sparrow, Specter Desktop, Envoy, and most signing devices.** A PSBT shown by Nunchuk, BlueWallet, Green, Bitcoin Safe, or Jade is a loop or a short looped list. In practice the phone-and-desktop side of the ecosystem has fallen back to looping, at slow frame periods (500 to 1,000 ms) that hide the cost of missed frames.
2. **The finite lists exist for a reason.** Nunchuk caches the bitmaps for its list (`qrBitmaps.getOrPut`); Jade renders its whole list into memory as images before showing it. Making a fresh QR image for every frame costs work that some apps and devices choose not to pay.
3. **UR3 fits that habit better than LT does.** A looped list of `N` data parts plus `R` repair parts guarantees completion within one pass for any reader that misses at most `R` frames, wherever it starts. A looped LT list gives no such guarantee: which fragments its mixed parts happen to cover is luck. Jade's `4N/3` list, as UR3, would let any reader that misses up to a quarter of a pass finish in that pass. Worth one paragraph in the guide's encoder section: "an encoder MAY precompute a finite list of `N + R` parts and loop it; any reader that misses at most `R` distinct parts in one pass completes in that pass."
4. **Frame periods in the field are slower than the guide's table shows.** Nunchuk and BlueWallet at 1,000 ms and Bitcoin Safe at 700 ms belong in the deployed-frame-period table in the guide's Section 2.
5. **Two corrections for the announcement.** Don't say "UR2 is a fountain in practice." Say that UR2 defines a fountain, and that most phone and desktop wallets loop instead. And the BBQr camp (Coldcard, plus BBQr options in Nunchuk, Sparrow, BlueWallet, Krux, and Bitcoin Safe) is a loop with no recovery at all; the post should mention it, since Coldcard users will ask.

## Limits

* Read, not run. Frame periods are the values in code; real rates on a device are slower by drawing time.
* Keystone's `KeystoneUREncoder` lives in the `ur-parse-lib` crate (1.0.8), which I did not read. The firmware calls a separate `next_cyclic_part` only for Monero, which implies `next_part` is the fountain.
* Specter DIY's `microur` encoder is a submodule I did not read. The fountain classification rests on `is_infinite = True` and parts fetched by an ever-growing index.
* Nunchuk iOS, Keystone's companion app, Cake, Zeus, Ashigaru, and Foundation's older Envoy builds were not checked. BlueWallet and Nunchuk show the same lists on iOS where the code is shared (BlueWallet is React Native; Nunchuk's list comes from libnunchuk, which both platforms use).
