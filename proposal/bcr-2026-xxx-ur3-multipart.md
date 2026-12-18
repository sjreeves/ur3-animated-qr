# UR Version 3 Multipart Implementation Guide

Implementer's guide for UR3 parts: Reed-Solomon multipart URs in Base32.

## BCR-2026-XXX DRAFT

**Draft proposal by Stan Reeves. Not adopted by Blockchain Commons.**

Date: December 16, 2026

---

## Table of Contents

1. [Introduction](#1-introduction)
2. [Why UR3](#2-why-ur3)
3. [Additions to the Consensus Stack](#3-additions-to-the-consensus-stack)
4. [The Encoder](#4-the-encoder)
5. [The Decoder](#5-the-decoder)
6. [Compatibility With Version 2 Decoders](#6-compatibility-with-version-2-decoders)
7. [Test Vectors](#7-test-vectors)
8. [Q&A](#8-qa)

## 1. Introduction

The [Multipart UR (MUR) Implementation Guide](bcr-2024-001-multipart-ur.md) describes how version 2 sends a message too large for one QR code: `seqLen` fixed-rate parts followed, if the channel is lossy, by an indefinite stream of mixed parts built with a Luby Transform (LT) fountain code. This guide describes the multipart form that [UR version 3](bcr-2020-005-ur.md) adds: a stream of *UR3 parts* built with a Reed-Solomon code and written in Base32.

A Reed-Solomon code of the kind used here is *maximum distance separable* (MDS): any `seqLen` distinct parts determine the message exactly. With an LT fountain the number of parts needed is a random variable that runs above `seqLen`; with UR3 parts it is `seqLen`, every time, whichever parts were missed and wherever the reader started. The code is also *systematic*: its first `seqLen` parts carry the fragments themselves, so a reader that catches all of them needs no arithmetic at all.

UR3 parts are written in Base32 rather than Bytewords and carry a small fixed header: 5 bytes and a CRC-32, against about 17 bytes of CBOR fields and a CRC-32 in version 2. In the alphanumeric mode of a QR code, the two together carry 28% to 70% more of the message per code, most in the small codes that small signing devices show ([Capacity](#capacity)).

### Scope

This document specifies the binary and textual form of UR3 parts, the arithmetic that produces them, and the behavior of encoders and decoders that use them. It changes nothing in BCR-2024-001. Single-part URs and version 2 multipart URs are unchanged, and a version 3 decoder reads them exactly as before. UR3 uses the CRC-32 of BCR-2024-001 for the message checksum and for every part, and its partition of a message into fragments. It differs in what it fragments: a *framed message* that carries the message length and checksum, so that those need not be repeated in every part.

### How to Read This Document

As with the MUR guide, read it from top to bottom once, then use it as a reference. Code extracts come from the Python reference implementation, `ur3.py`, and the module it builds on, `ur_repair.py`. Both use only the Python standard library; they should read as pseudocode to anyone who does not use Python. Every value in [Test Vectors](#7-test-vectors) is produced by `make_vectors_ur3.py` and checked by `test_vectors_ur3.py`.

### Terminology

**UR3 part**
: A multipart UR whose `seq` path component is `r`. Every part of a UR3 stream is a UR3 part.

**framed message**
: The message with its length and CRC-32 in front of it, 8 bytes in all ([Framing](#framing)). UR3 fragments the framed message, not the message.

**stream ID**
: One byte in every UR3 part, the first byte of the message's CRC-32, that tells parts of different messages apart before the message is known.

**data part**
: A UR3 part whose `partNum` is in `1...seqLen`. It carries exactly one fragment.

**repair part**
: A UR3 part whose `partNum` is greater than `seqLen`. It carries a Reed-Solomon combination of every fragment.

**fixed-rate part** and **mixed part**
: The version 2 parts of BCR-2024-001.

**symbol**
: A 16-bit unit of a fragment, the unit the Reed-Solomon arithmetic works on.

**point**
: The field element that identifies a UR3 part in the code: `partNum − 1`. Part numbers run from 1 to 65,535, so no two parts of one stream share a point until the encoder starts the repair parts again after part 65,535.

### Requirements

The key words "MUST", "MUST NOT", "REQUIRED", "SHALL", "SHALL NOT", "SHOULD", "SHOULD NOT", "RECOMMENDED", "MAY", and "OPTIONAL" in this document are to be interpreted as described in [RFC2119](https://tools.ietf.org/html/rfc2119).

## 2. Why UR3

### Parts Needed

The MUR guide explains why a repeating loop of fixed-rate parts stalls: a missed part comes back only one full pass later. With many parts, the last part missed in each pass sets the wait. LT mixed parts fix most of that, but an LT decoder can use a mixed part only once all but one of its fragments are known, and a mixed part whose fragments are already known is wasted. The decoder therefore needs more than `seqLen` parts, and how many more depends on luck and on the read rate.

The table below counts frames shown per frame needed, where 1.00 is one perfect pass; a reader that samples every second frame cannot do better than 2.00. Each cell is the mean over the trials, with the 95th percentile (the slowest run in 20) in parentheses. The LT column uses the BCR-2024-001 fragment chooser and peeling decoder exactly. The UR3 column is exact for any MDS code: the decoder finishes at the `seqLen`th distinct part it reads. BBQr, Coinkite's animated format, has only fixed parts, so every BBQr sender loops them and the loop column applies to it unchanged. The simulator is `reception_sim.py`.

| How frames are read | Parts | Loop of fixed-rate parts (or BBQr) | Version 2 LT stream | UR3 stream |
|---|---:|---:|---:|---:|
| 90% read | 10 | 1.51 (2.50) | 1.29 (2.00) | 1.12 (1.30) |
| 90% read | 100 | 2.46 (3.56) | 1.27 (1.41) | 1.11 (1.17) |
| 90% read | 1,000 | 3.43 (4.62) | 1.33 (1.40) | 1.11 (1.13) |
| 70% read | 10 | 2.55 (4.40) | 1.86 (2.80) | 1.42 (1.90) |
| 70% read | 100 | 4.36 (5.98) | 1.88 (2.25) | 1.43 (1.56) |
| 70% read | 1,000 | 6.54 (8.81) | 2.22 (2.35) | 1.43 (1.46) |
| reader 2x slower, 95% read | 10 | 4.91 (8.90) | 2.84 (3.90) | 2.06 (2.40) |
| reader 2x slower, 95% read | 100 | 7.88 (11.74) | 3.30 (3.84) | 2.10 (2.19) |
| reader 2x slower, 95% read | 1,000 | 11.73 (14.32) | 4.14 (4.31) | 2.11 (2.13) |

Two things drive the interest in UR3 now. Payloads are growing: post-quantum signatures run from a few hundred bytes to about 8 KB each, so a multi-input signed PSBT can reach tens of kilobytes, which is hundreds to thousands of parts at the 30 to 140 bytes per fragment small signing devices use. And the LT overhead grows exactly where those payloads go: at poor read rates and with readers slower than the display.

### Frame Rate

Deployed wallets show animated QR codes slowly:

| Wallet | Time per frame when showing | Notes | Source |
|---|---|---|---|
| SeedSigner | 167 ms after each frame is drawn | Its own scanner runs the camera at about 5 to 6 frames per second, so that on a Pi Zero the decoder can "more or less keep up" | seedsigner 2cd00e2: `gui/screens/screen.py`, `gui/screens/scan_screens.py` |
| Jade | 270, 450 (default), or 800 ms | Exporting an xpub always uses 800 ms | Jade f68906d: `main/qrmode.c` |
| Coldcard Q | 200 ms | The BBQr spec asks senders to use 250 ms, for which the Q is "fine-tuned" | ccfw 182bcbc: `shared/ux_q1.py`; BBQr 8dc7ef0: `BBQr.md` |
| Sparrow | 200 ms | The user can scroll on the code to change it, from 100 ms to 2 s | sparrow 97b3044: `QRDisplayDialog.java` |
| Keystone 3 | 200 ms | | keystone3-firmware fa6f690: `gui_animating_qrcode.h` |
| Passport, Krux, Specter Desktop | 300 ms | | passport2 f51b2ca4, krux 659df8d, specter-desktop 764b5a1 |
| Envoy | 333 ms | 200 ms in one view | envoy 6733f28: `animated_qr_image.dart` |
| Blockstream Green | 500 ms | Repeats a list of 3 × `seqLen` parts | green_android 8ca18d2, gdk bb7830d |
| Bitcoin Safe | 700 ms | Repeats the fixed-rate parts | bitcoin-qr-tools 789a065: `qr_widgets.py` |
| Nunchuk | 1,000 ms | Repeats a list of 2 × `seqLen` parts | nunchuk-android f0a11dd, libnunchuk 00126ed |
| BlueWallet | 1,000 ms | Repeats the fixed-rate parts | BlueWallet bd2afce: `DynamicQRCode.tsx`, `blue_modules/ur/index.ts` |

Several of these do not run the fountain at all. Nunchuk, Green, and Jade compute a fixed list of parts once and repeat it; BlueWallet and Bitcoin Safe repeat the fixed-rate parts alone (`wallet-animated-qr-survey-2026-12-14.md`). Every one of them reads mixed parts when shown them.

A phone camera captures 30 frames a second or more, so when a phone reads, these rates are a margin, not a limit. The margin is rational, because with a loop or an LT stream, a display that runs faster than the reader can decode costs the reader time. A sender cannot know whether a fast phone or a slow signing device is reading, so it slows down for the slowest. That makes the fast reader wait.

The table below times a transfer against the reader's decoding speed. The reader makes one attempt per decode period, with 10% timing jitter, and succeeds 90% of the time. It arrives at a random moment in the first ten decode periods, because animations start before the camera is in place. "Display speed" is frames shown per decode period. Time runs from the reader's arrival, in decode periods per fragment, so 1.00 means one attempt per fragment. Each cell is the mean, with the 95th percentile in parentheses. The simulator is `frame_rate_sim.py`.

| Parts | Display speed | Loop of fixed-rate parts (or BBQr) | Version 2 LT stream | UR3 stream |
|---:|---:|---:|---:|---:|
| 100 | 0.5x | 2.95 (3.92) | 2.20 (2.46) | 2.01 (2.06) |
| 100 | 1.0x | 2.61 (3.73) | 1.34 (1.55) | 1.14 (1.21) |
| 100 | 1.5x | 3.53 (5.26) | 1.65 (1.90) | 1.11 (1.17) |
| 100 | 2.0x | 3.97 (6.61) | 1.84 (2.15) | 1.11 (1.18) |
| 100 | 3.0x | 4.34 (6.70) | 1.98 (2.33) | 1.11 (1.17) |
| 1,000 | 0.5x | 3.96 (4.71) | 2.09 (2.13) | 2.03 (2.04) |
| 1,000 | 1.0x | 3.65 (4.94) | 1.40 (1.47) | 1.13 (1.16) |
| 1,000 | 1.5x | 5.32 (6.55) | 1.94 (2.09) | 1.11 (1.13) |
| 1,000 | 2.0x | 5.74 (7.13) | 2.23 (2.35) | 1.11 (1.13) |
| 1,000 | 3.0x | 6.46 (8.32) | 2.53 (2.69) | 1.11 (1.13) |

With a loop or an LT stream there is a best display speed, about the reader's own, and running faster costs the reader time. With a UR3 stream every distinct frame the reader catches is useful, so in this model running faster costs nothing. That holds only while every capture is clean, which a real camera does not guarantee.

### Camera Limits

A camera does not take its picture in an instant. It collects light for its exposure time, and most cameras then read the sensor out row by row. The sending screen also redraws from top to bottom, and only on its refreshes, 60 times a second on most phones. If the frame on screen changes during this *blur window*, the capture holds parts of two codes, overlapped or torn across, and reads nothing. A reader also looks at the screen only so often: once per camera frame at best, and less often when reading an image takes longer than a camera frame. Call the blur window τ and the time between looks S. A displayed frame of period T then offers only T − τ milliseconds in which a capture is clean, so as T falls toward τ, captures fail more and more often, for every format. Below two screen refreshes (33 ms at 60 Hz), some frames last a single refresh and the failures climb steeply. Finally, a handheld reader is sometimes blind for a while: aimed away, moving, refocusing, or readjusting its exposure. These *blackouts* are set by time, not by the display, so a blackout of 2 seconds loses 10 frames at 200 ms and 40 at 50 ms.

`capture_sim.py` adds these effects to the simulation. It was fitted to four sessions of phone-to-laptop runs of the demo (jsQR, 1280 × 720, a 60 Hz phone screen). All four fit one blur window, about 15 ms, close to one screen refresh, whatever the light and camera rate, which suggests the screen's redraw matters more than the camera's exposure. The reader looked at every camera frame (jsQR took about 30 ms per image): about every 39 ms with a 30 fps camera, which delivered about 25.5 frames a second, and every 67 ms with a 15 fps camera. Comparing the scans that read a code with what tearing allows shows the rest. In runs without a blind stretch, 97% of clean captures read. In 243 seconds of scanning at 50 ms and slower, the reader was blind 9 times for a second or more, 2.8 seconds on average and up to 9.5, about once every 27 seconds; the longest, in a UR2 fountain run at 199 ms, read a code in 54% of its scans against 80% in the matching run, and lost 28 frames. The simulation draws blackouts at that rate and length for every format alike. It replays the UR3 runs of all four sessions and every run of December 17 (`camera-runs/` holds those):

| Session | Format | Display period | Parts | Measured | Simulated |
|---|---|---:|---:|---:|---:|
| Dec 16, 30 fps (blur 15 ms, looks every 39.2 ms) | UR3 | 75 ms | 42 | 3.38 s | 3.38 s |
| Dec 16, 30 fps (blur 15 ms, looks every 39.2 ms) | UR3 | 40 ms | 42 | 2.93 s | 3.01 s |
| Dec 16, 30 fps (blur 15 ms, looks every 39.2 ms) | UR3 | 31 ms | 42 | 2.97 s | 3.36 s |
| Dec 16, 30 fps (blur 15 ms, looks every 39.2 ms) | UR3 | 51 ms | 84 | 5.66 s | 5.30 s |
| Dec 16, 15 fps (blur 15 ms, looks every 67 ms) | UR3 | 50 ms | 84 | 8.74 s | 9.26 s |
| Dec 16, 15 fps (blur 15 ms, looks every 67 ms) | UR3 | 100 ms | 42 | 4.68 s | 4.49 s |
| Dec 16, 15 fps (blur 15 ms, looks every 67 ms) | UR3 | 49 ms | 42 | 4.30 s | 4.59 s |
| Dec 16, 15 fps (blur 15 ms, looks every 67 ms) | UR3 | 30 ms | 42 | 6.62 s | 6.04 s |
| Dec 16, 15 fps (blur 15 ms, looks every 67 ms) | UR3 | 20 ms | 42 | 14.08 s | 12.15 s |
| Dec 17, 30 fps (blur 15 ms, looks every 39.2 ms) | BBQr | 200 ms | 42 | 8.20 s | 10.31 s |
| Dec 17, 30 fps (blur 15 ms, looks every 39.2 ms) | BBQr | 99 ms | 42 | 4.06 s | 4.59 s |
| Dec 17, 30 fps (blur 15 ms, looks every 39.2 ms) | BBQr | 50 ms | 42 | 11.33 s | 5.08 s |
| Dec 17, 30 fps (blur 15 ms, looks every 39.2 ms) | BBQr | 30 ms | 42 | 9.53 s | 8.89 s |
| Dec 17, 30 fps (blur 15 ms, looks every 39.2 ms) | BBQr | 35 ms | 42 | 21.70 s | 7.18 s |
| Dec 17, 30 fps (blur 15 ms, looks every 39.2 ms) | Loop of version 2 parts | 33 ms | 42 | 25.14 s | 7.93 s |
| Dec 17, 30 fps (blur 15 ms, looks every 39.2 ms) | Loop of version 2 parts | 33 ms | 42 | 12.61 s | 7.93 s |
| Dec 17, 30 fps (blur 15 ms, looks every 39.2 ms) | Loop of version 2 parts | 50 ms | 42 | 6.83 s | 5.08 s |
| Dec 17, 30 fps (blur 15 ms, looks every 39.2 ms) | Loop of version 2 parts | 50 ms | 42 | 9.30 s | 5.08 s |
| Dec 17, 30 fps (blur 15 ms, looks every 39.2 ms) | Loop of version 2 parts | 99 ms | 42 | 5.74 s | 4.59 s |
| Dec 17, 30 fps (blur 15 ms, looks every 39.2 ms) | Loop of version 2 parts | 200 ms | 42 | 8.20 s | 10.31 s |
| Dec 17, 30 fps (blur 15 ms, looks every 39.2 ms) | Version 2 LT stream | 17 ms | 42 | 107.98 s | 27.23 s |
| Dec 17, 30 fps (blur 15 ms, looks every 39.2 ms) | Version 2 LT stream | 20 ms | 42 | 19.89 s | 12.82 s |
| Dec 17, 30 fps (blur 15 ms, looks every 39.2 ms) | Version 2 LT stream | 30 ms | 42 | 5.92 s | 6.30 s |
| Dec 17, 30 fps (blur 15 ms, looks every 39.2 ms) | Version 2 LT stream | 50 ms | 42 | 4.57 s | 4.13 s |
| Dec 17, 30 fps (blur 15 ms, looks every 39.2 ms) | Version 2 LT stream | 50 ms | 42 | 4.16 s | 4.13 s |
| Dec 17, 30 fps (blur 15 ms, looks every 39.2 ms) | Version 2 LT stream | 100 ms | 42 | 7.18 s | 6.38 s |
| Dec 17, 30 fps (blur 15 ms, looks every 39.2 ms) | Version 2 LT stream | 100 ms | 42 | 7.27 s | 6.38 s |
| Dec 17, 30 fps (blur 15 ms, looks every 39.2 ms) | Version 2 LT stream | 200 ms | 42 | 13.20 s | 11.72 s |
| Dec 17, 30 fps (blur 15 ms, looks every 39.2 ms) | Version 2 LT stream | 200 ms | 42 | 10.82 s | 11.72 s |
| Dec 17, 30 fps (blur 15 ms, looks every 39.2 ms) | UR3 | 17 ms | 42 | 75.51 s | 15.05 s |
| Dec 17, 30 fps (blur 15 ms, looks every 39.2 ms) | UR3 | 20 ms | 42 | 8.25 s | 7.14 s |
| Dec 17, 30 fps (blur 15 ms, looks every 39.2 ms) | UR3 | 30 ms | 42 | 2.93 s | 3.66 s |
| Dec 17, 30 fps (blur 15 ms, looks every 39.2 ms) | UR3 | 50 ms | 42 | 2.51 s | 2.59 s |
| Dec 17, 30 fps (blur 15 ms, looks every 39.2 ms) | UR3 | 100 ms | 42 | 4.11 s | 4.42 s |
| Dec 17, 30 fps (blur 15 ms, looks every 39.2 ms) | UR3 | 199 ms | 42 | 8.17 s | 9.13 s |
| Dec 17, 15 fps (blur 15 ms, looks every 67 ms) | BBQr | 40 ms | 42 | 38.43 s | 17.62 s |
| Dec 17, 15 fps (blur 15 ms, looks every 67 ms) | BBQr | 30 ms | 42 | 22.59 s | 21.90 s |
| Dec 17, 15 fps (blur 15 ms, looks every 67 ms) | BBQr | 50 ms | 42 | 8.74 s | 8.36 s |
| Dec 17, 15 fps (blur 15 ms, looks every 67 ms) | BBQr | 100 ms | 42 | 5.59 s | 6.49 s |
| Dec 17, 15 fps (blur 15 ms, looks every 67 ms) | BBQr | 200 ms | 42 | 8.19 s | 10.60 s |
| Dec 17, 15 fps (blur 15 ms, looks every 67 ms) | Loop of version 2 parts | 199 ms | 42 | 12.92 s | 10.34 s |
| Dec 17, 15 fps (blur 15 ms, looks every 67 ms) | Loop of version 2 parts | 100 ms | 42 | 12.42 s | 6.49 s |
| Dec 17, 15 fps (blur 15 ms, looks every 67 ms) | Loop of version 2 parts | 50 ms | 42 | 13.66 s | 8.36 s |
| Dec 17, 15 fps (blur 15 ms, looks every 67 ms) | Loop of version 2 parts | 31 ms | 42 | 24.25 s | 15.86 s |
| Dec 17, 15 fps (blur 15 ms, looks every 67 ms) | Version 2 LT stream | 20 ms | 42 | 15.48 s | 21.64 s |
| Dec 17, 15 fps (blur 15 ms, looks every 67 ms) | Version 2 LT stream | 30 ms | 42 | 9.46 s | 10.71 s |
| Dec 17, 15 fps (blur 15 ms, looks every 67 ms) | Version 2 LT stream | 50 ms | 42 | 6.04 s | 7.46 s |
| Dec 17, 15 fps (blur 15 ms, looks every 67 ms) | Version 2 LT stream | 101 ms | 42 | 8.35 s | 6.67 s |
| Dec 17, 15 fps (blur 15 ms, looks every 67 ms) | Version 2 LT stream | 200 ms | 42 | 10.98 s | 11.48 s |
| Dec 17, 15 fps (blur 15 ms, looks every 67 ms) | Version 2 LT stream | 199 ms | 42 | 24.12 s | 11.47 s |
| Dec 17, 15 fps (blur 15 ms, looks every 67 ms) | UR3 | 20 ms | 42 | 18.71 s | 12.02 s |
| Dec 17, 15 fps (blur 15 ms, looks every 67 ms) | UR3 | 30 ms | 42 | 5.46 s | 6.43 s |
| Dec 17, 15 fps (blur 15 ms, looks every 67 ms) | UR3 | 50 ms | 42 | 4.24 s | 4.41 s |
| Dec 17, 15 fps (blur 15 ms, looks every 67 ms) | UR3 | 103 ms | 42 | 4.31 s | 4.81 s |
| Dec 17, 15 fps (blur 15 ms, looks every 67 ms) | UR3 | 198 ms | 42 | 8.14 s | 8.55 s |

UR3 runs replay within about 8% on average from 30 ms up, and fountain runs within about 14%. Loop runs fit worst and were mostly slower than simulated, BBQr by 11% and the UR2 loop by 31% on average, so the simulation is, if anything, generous to loops. Repeats at the same setting differed by up to a factor of two: a loop can fall into step with the camera, so that it keeps catching the same parts and missing the same others, and a blackout costs a loop a wait for every part it missed to come around again. Below 30 ms the fit is poor: the simulation underestimates six of the seven runs there, the 17 ms runs by a factor of three to five.

The best measured time for each format, 42 parts of 120 bytes each, so the same number of parts for every format:

| Format | 30 fps camera | 15 fps camera |
|---|---:|---:|
| UR3 | 2.51 s at 50 ms | 4.24 s at 50 ms |
| Version 2 LT stream | 4.16 s at 50 ms | 6.04 s at 50 ms |
| BBQr | 4.06 s at 99 ms | 5.59 s at 100 ms |
| Loop of version 2 parts | 5.74 s at 99 ms | 12.42 s at 100 ms |

![Measured seconds to receive 42 parts against display period, one dot per run, with the fitted simulation as lines; UR3's best time beat every other format's best on both cameras](charts/ur3-measured-runs-chart.png)

With equal parts, UR3 was 1.4 to 1.7 times as fast as a version 2 LT stream, 1.3 to 1.6 times as fast as BBQr, and 2.3 to 2.9 times as fast as a loop of version 2 parts. For a 20 KB PSBT in version 10 codes, where UR3 also needs fewer parts, the simulation gives the best display period for each format and the time it gives, from the reader's arrival:

| Format | 30 fps camera (blur 15 ms, looks every 39 ms) | 15 fps camera (blur 15 ms, looks every 67 ms) |
|---|---:|---:|
| UR3 | 5.5 s at 50 ms | 8.4 s at 75 ms |
| Version 2 LT stream | 12.3 s at 50 ms | 15.6 s at 85 ms |
| BBQr | 10.0 s at 67 ms | 14.0 s at 85 ms |
| Loop of version 2 parts | 16.0 s at 100 ms | 21.4 s at 85 ms |

Four things follow.

* **Every format has a best display speed, about τ + S, and UR3's time there is the lowest:** 1.9 to 2.2 times faster than a version 2 LT stream, 1.7 to 1.8 times faster than BBQr, and 2.6 to 2.9 times faster than a loop of version 2 parts, over the cameras simulated. The LT stream's figures assume the reader arrives at a random moment in the first 5 seconds of the stream, as in the measured runs, so it often misses fixed-rate parts it would otherwise have used. Faster than the best speed, every format slows down, because captures straddle frame changes. UR3 slows least, because every frame it does catch counts, but it does slow.
* **A sender cannot know τ or S.** They depend on the camera, the light, the screen, and the reader's software. The table below takes the display period for each format that keeps the worst case closest to the best, over blur windows from 0 to 30 ms and looks every 33 to 100 ms, and shows what fixed periods cost. A UR3 sender is safest at about 67 ms; the others at 85 to 100 ms. UR3 at its safe period finishes before every other format at its own, on every camera simulated. Showing UR3 slowly wastes it most: at 200 ms its worst case is nearly six times its best.

| Format | Safe period | Worst case against that camera's best | At 67 ms | At 100 ms | At 200 ms |
|---|---:|---:|---:|---:|---:|
| UR3 | 67 ms | 1.9× | 1.9× | 3.0× | 5.9× |
| Version 2 LT stream | 85 ms | 1.7× | 2.0× | 2.1× | 3.7× |
| BBQr | 85 ms | 1.7× | 2.0× | 1.8× | 4.0× |
| Loop of version 2 parts | 100 ms | 1.7× | 2.2× | 1.7× | 4.2× |

* **A blackout costs UR3 only the frames it hides; it costs a loop every part it hides, a full pass later.** UR3 replaces each frame lost with the next one it reads. A loop must wait for each lost part to come around again, so even a short blackout can cost it a whole pass: 8.4 seconds for 42 parts at 200 ms. This is why, in the simulation and in the measured runs, the loops stay above UR3 even at slow display speeds, where tearing no longer matters. With the same parts at the same display speed, UR3 can never be slower than a loop or a fountain, because those need at least as many frames and particular ones. For a 20 KB PSBT, BBQr needs 84 parts to UR3's 87, so when almost every frame reads, BBQr can finish a little sooner: it did so on one of the 28 cameras simulated, by 3% at 85 ms.

* **A reader should look at every camera frame.** A reader that takes longer to read an image than the camera takes to deliver one skips frames, and every format slows with it. jsQR in a laptop browser keeps up with a 25 to 30 fps camera; slower readers can decode on another thread. Nothing on the reading side shortens the blur window except a faster camera mode, more light, or, if the screen's redraw is the main part of it, a sending screen that refreshes faster.

The sender's own drawing speed can also limit a small device: SeedSigner's period, for example, is 167 ms plus however long it takes to draw the frame.

### Capacity

URs use the alphanumeric mode of QR codes, which has 45 characters and packs two of them into 11 bits. Bytewords (minimal style) spends two letters on every byte; Base32 spends eight characters on every five bytes. The table below gives, for common QR versions at error-correction levels L and M, the largest fragment whose whole part fits in one code, upper case, in alphanumeric mode, with the headers of a large message (type `psbt`, part 1,234 of 2,000, a 60,000-byte message; a UR3 part's header has fixed-width fields and does not depend on these numbers). Byte mode, which URs do not use, is shown for reference. So is a BBQr part in its Base32 encoding: its 8-character header is shorter than a UR3 header because it has no checksum, and every part but the last carries a whole number of 5-byte groups. UR3 fragments have even length, so the UR3 column is always even. The measurement is `capacity.py`, using the segno QR encoder.

| QR version | Error correction | Byte mode, for reference (bytes) | Version 2 fragment, Bytewords (bytes) | UR3 fragment, Base32 (bytes) | Gain | BBQr part, Base32 (bytes) | Parts for 20 KB, version 2 / UR3 / BBQr |
|---:|:---:|---:|---:|---:|---:|---:|---:|
| 6 | L | 134 | 67 | 106 | +58% | 115 | 299 / 189 / 174 |
| 6 | M | 106 | 47 | 80 | +70% | 90 | 426 / 251 / 223 |
| 10 | L | 271 | 167 | 230 | +38% | 240 | 120 / 87 / 84 |
| 10 | M | 213 | 125 | 178 | +42% | 185 | 160 / 113 / 109 |
| 15 | L | 520 | 348 | 458 | +32% | 465 | 58 / 44 / 44 |
| 15 | M | 412 | 269 | 358 | +33% | 370 | 75 / 56 / 55 |
| 20 | L | 858 | 593 | 764 | +29% | 775 | 34 / 27 / 26 |
| 20 | M | 666 | 454 | 590 | +30% | 600 | 45 / 34 / 34 |
| 25 | L | 1,273 | 895 | 1,142 | +28% | 1,150 | 23 / 18 / 18 |
| 25 | M | 997 | 694 | 890 | +28% | 900 | 29 / 23 / 23 |

The gain multiplies the gains above. For a 20 KB message in version 10 QR codes at level L, read from the start, and using the 100-part means above: at a 90% read rate a version 2 LT stream needs about 152 frames and a UR3 stream about 97, 37% fewer; at 70%, about 226 against 124, 45% fewer.

### Computational Cost

Every format pays the same to turn a part into a QR image, once per frame, and that cost is left out here. What differs is the arithmetic behind each part. In the table, `N` is `seqLen`, `L` the fragment length in bytes, `M` (about `N × L`) the message length, and `e` the number of fragments still missing when the receiver holds enough parts. `H_N`, about ln `N` + 0.58, sets the average size of a mixed part: the MUR fragment chooser picks degree `d` with probability proportional to 1/`d`, so a mixed part combines on average `N / H_N` fragments (19 of 100, 280 of 2,334, measured from the chooser).

| | Loop of fixed-rate parts | Version 2 LT stream | UR3 stream |
|---|---|---|---|
| Sender, each part | Copy one fragment (BBQr: the same, already in Base32) | Fixed-rate part: copy one fragment. Mixed part: run the fragment chooser (a SHA-256 and about one random-number step per fragment chosen), then XOR `N / H_N` fragments on average, which reads about `M / H_N` bytes: 12% to 20% of the message for 2,334 to 100 fragments | Data part: copy one fragment. Repair part: `N` coefficients and `N × L / 2` multiply-adds over GF(2^16), reading every byte of the message once |
| Receiver, each part | Keep the fragment if new | Run the chooser; XOR out the fragments already known (up to `M / H_N` bytes); then reduce the mixed parts held, a cascade of XORs of `L` bytes each | Data part: keep it. Repair part: subtract the known fragments, about `(N − e) × L / 2` multiply-adds, done as the part arrives (see below) |
| Receiver, at the end | Join the fragments and check the CRC-32 (BBQr: join, with no check; inflate if the sender used zlib) | The last part finishes the cascade, XORs only; then join and check | Solve: `e²` field operations for the Cauchy inverse and `e² × L / 2` multiply-adds to apply it; then join and check |
| Sender memory | The message | The message and one buffer of `L` bytes | The message and one buffer of `L` bytes, plus optional multiplication tables: 256 KB, 128 bytes built per coefficient, or none |
| Receiver memory | The fragments | The fragments, plus every mixed part not yet reduced to a single fragment; the number held is not bounded by `e` | The fragments, plus at most `e` repair rows of `L` bytes |

A repair part reads all of the message where a mixed part reads a fifth to an eighth of it, and a GF(2^16) multiply-add costs more than an XOR. Measured on a 120 MHz Cortex-M4 (the class of chip in the Coldcard Q), in milliseconds per part, sender or receiver:

| Message | Fragment | Parts | Version 2 mixed part | UR3 repair part, full tables | Small tables | No tables |
|---:|---:|---:|---:|---:|---:|---:|
| 3 KB | 30 B | 100 | 0.13 | 0.29 | 0.94 | 3.06 |
| 20 KB | 68 B | 295 | 0.80 | 1.65 | 4.06 | 18.9 |
| 20 KB | 30 B | 667 | 1.24 | 1.90 | 6.42 | 20.6 |
| 70 KB | 138 B | 508 | 0.95 | 5.40 | 11.1 | 63.5 |
| 70 KB | 68 B | 1,030 | 2.50 | 5.77 | 14.6 | 66.2 |
| 70 KB | 30 B | 2,334 | 5.63 | 6.63 | 23.4 | 72.8 |

So a repair part costs 1.2 to 6 times a mixed part with full tables and 4 to 12 times with small tables. Its cost follows the message size, not the fragment size. Every figure fits inside the frame periods above. A loop costs nothing here.

At the end, a version 2 receiver has only XORs left. A UR3 receiver solves for the missing fragments. In milliseconds, with 30% of the first pass missed:

| Message | Fragment | Missing | Cortex-M4, small tables | Desktop, full tables |
|---:|---:|---:|---:|---:|
| 3 KB | 30 B | 30 | 20.6 | 0.03 |
| 20 KB | 68 B | 89 | 212 | 0.47 |
| 20 KB | 30 B | 200 | 910 | 1.92 |
| 70 KB | 30 B | 700 | 11,428 | 24.2 |

Signing devices receive unsigned PSBTs, which stayed under 15 KB in the post-quantum payload study; the large signed PSBTs go to coordinators, where the worst case takes 24 ms.

Over a whole transfer, the pure-Python reference decoders show the trade on a desktop. A UR3 receiver reads 8% to 34% fewer frames than a version 2 receiver and spends 2 to 8 times its CPU. For example, a 70 KB message at 68-byte fragments, read at 70%, took 1,473 frames and 2.2 s of CPU against 2,242 frames and 0.43 s. At 200 ms per frame, the 769 frames saved are 154 s of scanning.

**Do the row work as parts arrive.** The per-part figure for a UR3 receiver assumes it subtracts the known fragments from each repair row when the row arrives, and subtracts each new fragment from the rows it holds. A receiver that leaves this for the end adds `e × (N − e) × L / 2` multiply-adds to the final step: about 3 s with full tables and 12 s with small tables on the Cortex-M4, for 70 KB at 30-byte fragments with 30% missed. The reference implementation, `ur_repair.py`, does this. The Python figures above were measured with an earlier version that left the work to the end; the total is about the same either way, but the wait at the end is not. In one Python run (20 KB, 30-byte fragments, 30% of parts missed), the last part took 0.38 s instead of 1.41 s, for 1.3 s and 1.6 s of CPU in all.

**Text encoding** is not a computing question. For a 1,150-byte part on the Cortex-M4, Base32 takes 0.78 ms and Bytewords 0.29 ms, both with the CRC-32.

The device figures are exact instruction counts from an emulator converted to time, not measurements on hardware. Details are in `timing/timing-report-2026-12-14.md`.

## 3. Additions to the Consensus Stack

Sender and receiver must agree on the arithmetic and the encoding exactly. Everything in this section is consensus-critical.

### The Field GF(2^16)

UR3 parts are computed in the finite field with 65,536 elements, GF(2^16), built from the primitive polynomial x^16 + x^12 + x^3 + x + 1 (`0x1100B`). Addition is XOR. Multiplication uses logarithm and antilogarithm tables generated from the element `x` (the integer 2):

```python
GF_POLY = 0x1100B        # x^16 + x^12 + x^3 + x + 1, primitive
GF_ORDER = 65535

GF_EXP = array("H", bytes(2 * 2 * GF_ORDER))
GF_LOG = array("H", bytes(2 * 65536))
_x = 1
for _i in range(GF_ORDER):
    GF_EXP[_i] = GF_EXP[_i + GF_ORDER] = _x
    GF_LOG[_x] = _i
    _x <<= 1
    if _x & 0x10000:
        _x ^= GF_POLY
```

```python
def gf_mul(a, b):
    if a == 0 or b == 0:
        return 0
    return GF_EXP[GF_LOG[a] + GF_LOG[b]]
```

```python
def gf_inv(a):
    if a == 0:
        raise ZeroDivisionError("GF(65536): 0 has no inverse")
    return GF_EXP[GF_ORDER - GF_LOG[a]]
```

A field of 65,536 elements allows up to 65,536 distinct points, so a message's parts never run out of points at sizes that QR codes can carry. See [Q&A](#why-gf216-and-not-gf256-blocks-as-qr-codes-use) for why this field and not GF(256).

Test vectors:

```python
assert GF_EXP[15] == 0x8000
assert GF_EXP[16] == 0x100B  # x^16 reduced by the polynomial
assert gf_mul(0x1234, 0x5678) == 0x6324
assert gf_inv(0x0002) == 0x8805
assert gf_inv(0x1234) == 0x2CE9
assert cauchy(9, 0) == 0x26DA
assert cauchy(9, 1) == 0xEE06
assert cauchy(9, 8) == 0x0001
```

### Framing

Before it is fragmented, the message is *framed*: its length and its CRC-32 checksum, each 4 bytes big-endian, are put in front of it.

```
framed = messageLen (4 bytes) ‖ checksum (4 bytes) ‖ message
```

`checksum` is the CRC-32 of BCR-2024-001, computed over the message. The framed message is protected by the code like the rest of the data, so any `seqLen` parts recover the length and checksum along with the message, and no part needs to repeat them.

```python
def frame_message(message):
    """The framed message: messageLen and the message's CRC-32 (4 bytes each, big-endian), then the message."""
    return len(message).to_bytes(4, "big") + base.crc32(message).to_bytes(4, "big") + bytes(message)
```

The *stream ID* is the first byte of `checksum`. Every part carries it, so a decoder can set aside a part of another message before it knows either message. A part of a different message has the same stream ID one time in 256; the checksum, recovered at the end, catches that case.

```python
def stream_id(checksum):
    """The stream ID: the first byte of the message's CRC-32."""
    return checksum >> 24
```

### Fragments and Symbols

The framed message is partitioned into `seqLen` fragments exactly as BCR-2024-001 partitions a message, with the last fragment padded with zero bytes. The fragment length is always even, so that each fragment is a whole number of 16-bit symbols:

```
hi          = maxFragmentLen rounded down to an even number (at least 2)
count       = ceil(framedLen / hi)
fragmentLen = ceil(framedLen / count), rounded up to an even number
seqLen      = ceil(framedLen / fragmentLen)
```

This splits the framed message into as few fragments of at most `maxFragmentLen` bytes as possible, shared as evenly as an even length allows. Each fragment is read as a sequence of big-endian 16-bit symbols.

```python
def fragment_length(framed_len, max_fragment_len):
    """The fewest fragments of at most max_fragment_len bytes (rounded down to even), with the framed
    message shared evenly among them and the length rounded up to even."""
    hi = max(2, max_fragment_len - max_fragment_len % 2)
    count = -(-framed_len // hi)
    f = -(-framed_len // count)
    return f + f % 2
```

```python
def to_symbols(data):
    """Big-endian 16-bit symbols; an odd-length fragment gets one zero byte inside the math."""
    if len(data) % 2:
        data = bytes(data) + b"\x00"
    return array("H", [(data[k] << 8) | data[k + 1] for k in range(0, len(data), 2)])
```

### Points

UR3 part `partNum` has point

```
x = partNum − 1
```

So data part `partNum` has the point of fragment `i = partNum − 1`, and repair points start just above the last fragment point. Part numbers run from 1 to 65,535, so a stream has `65,535 − seqLen` distinct repair parts before its points repeat. UR3 is defined only for messages with `seqLen` ≤ 32,768, which leaves at least 32,767 repair parts.

```python
def part_point(part_num, seq_len):
    """Evaluation point of UR3 part part_num (1 to 65535): part_num - 1. Data parts
    1..seq_len have the fragment points 0..seq_len - 1; repair parts have the points above."""
    return part_num - 1
```

### Cauchy Coefficients

The coefficient that weights fragment point `y` in repair row `x` is

```
c(x, y) = 1 / (x XOR y)
```

The matrix of these coefficients over any set of repair points and fragment points is a Cauchy matrix, and every square submatrix of a Cauchy matrix is invertible. That property is what makes any `seqLen` distinct parts sufficient: whichever fragments are missing, the repair rows received restricted to those fragments form an invertible square matrix. Because repair points and fragment points never coincide, `x XOR y` is never zero.

```python
def cauchy(x, y):
    """Coefficient of the data fragment at point y in the repair row at point x."""
    return gf_inv(x ^ y)
```

### Part Data

The data of a data part is its fragment. Symbol `k` of the data of repair part `partNum` is the sum over every fragment `i` of `c(x, i) × symbol k of fragment i`, where `x` is the part's point. Every part therefore carries exactly `fragmentLen` bytes of data. The reference computes repair data by the repair part's index after the data parts, `repairNum = partNum − seqLen`; the point is the same.

```python
def part_data(self, part_num):
    if part_num <= self.seq_len:
        return self.fragments[part_num - 1]
    return base.repair_data(self.fragments, part_num - self.seq_len)
```

```python
def _mul_add(acc, c, symbols):
    """acc[k] ^= c * symbols[k]"""
    lc = GF_LOG[c]
    for k, s in enumerate(symbols):
        if s:
            acc[k] ^= GF_EXP[lc + GF_LOG[s]]
```

```python
def repair_point(repair_num, seq_len):
    """Evaluation point of repair part `repair_num` (1-based)."""
    return seq_len + (repair_num - 1) % (65536 - seq_len)
```

```python
def repair_symbols(fragments, repair_num):
    seq_len = len(fragments)
    x = repair_point(repair_num, seq_len)
    acc = array("H", bytes(repair_length(len(fragments[0]))))
    for i, frag in enumerate(fragments):
        _mul_add(acc, cauchy(x, data_point(i)), to_symbols(frag))
    return acc
```

```python
def repair_data(fragments, repair_num):
    sym = repair_symbols(fragments, repair_num)
    return from_symbols(sym, 2 * len(sym))
```

### Part Serialization

A UR3 part is five header bytes followed by its data, all big-endian:

| Bytes | Field | Range |
|---|---|---|
| 2 | `partNum` | 1 to 65,535 |
| 2 | `seqLen` | 2 to 32,768 |
| 1 | `streamID` | the first byte of the message's CRC-32 |
| `fragmentLen` | `data` | the part data above |

The fields are fixed-width rather than CBOR because they are few and fixed and nothing hashes or signs them; CBOR's type and length markers would cost about 12 more characters in every frame ([Q&A](#why-fixed-fields-and-not-a-cbor-array)). The message length and checksum are not in the part: they are in the framed message.

```python
def part_bytes(self, part_num):
    """The part's header and data, before the CRC-32 and Base32."""
    if not 1 <= part_num <= MAX_PART_NUM:
        raise ValueError("part number out of range")
    return (part_num.to_bytes(2, "big") + self.seq_len.to_bytes(2, "big") + bytes([self.stream_id])
            + self.part_data(part_num))
```

### Base32

The text of a UR3 part is the Base32 encoding of its bytes followed by their CRC-32. Base32 is the encoding of [RFC 4648](https://www.rfc-editor.org/rfc/rfc4648) section 6, with these rules:

* The alphabet is `A`–`Z` followed by `2`–`7`. Every character is in the QR alphanumeric set and none needs escaping in a URI.
* There are no padding characters.
* The canonical form is lower case, as for the rest of a UR. A QR code carries the whole UR in upper case.
* A decoder MUST accept either case and MUST reject text that is not canonical: a character outside the alphabet, a length that no byte string encodes to (1, 3, or 6 modulo 8), or nonzero bits after the last whole byte. Every byte string therefore has exactly one text.
* The CRC-32 is the one Bytewords uses, computed over the header and data and appended as four bytes, big-endian, before encoding. A decoder MUST reject a part whose CRC-32 does not match.

```python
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
```

```python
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
```

```python
def payload_encode(body):
    """Base32 of the part's bytes followed by their CRC-32, big-endian."""
    return base32_encode(body + base.crc32(body).to_bytes(4, "big"))
```

```python
def payload_decode(text):
    raw = base32_decode(text)
    if len(raw) < HEADER_LEN + 2 + 4:
        raise ValueError("payload too short")
    body, check = raw[:-4], raw[-4:]
    if base.crc32(body).to_bytes(4, "big") != check:
        raise ValueError("payload checksum mismatch")
    return body
```

Test vectors, from RFC 4648 section 10 with the padding removed:

```python
assert base32_encode(bytes.fromhex("")) == ""
assert base32_encode(bytes.fromhex("66")) == "my"
assert base32_encode(bytes.fromhex("666f")) == "mzxq"
assert base32_encode(bytes.fromhex("666f6f")) == "mzxw6"
assert base32_encode(bytes.fromhex("666f6f62")) == "mzxw6yq"
assert base32_encode(bytes.fromhex("666f6f6261")) == "mzxw6ytb"
assert base32_encode(bytes.fromhex("666f6f626172")) == "mzxw6ytboi"
assert base32_decode("MZXW6YTBOI") == b"foobar"   # either case
for bad in ["MZXW6Y", "MZ", "MY1"]:   # impossible length, nonzero trailing bits, bad character
    try:
        base32_decode(bad)
        raise AssertionError(bad)
    except ValueError:
        pass
```

### Textual Form

As a UR, a UR3 part is:

```
ur:<type>/r/<payload>
```

where `<payload>` is the Base32 text above. The `seq` component is the single letter `r`, which names the code in this document: Cauchy Reed–Solomon over GF(2^16). A later specification can define another code with another letter. The part number and part count are in the payload, not the text, so a decoder decodes the payload of every part, and can show progress from the first one. In a QR code the whole part is upper case, for example `UR:BYTES/R/AAEQACPNOF6CFFI6…`, and is encoded in alphanumeric mode.

A UR3 encoder SHOULD write the current name of the message's UR type: `psbt`, not `crypto-psbt`, as BCR-2020-006 recommends. A UR3 decoder MUST accept both names of a type. Every UR3 decoder is new code, so this costs nothing in compatibility, and it saves 7 characters per frame.

## 4. The Encoder

### Stream

A UR3 stream is UR3 parts `1`, `2`, `3`, and so on: the `seqLen` data parts, then repair parts. After part 65,535 the encoder continues with part `seqLen + 1`. An encoder SHOULD start at part 1 and, unless it loops a precomputed list ([Cost and Memory](#cost-and-memory)), SHOULD NOT repeat a part number while it has unused ones: every new part is new information to the receiver, and a repeated one is not. A UR3 stream contains no version 2 parts.

A message no longer than the maximum fragment length is sent as a single-part UR, in Bytewords, exactly as in version 2. A single-part UR has no version.

```python
def part(self, part_num):
    if self.seq_len == 1:
        return "ur:%s/%s" % (self.type, base.bytewords_encode(self.message))
    return "ur:%s/%s/%s" % (self.type, CODE_LETTER, payload_encode(self.part_bytes(part_num)))
```

### When to Send a UR3 Stream

An animated QR code is one-way: the receiver cannot tell the sender what it reads, so the encoder cannot ask. An encoder MUST NOT send a UR3 stream unless it knows the receiver supports version 3. Two cases give it that knowledge:

* **Configuration.** The user enables UR3 for a paired device or wallet, as a setting. This is the only way to choose UR3 for a first transfer, such as an unsigned PSBT going to a signing device.
* **A round trip.** Many QR exchanges come in pairs: a wallet shows an unsigned PSBT and the signing device shows the signed one back. When the first leg arrived as a UR3 stream, the second leg MAY be sent as one, because the sender of the first leg is the receiver of the second. So an encoder that sends a UR3 stream where it expects a reply MUST be able to read a UR3 reply. This lets a signing device answer in UR3 with no setting of its own.

Otherwise the encoder MUST send a version 2 stream. [Section 6](#6-compatibility-with-version-2-decoders) shows why.

### Frame Period

A receiver of a UR3 stream uses every distinct frame it reads. Showing frames faster than a receiver can decode costs that receiver nothing, and showing them slower wastes its time ([Frame Rate](#frame-rate)). An encoder sending a UR3 stream SHOULD therefore choose its frame period for the fastest receiver it expects, not the slowest. The useful limit is about two frame periods of the receiving camera, 67 ms for a camera that captures 30 frames a second. An encoder sending a version 2 stream has no such freedom, and should keep choosing its frame period for its slowest receiver.

### Fragment Length and QR Version

The fragment length follows from the encoder's maximum fragment length ([Fragments and Symbols](#fragments-and-symbols)). There is no minimum. A decoder reads `seqLen` from every part and the fragment length from the length of its data, so it can check both from the first part it reads.

A UR3 part is shorter than a version 2 part carrying the same fragment, so an encoder that keeps its QR version can raise its maximum fragment length by 28% to 70% ([Capacity](#capacity)). Every UR3 part of a message has the same length, so the QR version that fits the first part fits them all.

### Cost and Memory

Producing one repair part takes `seqLen` coefficient computations and `seqLen × ceil(fragmentLen / 2)` multiply-adds, reading every byte of the message once. It needs nothing beyond the message, one output buffer, and the optional multiplication tables; earlier parts are not kept. An encoder can therefore produce a UR3 stream in either of two ways:

* **Generated as shown.** Produce each part just before showing it. Memory stays at the message, one buffer, and one QR image, and the time per frame grows with the message ([Computational Cost](#computational-cost)). This suits large messages on devices without room to store frames.
* **Precomputed and looped.** Produce data parts `1` to `seqLen` and repair parts `seqLen + 1` to `seqLen + R` once, store them as text or as QR images, and show the list repeatedly. A receiver that misses at most `R` distinct parts of one pass completes within that pass, wherever in the list it started. This suits devices that cannot afford to build a QR image every frame. An encoder MAY loop such a list. It SHOULD choose `R` from the read rates it expects: `R = seqLen / 3`, for example, covers readers that miss a quarter of each pass.

A looped list of version 2 parts gives no such guarantee: whether its mixed parts cover the fragments a reader missed is luck.

## 5. The Decoder

### Validating Incoming Parts

A version 3 decoder recognizes a UR3 part by its three path components and a `seq` component of exactly `r`. It MUST reject a UR3 part unless:

* the payload is canonical Base32, at least 11 bytes long, and its CRC-32 matches;
* 1 ≤ `partNum` ≤ 65,535 and 2 ≤ `seqLen` ≤ 32,768;
* the data length is even; and
* the type, `seqLen`, `streamID`, and data length match the parts already received.

A decoder SHOULD fix the message type and parameters only from a part that has passed every check, so that a damaged or foreign first frame cannot commit it to the wrong message. A decoder MUST ignore a part whose point it already holds.

A version 3 decoder MUST also read single-part URs and version 2 streams. The first part it accepts decides which kind of stream it is reading; it then ignores parts of the other kind. Version 2 parts and UR3 parts of the same message carry different fragments, because UR3 fragments the framed message, so they cannot be combined.

```python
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
```

### Decoder State

For a UR3 stream the decoder keeps the fragments known, keyed by index, and the repair rows received, keyed by point. Fragments become known from data parts or from solving repair rows. For a version 2 stream it keeps the state BCR-2024-001 describes.

### Solving

Let `e` be the number of fragments still unknown. As soon as the decoder holds at least `e` repair rows, it can recover every missing fragment:

1. Choose any `e` of the repair rows.
2. From each chosen row, subtract (XOR away) the contribution `c(x, y_i) × fragment i` of every known fragment. What remains is a combination of the `e` missing fragments only. The reference does this as parts arrive (`_add_repair` for a new row, `_simple` for a new fragment), so at the end it is already done.
3. Solve the `e × e` system whose matrix has entries `c(x, y)` for the chosen repair points `x` and missing fragment points `y`. The matrix is a Cauchy matrix and always invertible. Its inverse has a closed form, computed below in `O(e^2)` operations; Gaussian elimination gives the same result.
4. Add each recovered fragment to the fragments known.

```python
def _add_repair(self, x, symbols):
    """Keep a repair row with the known fragments' contributions already removed,
    so the work is done as parts arrive and not at the end."""
    for i, frag in self.simple.items():
        _mul_add(symbols, cauchy(x, data_point(i)), to_symbols(frag))
    self.repairs[x] = symbols
```

```python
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
```

```python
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
```

When every fragment is known, the decoder joins the fragments into the framed message and reads `messageLen` and `checksum` from its first 8 bytes. It MUST report an error, and no message, unless:

* `8 + messageLen` is greater than `(seqLen − 1) × fragmentLen` and at most `seqLen × fragmentLen`, and every byte after the message is zero;
* the first byte of `checksum` is the stream ID; and
* the CRC-32 of the message is `checksum`.

```python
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
```

### Progress

Unlike an LT decoder, which can only estimate progress, a decoder of a UR3 stream knows it exactly: it is done when known fragments plus repair rows reach `seqLen`. A decoder SHOULD report progress as `(known fragments + repair rows) / seqLen`.

### Implementation Notes

* A decoder SHOULD do step 2 incrementally: subtract each known fragment from each stored repair row as either arrives, so the work is spread over the time the parts take to arrive. Left to the end, step 2 adds `e × (seqLen − e) × ceil(fragmentLen / 2)` multiply-adds to the final step ([Computational Cost](#computational-cost)). The reference implementation does it incrementally.
* Keeping fragments in logarithm form saves one table lookup per multiply-add.
* The logarithm and antilogarithm tables take 256 KB as 16-bit arrays; the reference doubles the antilogarithm table to avoid a modulo. They are optional. A device without that memory can build a 128-byte table for each coefficient as it uses it (the "small tables" of [Computational Cost](#computational-cost), 2 to 4 times slower), or multiply by shifts and XORs with no tables at all.
* Memory beyond the message itself is one row of `fragmentLen` bytes per repair part held, and at most `seqLen` rows are ever needed.

## 6. Compatibility With Version 2 Decoders

No version 2 decoder can use any part of a UR3 stream. What matters is that it rejects them cleanly. The table records, for widely used decoders, what happens when a UR3 part, `ur:<type>/r/<payload>`, arrives. "Source" means the code path was read at the commit given; "Run" means UR3 streams were fed to the decoder.

| Decoder | Used by | What happens on a UR3 part | Checked |
|---|---|---|---|
| bc-ur (C++), Blockchain Commons | — | `parse_sequence_component` splits `r` on `-`, finds one component, and throws inside `receive_part`'s catch-all, which returns `false`. The part's type is recorded first, but it is the message's own type. | Source, 4479fb8 |
| URKit (Swift), Blockchain Commons | — | `Scanner.scanInt` fails on `r`; `receivePart` catches and returns `false`. | Source, ebba59b |
| foundation-ur-py (Python) | — | The sequence component does not parse, and `receive_part` returns `False` before the payload is decoded. | Run with UR3 streams, a371f63 (`compat/py_decoders_ur3-results-2026-12-14.md`) |
| SeedSigner `helpers/ur2` (Python) | SeedSigner | Same as foundation-ur-py. | Run with UR3 streams, 2cd00e2 |
| Hummingbird (Java) | Sparrow | Sparrow first asks whether the text is a 2020-format part: a payload with none of `b`, `i`, or `o` and at least one digit is sent to the 2020 decoder. Base32 has digits, so a UR3 part goes there when its payload happens to lack all three letters, with probability (29/32)^length per part. At 30-byte fragments (63 characters) that is 0.2% per part, which over a scan adds up: about 18% of scans that read 100 parts and 74% of scans that read 668 (a 20 KB message) meet at least one. From 68-byte fragments up it is under 0.001% per part and under 1% per scan of 1,000 parts. The 2020 decoder then fails its digest check and Sparrow ends the scan with an error. This changes only how a Sparrow that cannot read UR3 fails, by stopping with an error instead of ignoring the stream; a sender that follows [When to Send a UR3 Stream](#when-to-send-a-ur3-stream) never shows it one. Every other UR3 part goes to Hummingbird's version 2 decoder, whose `(\d+)-(\d+)` pattern does not match `r`; `receivePart` returns `false`, and the scan dialog ignores it. | Source, 77025ee and Sparrow 97b3044; routing rate measured by `compat/sparrow_router_ur3.py` |
| cUR (C) | Jade | Digits-only sequence parser returns `UR_DECODER_ERROR_INVALID_SEQUENCE_COMPONENT`, which is not terminal; Jade keeps scanning. cUR fixes the type only from a fully valid part. | Source, 1af835f and Jade f68906d |
| ur (Rust, `dspicher/ur-rs`) | — | `parse::<usize>` fails and `receive` returns `Err(InvalidIndices)` before changing state. What the application does with the error is up to it. | Source, 9b3064d |
| @ngraveio/bc-ur 1.1.13 (JavaScript) | BlueWallet | `"r".split("-")` has one element, so `receivePart` throws `InvalidSequenceComponentError` to its caller. BlueWallet's scan handler catches the error and discards its decoder. | Run with UR3 streams, npm 1.1.13; source, BlueWallet bd2afce |
| @ngraveio/bc-ur 2.0.0-beta.10 (TypeScript) | — | `UR.fromString` fails its validation pattern and `receivePartUr` throws to its caller. | Source, npm 2.0.0-beta.10 |

Three conclusions follow.

* **No version 2 decoder misreads a UR3 part as data.** Every one rejects it at the `seq` component, before using its payload, except in Sparrow's rare case, where the scan stops with an error rather than a wrong result.
* **A version 2 receiver cannot read a UR3 stream.** It never completes. Sparrow may end the scan with an error, often on 30-byte fragments and rarely on larger ones; the others keep scanning. Either way the user learns nothing has been read; ending with an error says so sooner.
* **A stray UR3 part does not spoil a version 2 scan** in the decoders above, except in BlueWallet, which starts over, and in Sparrow's rare case. The streams in `compat/streams_ur3.json` test this; `compat/py_decoders_ur3.py` feeds them to the Python decoders.

That is why [Section 4](#when-to-send-a-ur3-stream) forbids sending UR3 streams blind.

## 7. Test Vectors

These vectors use the message from the bc-ur `test_ur_encoder` test: the CBOR byte string of `makeMessage(256)` (seed `"Wolf"`), encoded with `maxFragmentLen` 30. The framed message is 267 bytes, so it is cut into nine fragments of 30 bytes, the last padded with three zero bytes.

```python
message = bytes([0x59, 0x01, 0x00]) + make_message(256)
assert hashlib.sha256(message).hexdigest() == "41900153923e37f20b723447ecab4b5a33602699e97672b55e0921efe10a8be5"
encoder = Encoder("bytes", message, 30)
assert (encoder.seq_len, encoder.fragment_len, encoder.checksum, encoder.stream_id) == (9, 30, 3986730611, 237)

# The framed message begins with messageLen and the checksum.
assert frame_message(message)[:8].hex() == "00000103eda0ae73"

# Part bytes before the CRC-32: partNum, seqLen, streamID, then the data.
assert encoder.part_bytes(1).hex() == "00010009ed00000103eda0ae73590100916ec65cf77cadf55cd7f9cda1a1030026ddd4"
assert encoder.part_bytes(10).hex() == "000a0009edd5043e8a38e1d4f26d61e1d4f2a4b2fae81810c64273a64d193aa7452acd"
assert encoder.part_data(10) == repair_data(encoder.fragments, 1)

# The first 12 frames of the stream: nine data parts, then three repair parts.
assert [encoder.next_part() for _ in range(12)] == [
    "ur:bytes/r/aaaqacpnaaaaca7nucxhgwibaciw5rs4656k35k427443inbamacnxoujm4ikdi",
    "ur:bytes/r/aabaacpnf2ifw55nynxe6lj4zose67ye6lpej5bnqtbxjihbjejw6jnqxdkaluy",
    "ur:bytes/r/aabqacpndbjfiwlb2vpx66um3zwq4lweh45s3s3ejirat2gj4nfplrdu7wrz2si",
    "ur:bytes/r/aacaacpnpgckl2dtzhhv7fs6exxcsa4736gkoty4o2p4a7vx5oxmi3qgw7iss2q",
    "ur:bytes/r/aacqacpnswxkns6wbm7mjo77dop75cu6ojabfe3xxhjxchwtrvas7o2evlssc4y",
    "ur:bytes/r/aadaacpniisw6htplfpa7rl75vcr7mfacap3o2y7whq3rdh57wvjiyuucmhrocy",
    "ur:bytes/r/aadqacpnur66r77ropycdqhg6znqlqfestsqpejhbiafbjz242nwojkqbq7chqq",
    "ur:bytes/r/aaeaacpnlixmrjlzcrl4tb3n2nfk3umsuu5kbxdgwvlmbqqvy7hlqjelrhsgxua",
    "ur:bytes/r/aaeqacpnof6cffi6muyfwvvdobxd5bxlaheaho7zcxma5xgwjvgqaaaazwfjbgy",
    "ur:bytes/r/aafaacpn2ucd5cry4hkpe3lb4hkpfjfs7lubqeggijz2mtizhktukkwn33hbbta",
    "ur:bytes/r/aafqacpnxkl2iqrdbgflkx4t2qam77sst7grco7xnboryvresbmnybgxpe6zd4q",
    "ur:bytes/r/aagaacpnhdiy62siklfa5hxco7gdkfb3qrvk7hivpfmicagg73ptgwvv3xigv4a"
]

# Data parts 1, 3, 5, 7, and 9 plus repair parts 10 to 13 rebuild the message.
decoder = Decoder()
for part in [
    "ur:bytes/r/aaaqacpnaaaaca7nucxhgwibaciw5rs4656k35k427443inbamacnxoujm4ikdi",
    "ur:bytes/r/aabqacpndbjfiwlb2vpx66um3zwq4lweh45s3s3ejirat2gj4nfplrdu7wrz2si",
    "ur:bytes/r/aacqacpnswxkns6wbm7mjo77dop75cu6ojabfe3xxhjxchwtrvas7o2evlssc4y",
    "ur:bytes/r/aadqacpnur66r77ropycdqhg6znqlqfestsqpejhbiafbjz242nwojkqbq7chqq",
    "ur:bytes/r/aaeqacpnof6cffi6muyfwvvdobxd5bxlaheaho7zcxma5xgwjvgqaaaazwfjbgy",
    "ur:bytes/r/aafaacpn2ucd5cry4hkpe3lb4hkpfjfs7lubqeggijz2mtizhktukkwn33hbbta",
    "ur:bytes/r/aafqacpnxkl2iqrdbgflkx4t2qam77sst7grco7xnboryvresbmnybgxpe6zd4q",
    "ur:bytes/r/aagaacpnhdiy62siklfa5hxco7gdkfb3qrvk7hivpfmicagg73ptgwvv3xigv4a",
    "ur:bytes/r/aagqacpnn6zjfzz3of5j3a22kjov4f2iargrystsz2bi6p4f5qgfpyxdjdd5otq"
]:
    decoder.receive_part(part)
assert decoder.result == message
```

A message too large for GF(256): the CBOR byte string of `makeMessage(10000)`, `maxFragmentLen` 30.

```python
message = bytes([0x59, 0x27, 0x10]) + make_message(10000)
encoder = Encoder("bytes", message, 30)
n = encoder.seq_len
assert (n, encoder.fragment_len, encoder.checksum) == (334, 30, 3254201130)
assert encoder.part(1) == "ur:bytes/r/aaaqctwbaaacoe6b64vsuwjhcciw5rs4656k35k427443inbamacnxou6c4lxeq"
assert encoder.part(n + 1) == "ur:bytes/r/afhqctwb4gswq2clbt3qlsbedjq55pnqnxuehpsqvg72int2y4hzkrum33sghfi"
assert encoder.part(n + 400) == "ur:bytes/r/alpactwbmp4mt2bzcj7ygzvoflzo57moyocbhdcev5s6rpyp2ekpysobyz3gkxy"
assert hashlib.sha256(b"".join(encoder.part_bytes(k) for k in range(1, n + 401))).hexdigest() == "51fbe3a25870f0b63a1dc7ca07ee6ea722324ae1a152f1a958ebe8fbd71956c6"

# With every seventh data part missed, exactly that many repair parts finish the message.
decoder = Decoder()
missed = k = 0
while decoder.result is None:
    k += 1
    if k <= n and k % 7 == 0:
        missed += 1
    else:
        decoder.receive_part(encoder.part(k))
assert decoder.result == message and k - n == missed == 47
```

## 8. Q&A

### Why are the data parts not version 2 fixed-rate parts?

Earlier drafts of this proposal began a repair stream with the version 2 fixed-rate parts, so that a version 2 reader could finish from them. It could, but only if it read every one of them in the first pass. Animations start before the reader is in place, so the first frames are often missed, and a version 2 reader that missed any of them could use nothing after them. A stream that is unreadable to version 2 readers after its first pass gains little from being readable during it, and it pays for that with the less dense encoding in every data part. UR3 therefore gives up version 2 compatibility within a stream and keeps it between streams: an encoder sends version 2 to version 2 receivers.

### Why Base32 and not Bytewords?

Bytewords was designed to be read aloud and written down. Its minimal style, the first and last letters of each word, spends two letters on every byte. Nobody reads the frames of an animated QR code. In the alphanumeric mode URs use, Base32 carries five bytes in eight characters where Bytewords carries four: 25% more for the same number of characters ([Capacity](#capacity)). Base32 keeps every property the UR goals ask of the text: it uses the alphanumeric mode, it is case-agnostic, and it needs no escaping in a URI. It is a published, widely implemented standard. It costs about half a millisecond more per part on a Cortex-M4.

The change costs no compatibility, because no version 2 decoder can read a UR3 part whatever its text. Single-part URs keep Bytewords. They are the URs people copy, paste, and compare by eye, every existing decoder reads them, and the capacity of a single QR code is not what limits a transfer.

### Why not QR byte mode?

Byte mode would carry about 10% more per code than Base32 (eight bits per byte against 8.8), but it breaks two UR goals. Binary mode is not consistently supported by QR readers (SeedSigner's own SeedQR documentation warns that most readers misinterpret binary data), and binary data is not a URI. UR3 keeps the transparency of text.

### Why does a UR3 part carry its own CRC-32?

Bytewords appends a CRC-32 to every part it encodes; Base32 has no check of its own. A QR code's error correction catches most damage to a frame, but not all of it, and a UR can travel by channels that have none. The CRC-32 keeps the check every version 2 part has. A damaged repair part that slipped past it would corrupt every fragment it helped recover.

### Why Reed-Solomon and not RaptorQ?

RaptorQ ([RFC 6330](https://www.rfc-editor.org/rfc/rfc6330)) is a systematic fountain code that is almost MDS: it fails to decode from exactly `seqLen` symbols with small probability and needs one or two extra symbols to make failure negligible. It is designed for source blocks of up to 56,403 symbols and for broadcast networks where encoding and decoding speed at that scale matters. Its specification is long, with precoding stages and lookup tables that an implementer must reproduce exactly, and Qualcomm has filed patent disclosures against it at the IETF (disclosures [1553](https://datatracker.ietf.org/ipr/1553/), [1958](https://datatracker.ietf.org/ipr/1958/), and [2554](https://datatracker.ietf.org/ipr/2554/)). Animated QR messages have hundreds or a few thousand parts, where a dense Reed-Solomon code is fast enough, exactly MDS, and specified completely in the few pages of Section 3, from mathematics in use since 1960.

### Why GF(2^16) and not GF(256) blocks, as QR codes use?

A Reed-Solomon code over GF(256) has at most 256 points, so a message of more than about 128 fragments would have to be split into blocks, each with its own repair parts, the way large QR versions split their codewords into interleaved blocks. Blocks lose the property that matters most. The decoder must finish every block, so it waits for the unluckiest one, and repair parts for a block that is already complete are wasted. A 2,400-fragment message in 19 blocks, read at 90%, leaves each block about 13 fragments short after the first pass, with a standard deviation of 3.4. In simulation (`block_penalty_sim.py`) the blocks need about 406 repair frames after the first pass where one code over the whole message needs about 267: 1.17 frames shown per frame needed instead of 1.11. With a fixed assignment of repair parts to blocks, a reader whose sampling period divides the number of blocks can also keep seeing the same blocks' parts. GF(2^16) keeps one code over the whole message and the any-`seqLen` guarantee at every size a QR animation can carry, at the cost of 16-bit tables and of requiring even fragment lengths.

### Why an `r` prefix, and not a new path component, a new UR type, or a new scheme?

Each alternative fails in a deployed decoder:

* An extra path component sends every part to Sparrow's 2020-format decoder, which treats any part with more than three components as one of its own.
* A different UR type is fatal to bc-ur, URKit, foundation-ur-py, SeedSigner, and @ngraveio/bc-ur 1.x when a UR3 part is the first part read, because they record the type of the first part they parse and then reject every part of the real type.
* A different URI scheme is no longer a UR, and scanners route it to their other parsers. Sparrow, for one, ends the scan and returns the frame's text as the result.
* Reusing the version 2 `seq` syntax is misread as a fixed-rate or mixed part.

A `seq` component of one letter fails every version 2 sequence parser and keeps the part a three-component UR of the message's own type.

### Why may a UR3 stream not be sent to any receiver?

Because a version 2 receiver can read none of it. The encoder of an animated QR code gets no reply, so it cannot fall back after a failure; the user just sees a scan that never finishes, or in Sparrow, an error. The negotiation rule costs nothing for receivers that support version 3 and protects those that do not.

### Why not BBQr?

BBQr is simple and widely shipped. Coldcard Q speaks only BBQr, and Sparrow, Krux, BlueWallet, Nunchuk, and Bitcoin Safe show it as well (`wallet-animated-qr-survey-2026-12-14.md`). Its 8-character header is shorter than a UR3 header, which needs a checksum and the part numbers the code depends on, so at version 10, level L, a BBQr part carries 240 bytes where a UR3 part carries 230 ([Capacity](#capacity)). Its optional zlib encoding shrinks a typical PSBT by about a third (BBQr's own table: 32% to 38% for its sample PSBTs). Three things keep it from doing what UR3 does:

* **It is a loop.** A BBQr series is a fixed set of parts with no repair or mixed parts, so a missed part comes back one pass later, and its reception is the loop column of [Parts Needed](#parts-needed). For 20 KB in version 10 codes, the simulation (`chart_frames_data.py`) gives 199 frames for BBQr, 150 for a version 2 LT stream, and 97 for UR3 at a 90% read rate; 358, 229, and 125 at 70%. Zlib narrows the gap for a compressible file but does not change the shape: a loop's cost per part grows with the read loss and with display speed, and a UR3 stream's does not. Compression also helps least where the payloads are growing, because signatures and keys are random bytes; BBQr's own table shows a signed 100 KB transaction shrinking 23.5%.
* **It stops at 1,295 parts.** The part count is two base-36 digits. A 73 KB PSBT at the 30-byte fragments SeedSigner uses by default would need about 2,400 parts, so BBQr must use larger QR versions; Coldcard Q goes to version 15, 25, or 40 by design. That suits a Coldcard Q screen and camera, not every signing device.
* **It has no checksum.** The BBQr specification leaves error detection to the QR code's own error correction. That is a fair choice for a loop, where each part stands alone. With repair parts it is not, because one damaged part that slipped past the QR code's check would corrupt every fragment it helped recover; that is why each UR3 part carries a CRC-32.

Nothing in the repair code of [Section 3](#3-additions-to-the-consensus-stack) depends on the UR syntax, and a BBQr extension could carry it. BBQr's header has no field for a repair part, a stream ID, or a checksum, though, so that extension would need a new header and the same negotiation rule as UR3. This proposal targets the UR stack because that is where the readers are: 13 of the 15 wallets surveyed read UR2, and 7 read BBQr.

### Why is the code named by a letter and not by a field?

Earlier drafts carried a code identifier as a field of every part. The `seq` component already has to mark a UR3 part, so the letter does both jobs: `r` names the code in this document, and a later specification can name another code with another letter, which a decoder of this one rejects as it rejects any part it cannot parse.

A UR3 part sent on a binary channel, without its UR text, is therefore not self-describing: its bytes do not say which code they use. A channel that carries UR3 parts in binary must say so itself, as it must already say which UR type it carries.

### Why fixed fields and not a CBOR array?

Version 2 parts are CBOR arrays, and earlier drafts of UR3 kept that form. CBOR's strengths are that each value says what it is, so a reader needs no layout, and that deterministic CBOR gives one encoding for each value, which matters wherever bytes are hashed or signed. Neither applies to a part header. It has three fields that never change, and nothing hashes or signs it: the CRC-32 checks the bytes as sent. The type and length markers would cost about 7 bytes, 12 characters, in every frame. On the 30-byte frames of a small signing device, the header is most of the frame, so those characters are worth more there than anywhere else. The message inside the frames is untouched: it remains the dCBOR of its UR type.

### Why are the message length and checksum in the framed message, and not in every part?

A decoder needs them only at the end: the length to remove padding, the checksum to verify the message. Inside the framed message, the code protects them like any other data, and any `seqLen` parts recover them, so carrying them in every part would only repeat them. What a decoder needs before it can use a part stays in every part: the part number, which places the part in the code; the part count, which sets the size of the code and so cannot be recovered by it; and the stream ID, which keeps out parts of another message. The cost is that a decoder learns the message length only when it finishes, though it knows the number of parts from the first one.

### Why is the stream ID one byte?

Its job is to keep parts of another message out of this one, as when a wallet changes the PSBT it is showing while the reader is still scanning. A part of a different message is already rejected if its part count or fragment length differs. When both match, a one-byte ID lets it through one time in 256, and the message checksum, recovered at the end, catches it: the decoder reports an error and the reader scans again. That is rare enough that a second byte, about 1.6 characters per frame, does not pay for itself.
