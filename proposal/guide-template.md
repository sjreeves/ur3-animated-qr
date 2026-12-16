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

UR3 parts are written in Base32 rather than Bytewords. In the alphanumeric mode of a QR code, that carries about 25% more of the message per code.

### Scope

This document specifies the binary and textual form of UR3 parts, the arithmetic that produces them, and the behavior of encoders and decoders that use them. It changes nothing in BCR-2024-001. Single-part URs and version 2 multipart URs are unchanged, and a version 3 decoder reads them exactly as before. The fragment length, the fragmentation of the message, and the CRC-32 message checksum are used exactly as BCR-2024-001 specifies them.

### How to Read This Document

As with the MUR guide, read it from top to bottom once, then use it as a reference. Code extracts come from the Python reference implementation, `ur3.py`, and the module it builds on, `ur_repair.py`. Both use only the Python standard library; they should read as pseudocode to anyone who does not use Python. Every value in [Test Vectors](#7-test-vectors) is produced by `make_vectors_ur3.py` and checked by `test_vectors_ur3.py`.

### Terminology

**UR3 part**
: A multipart UR whose `seq` path component begins with `r`. Every part of a UR3 stream is a UR3 part.

**data part**
: A UR3 part whose `partNum` is in `1...seqLen`. It carries exactly one fragment.

**repair part**
: A UR3 part whose `partNum` is greater than `seqLen`. It carries a Reed-Solomon combination of every fragment.

**fixed-rate part** and **mixed part**
: The version 2 parts of BCR-2024-001.

**symbol**
: A 16-bit unit of a fragment, the unit the Reed-Solomon arithmetic works on.

**point**
: The field element that identifies a UR3 part in the code. No two parts of one message share a point until the points cycle, after more than 32,768 repair parts.

### Requirements

The key words "MUST", "MUST NOT", "REQUIRED", "SHALL", "SHALL NOT", "SHOULD", "SHOULD NOT", "RECOMMENDED", "MAY", and "OPTIONAL" in this document are to be interpreted as described in [RFC2119](https://tools.ietf.org/html/rfc2119).

## 2. Why UR3

### Parts Needed

The MUR guide explains why a repeating loop of fixed-rate parts stalls: a missed part comes back only one full pass later. With many parts, the last part missed in each pass sets the wait. LT mixed parts fix most of that, but an LT decoder can use a mixed part only once all but one of its fragments are known, and a mixed part whose fragments are already known is wasted. The decoder therefore needs more than `seqLen` parts, and how many more depends on luck and on the read rate.

The table below counts frames shown per frame needed, where 1.00 is one perfect pass; a reader that samples every second frame cannot do better than 2.00. Each cell is the mean over the trials, with the 95th percentile (the slowest run in 20) in parentheses. The LT column uses the BCR-2024-001 fragment chooser and peeling decoder exactly. The UR3 column is exact for any MDS code: the decoder finishes at the `seqLen`th distinct part it reads. BBQr, Coinkite's animated format, has only fixed parts, so every BBQr sender loops them and the loop column applies to it unchanged. The simulator is `reception_sim.py`.

{{table:reception}}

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

{{table:frame_rate}}

With a loop or an LT stream there is a best display speed, about the reader's own. Running three times faster costs the reader up to 1.8 times as long, and the sender does not know which speed is right for the reader in front of it. With a UR3 stream, every distinct frame the reader catches is useful, so running faster costs nothing. Its time falls to its floor once the display matches the reader and stays there. Only running slower than the reader wastes its time. A UR3 stream can therefore be shown at the speed of the fastest reader expected, and a slow reader finishes as fast as its own decoder allows.

The practical ceiling then becomes the camera. If the screen changes while a camera is capturing a frame, the capture holds parts of two QR codes and fails. Once a displayed frame lasts less than about two camera frames (67 ms for a 30-frame-per-second camera), more and more captures fail that way. The simulation leaves this effect out. The sender's own drawing speed can also limit a small device: SeedSigner's period, for example, is 167 ms plus however long it takes to draw the frame.

### Capacity

URs use the alphanumeric mode of QR codes, which has 45 characters and packs two of them into 11 bits. Bytewords (minimal style) spends two letters on every byte; Base32 spends eight characters on every five bytes. The table below gives, for common QR versions at error-correction levels L and M, the largest fragment whose whole part fits in one code, upper case, in alphanumeric mode, with the headers of a large message (`crypto-psbt`, part 1,234 of 2,000, a 60,000-byte message). Byte mode, which URs do not use, is shown for reference. So is a BBQr part in its Base32 encoding: its 8-character header is shorter than a UR3 header, and every part but the last carries a whole number of 5-byte groups. The measurement is `capacity.py`, using the segno QR encoder.

{{table:capacity}}

The gain multiplies the gains above. {{text:combined}}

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
{{src:gf_tables}}
```

```python
{{src:gf_mul}}
```

```python
{{src:gf_inv}}
```

A field of 65,536 elements allows up to 65,536 distinct points, so a message's parts never run out of points at sizes that QR codes can carry. See [Q&A](#why-gf216-and-not-gf256-blocks-as-qr-codes-use) for why this field and not GF(256).

Test vectors:

{{vectors:gf}}

### Symbols

Each fragment is read as a sequence of big-endian 16-bit symbols. If the fragment length is odd, one zero byte is appended. Every UR3 part therefore carries the same number of bytes of data, the *symbol length*: the fragment length rounded up to an even number. In a data part, that is the fragment followed, when the fragment length is odd, by one zero byte.

```python
{{src:to_symbols}}
```

```python
{{src:ur3.symbol_length}}
```

### Points

UR3 part `partNum` has point

```
x = partNum − 1                                           if partNum ≤ seqLen
x = seqLen + ((partNum − 1 − seqLen) mod (65536 − seqLen))  otherwise
```

So data part `partNum` has the point of fragment `i = partNum − 1`, and repair points start just above the last fragment point and cycle only after `65536 − seqLen` repair parts. UR3 is defined only for messages with `seqLen` ≤ 32,768, which guarantees at least `seqLen` distinct repair points.

```python
{{src:ur3.part_point}}
```

### Cauchy Coefficients

The coefficient that weights fragment point `y` in repair row `x` is

```
c(x, y) = 1 / (x XOR y)
```

The matrix of these coefficients over any set of repair points and fragment points is a Cauchy matrix, and every square submatrix of a Cauchy matrix is invertible. That property is what makes any `seqLen` distinct parts sufficient: whichever fragments are missing, the repair rows received restricted to those fragments form an invertible square matrix. Because repair points and fragment points never coincide, `x XOR y` is never zero.

```python
{{src:cauchy}}
```

### Part Data

The data of a data part is its fragment, padded to the symbol length. Symbol `k` of the data of repair part `partNum` is the sum over every fragment `i` of `c(x, i) × symbol k of fragment i`, where `x` is the part's point. The reference computes repair data by the repair part's index after the data parts, `repairNum = partNum − seqLen`; the point is the same.

```python
{{src:ur3.Encoder.part_data}}
```

```python
{{src:_mul_add}}
```

```python
{{src:repair_point}}
```

```python
{{src:repair_symbols}}
```

```python
{{src:repair_data}}
```

### Part Serialization

A UR3 part is serialized as a CBOR array of six elements, written in [CDDL](https://tools.ietf.org/html/rfc8610):

```
ur3-part = [
	uint32 partNum,
	uint seqLen,
	uint messageLen,
	uint32 checksum,
	bytes data,
	uint codeID
]
```

* `partNum` is the part's 1-based number. `seqLen`, `messageLen`, and `checksum` have the meanings and encodings that BCR-2024-001 gives them.
* `data` is the part data above, exactly the symbol length.
* `codeID` MUST be `1`, which identifies the code in this document. A decoder MUST ignore a part with any other `codeID`.

The sixth element keeps UR3 parts distinct from fixed-rate and mixed parts, which are five-element arrays, on channels that carry parts in binary form rather than as URs.

### Base32

The text of a UR3 part is the Base32 encoding of the CBOR array followed by its CRC-32. Base32 is the encoding of [RFC 4648](https://www.rfc-editor.org/rfc/rfc4648) section 6, with these rules:

* The alphabet is `A`–`Z` followed by `2`–`7`. Every character is in the QR alphanumeric set and none needs escaping in a URI.
* There are no padding characters.
* The canonical form is lower case, as for the rest of a UR. A QR code carries the whole UR in upper case.
* A decoder MUST accept either case and MUST reject text that is not canonical: a character outside the alphabet, a length that no byte string encodes to (1, 3, or 6 modulo 8), or nonzero bits after the last whole byte. Every byte string therefore has exactly one text.
* The CRC-32 is the one Bytewords uses, computed over the CBOR array and appended as four bytes, big-endian, before encoding. A decoder MUST reject a part whose CRC-32 does not match.

```python
{{src:ur3.base32_encode}}
```

```python
{{src:ur3.base32_decode}}
```

```python
{{src:ur3.payload_encode}}
```

```python
{{src:ur3.payload_decode}}
```

Test vectors, from RFC 4648 section 10 with the padding removed:

{{vectors:base32}}

### Textual Form

As a UR, a UR3 part is:

```
ur:<type>/r<partNum>-<seqLen>/<payload>
```

where `<payload>` is the Base32 text above. `partNum` and `seqLen` in the `seq` component MUST equal the first two elements of the array. In a QR code the whole part is upper case, for example `UR:BYTES/R10-9/QYFASGIB…`, and is encoded in alphanumeric mode.

## 4. The Encoder

### Stream

A UR3 stream is UR3 parts `1`, `2`, `3`, and so on, indefinitely: the `seqLen` data parts, then repair parts. An encoder SHOULD start at part 1 and, unless it loops a precomputed list ([Cost and Memory](#cost-and-memory)), SHOULD NOT repeat a part number while it has unused ones: every new part is new information to the receiver, and a repeated one is not. A UR3 stream contains no version 2 parts.

A message that fits in one fragment is sent as a single-part UR, in Bytewords, exactly as in version 2. A single-part UR has no version.

```python
{{src:ur3.Encoder.part}}
```

### When to Send a UR3 Stream

An animated QR code is one-way: the receiver cannot tell the sender what it reads, so the encoder cannot ask. An encoder MUST NOT send a UR3 stream unless it knows the receiver supports version 3. Two cases give it that knowledge:

* **Configuration.** The user enables UR3 for a paired device or wallet, as a setting. This is the only way to choose UR3 for a first transfer, such as an unsigned PSBT going to a signing device.
* **A round trip.** Many QR exchanges come in pairs: a wallet shows an unsigned PSBT and the signing device shows the signed one back. When the first leg arrived as a UR3 stream, the second leg MAY be sent as one, because the sender of the first leg is the receiver of the second. So an encoder that sends a UR3 stream where it expects a reply MUST be able to read a UR3 reply. This lets a signing device answer in UR3 with no setting of its own.

Otherwise the encoder MUST send a version 2 stream. [Section 6](#6-compatibility-with-version-2-decoders) shows why.

### Frame Period

A receiver of a UR3 stream uses every distinct frame it reads. Showing frames faster than a receiver can decode costs that receiver nothing, and showing them slower wastes its time ([Frame Rate](#frame-rate)). An encoder sending a UR3 stream SHOULD therefore choose its frame period for the fastest receiver it expects, not the slowest. The useful limit is about two frame periods of the receiving camera, 67 ms for a camera that captures 30 frames a second. An encoder sending a version 2 stream has no such freedom, and should keep choosing its frame period for its slowest receiver.

### Fragment Length and QR Version

The fragment length is chosen exactly as in BCR-2024-001, from the encoder's minimum and maximum fragment lengths. For every message partitioned that way,

```
fragmentLen = ceil(messageLen / seqLen)
```

because the partition uses `seqLen = ceil(messageLen / fragmentLen)` fragments of length `fragmentLen = ceil(messageLen / c)` for some fragment count `c` ≥ `seqLen`. So `messageLen / seqLen` ≥ `messageLen / c`, giving `ceil(messageLen / seqLen)` ≥ `fragmentLen`; and `seqLen × fragmentLen` ≥ `messageLen` gives the reverse. A decoder can therefore check the length of a part's data even when that part is the first it reads.

A UR3 part is shorter than a version 2 part carrying the same fragment, so an encoder that keeps its QR version can raise its maximum fragment length by about a quarter ([Capacity](#capacity)). Parts grow by one character when `partNum` gains a digit. An encoder that holds the QR version fixed for the whole animation MUST size it for the longest part it will show.

### Cost and Memory

Producing one repair part takes `seqLen` coefficient computations and `seqLen × ceil(fragmentLen / 2)` multiply-adds, reading every byte of the message once. It needs nothing beyond the message, one output buffer, and the optional multiplication tables; earlier parts are not kept. An encoder can therefore produce a UR3 stream in either of two ways:

* **Generated as shown.** Produce each part just before showing it. Memory stays at the message, one buffer, and one QR image, and the time per frame grows with the message ([Computational Cost](#computational-cost)). This suits large messages on devices without room to store frames.
* **Precomputed and looped.** Produce data parts `1` to `seqLen` and repair parts `seqLen + 1` to `seqLen + R` once, store them as text or as QR images, and show the list repeatedly. A receiver that misses at most `R` distinct parts of one pass completes within that pass, wherever in the list it started. This suits devices that cannot afford to build a QR image every frame. An encoder MAY loop such a list. It SHOULD choose `R` from the read rates it expects: `R = seqLen / 3`, for example, covers readers that miss a quarter of each pass.

A looped list of version 2 parts gives no such guarantee: whether its mixed parts cover the fragments a reader missed is luck.

## 5. The Decoder

### Validating Incoming Parts

A version 3 decoder recognizes a UR3 part by its three path components and the `r` at the start of the `seq` component. It MUST reject a UR3 part unless:

* the payload is canonical Base32 and its CRC-32 matches;
* the CBOR array has six elements and `codeID` is `1`;
* `partNum` and `seqLen` agree with the `seq` component, `partNum` ≥ 1, and 2 ≤ `seqLen` ≤ 32,768;
* `seqLen`, `messageLen`, and `checksum` match the parts already received;
* the length of `data` is `ceil(messageLen / seqLen)` rounded up to an even number; and
* in a data part with an odd fragment length, the last byte of `data` is zero.

A decoder SHOULD fix the message type and parameters only from a part that has passed every check, so that a damaged or foreign first frame cannot commit it to the wrong message. A decoder MUST ignore a part whose point it already holds.

A version 3 decoder MUST also read single-part URs and version 2 streams. Version 2 parts and UR3 parts with the same `seqLen`, `messageLen`, and `checksum` describe the same fragments, so a decoder MAY combine them.

```python
{{src:ur3.Decoder.receive_part}}
```

### Decoder State

The decoder keeps the state BCR-2024-001 describes, the simple and mixed parts of the LT decoder, plus the repair rows received, keyed by point. Fragments become known from data parts, from fixed-rate parts, from LT peeling of mixed parts, or from solving repair rows.

### Solving

Let `e` be the number of fragments still unknown. As soon as the decoder holds at least `e` repair rows, it can recover every missing fragment:

1. Choose any `e` of the repair rows.
2. From each chosen row, subtract (XOR away) the contribution `c(x, y_i) × fragment i` of every known fragment. What remains is a combination of the `e` missing fragments only. The reference does this as parts arrive (`_add_repair` for a new row, `_simple` for a new fragment), so at the end it is already done.
3. Solve the `e × e` system whose matrix has entries `c(x, y)` for the chosen repair points `x` and missing fragment points `y`. The matrix is a Cauchy matrix and always invertible. Its inverse has a closed form, computed below in `O(e^2)` operations; Gaussian elimination gives the same result.
4. Process each recovered fragment as a simple part, so the LT decoder can use it too.

```python
{{src:Decoder._add_repair}}
```

```python
{{src:Decoder._try_repair}}
```

```python
{{src:cauchy_inverse}}
```

When every fragment is known, the decoder joins the fragments, removes padding beyond `messageLen`, and verifies the CRC-32 checksum, exactly as in BCR-2024-001.

### Progress

Unlike an LT decoder, which can only estimate progress, a decoder of a UR3 stream knows it exactly: it is done when known fragments plus repair rows reach `seqLen`. A decoder SHOULD report progress as `(known fragments + repair rows) / seqLen`.

### Implementation Notes

* A decoder SHOULD do step 2 incrementally: subtract each known fragment from each stored repair row as either arrives, so the work is spread over the time the parts take to arrive. Left to the end, step 2 adds `e × (seqLen − e) × ceil(fragmentLen / 2)` multiply-adds to the final step ([Computational Cost](#computational-cost)). The reference implementation does it incrementally.
* Keeping fragments in logarithm form saves one table lookup per multiply-add.
* The logarithm and antilogarithm tables take 256 KB as 16-bit arrays; the reference doubles the antilogarithm table to avoid a modulo. They are optional. A device without that memory can build a 128-byte table for each coefficient as it uses it (the "small tables" of [Computational Cost](#computational-cost), 2 to 4 times slower), or multiply by shifts and XORs with no tables at all.
* Memory beyond the message itself is one row of the symbol length per repair part held, and at most `seqLen` rows are ever needed.

## 6. Compatibility With Version 2 Decoders

No version 2 decoder can use any part of a UR3 stream. What matters is that it rejects them cleanly. The table records, for widely used decoders, what happens when a UR3 part arrives. "Source" means the code path was read at the commit given; "Run" means streams of `r`-prefixed parts were fed to the decoder.

| Decoder | Used by | What happens on a UR3 part | Checked |
|---|---|---|---|
| bc-ur (C++), Blockchain Commons | — | `parse_sequence_component` throws inside `receive_part`'s catch-all, which returns `false`. The part's type is recorded first, but it is the message's own type. | Source, 4479fb8 |
| URKit (Swift), Blockchain Commons | — | `Scanner.scanInt` fails on `r`; `receivePart` catches and returns `false`. | Source, ebba59b |
| foundation-ur-py (Python) | — | `int("r1")` raises inside `receive_part`, which returns `False` before the payload is decoded. | Run with UR3 streams, a371f63 (`compat/py_decoders_ur3-results-2026-12-14.md`) |
| SeedSigner `helpers/ur2` (Python) | SeedSigner | Same as foundation-ur-py. | Run with UR3 streams, 2cd00e2 |
| Hummingbird (Java) | Sparrow | Sparrow first asks whether the text is a 2020-format part: a payload with none of `b`, `i`, or `o` and at least one digit is sent to the 2020 decoder. Base32 has digits, so a UR3 part goes there when its payload happens to lack all three letters, with probability (29/32)^length: 0.04% for 80 characters (30-byte fragments), less for longer parts. The 2020 decoder then fails its digest check and Sparrow ends the scan with an error. Every other UR3 part goes to Hummingbird's version 2 decoder, whose `(\d+)-(\d+)` pattern does not match; `receivePart` returns `false`, and the scan dialog ignores it. | Source, 77025ee and Sparrow 97b3044; routing rate measured by `compat/sparrow_router_ur3.py` |
| cUR (C) | Jade | Digits-only sequence parser returns `UR_DECODER_ERROR_INVALID_SEQUENCE_COMPONENT`, which is not terminal; Jade keeps scanning. cUR fixes the type only from a fully valid part. | Source, 1af835f and Jade f68906d |
| ur (Rust, `dspicher/ur-rs`) | — | `parse::<usize>` fails and `receive` returns `Err(InvalidIndices)` before changing state. What the application does with the error is up to it. | Source, 9b3064d |
| @ngraveio/bc-ur 1.1.13 (JavaScript) | BlueWallet | `Number("r1")` is `NaN`, `NaN >>> 0` is 0, and `receivePart` throws `InvalidSequenceComponentError` to its caller. BlueWallet's scan handler catches the error and discards its decoder. | Source, npm 1.1.13 and BlueWallet bd2afce |
| @ngraveio/bc-ur 2.0.0-beta.10 (TypeScript) | — | `UR.fromString` fails its validation pattern and `receivePartUr` throws to its caller. | Source, npm 2.0.0-beta.10 |

Three conclusions follow.

* **No version 2 decoder misreads a UR3 part as data.** Every one rejects it at the `seq` component, before using its payload, except in Sparrow's rare case, where the scan stops with an error rather than a wrong result.
* **A version 2 receiver cannot read a UR3 stream.** It never completes. Sparrow may end the scan with an error; the others keep scanning.
* **A stray UR3 part does not spoil a version 2 scan** in the decoders above, except in BlueWallet, which starts over, and in Sparrow's rare case. The streams in `compat/streams_ur3.json` test this; `compat/py_decoders_ur3.py` feeds them to the Python decoders.

That is why [Section 4](#when-to-send-a-ur3-stream) forbids sending UR3 streams blind.

## 7. Test Vectors

Points for a message of nine fragments:

{{vectors:points}}

All further vectors use the message from the bc-ur `test_ur_encoder` test: the CBOR byte string of `makeMessage(256)` (seed `"Wolf"`), encoded with `maxFragmentLen` 30. Its fragments are those of bc-ur's expected fixed-rate parts. The fragment length, 29, is odd, so every part carries 30 bytes of data.

{{vectors:small}}

A message too large for GF(256): the CBOR byte string of `makeMessage(10000)`, `maxFragmentLen` 30.

{{vectors:large}}

## 8. Q&A

### Why are the data parts not version 2 fixed-rate parts?

Earlier drafts of this proposal began a repair stream with the version 2 fixed-rate parts, so that a version 2 reader could finish from them. It could, but only if it read every one of them in the first pass. Animations start before the reader is in place, so the first frames are often missed, and a version 2 reader that missed any of them could use nothing after them. A stream that is unreadable to version 2 readers after its first pass gains little from being readable during it, and it pays for that with the less dense encoding in every data part. UR3 therefore gives up version 2 compatibility within a stream and keeps it between streams: an encoder sends version 2 to version 2 receivers.

### Why Base32 and not Bytewords?

Bytewords was designed to be read aloud and written down. Its minimal style, the first and last letters of each word, spends two letters on every byte. Nobody reads the frames of an animated QR code. In the alphanumeric mode URs use, Base32 carries five bytes in eight characters where Bytewords carries four, about 25% more of the message per QR code ([Capacity](#capacity)). Base32 keeps every property the UR goals ask of the text: it uses the alphanumeric mode, it is case-agnostic, and it needs no escaping in a URI. It is a published, widely implemented standard. It costs about half a millisecond more per part on a Cortex-M4.

The change costs no compatibility, because no version 2 decoder can read a UR3 part whatever its text. Single-part URs keep Bytewords. They are the URs people copy, paste, and compare by eye, every existing decoder reads them, and the capacity of a single QR code is not what limits a transfer.

### Why not QR byte mode?

Byte mode would carry about 10% more per code than Base32 (eight bits per byte against 8.8), but it breaks two UR goals. Binary mode is not consistently supported by QR readers (SeedSigner's own SeedQR documentation warns that most readers misinterpret binary data), and binary data is not a URI. UR3 keeps the transparency of text.

### Why does a UR3 part carry its own CRC-32?

Bytewords appends a CRC-32 to every part it encodes; Base32 has no check of its own. A QR code's error correction catches most damage to a frame, but not all of it, and a UR can travel by channels that have none. The CRC-32 keeps the check every version 2 part has. A damaged repair part that slipped past it would corrupt every fragment it helped recover.

### Why Reed-Solomon and not RaptorQ?

RaptorQ ([RFC 6330](https://www.rfc-editor.org/rfc/rfc6330)) is a systematic fountain code that is almost MDS: it fails to decode from exactly `seqLen` symbols with small probability and needs one or two extra symbols to make failure negligible. It is designed for source blocks of up to 56,403 symbols and for broadcast networks where encoding and decoding speed at that scale matters. Its specification is long, with precoding stages and lookup tables that an implementer must reproduce exactly, and Qualcomm has filed patent disclosures against it at the IETF (disclosures [1553](https://datatracker.ietf.org/ipr/1553/), [1958](https://datatracker.ietf.org/ipr/1958/), and [2554](https://datatracker.ietf.org/ipr/2554/)). Animated QR messages have hundreds or a few thousand parts, where a dense Reed-Solomon code is fast enough, exactly MDS, and specified completely in the few pages of Section 3, from mathematics in use since 1960.

### Why GF(2^16) and not GF(256) blocks, as QR codes use?

A Reed-Solomon code over GF(256) has at most 256 points, so a message of more than about 128 fragments would have to be split into blocks, each with its own repair parts, the way large QR versions split their codewords into interleaved blocks. Blocks lose the property that matters most. The decoder must finish every block, so it waits for the unluckiest one, and repair parts for a block that is already complete are wasted. A 2,400-fragment message in 19 blocks, read at 90%, leaves each block about 13 fragments short after the first pass, with a standard deviation of 3.4. In simulation (`block_penalty_sim.py`) the blocks need about 406 repair frames after the first pass where one code over the whole message needs about 267: 1.17 frames shown per frame needed instead of 1.11. With a fixed assignment of repair parts to blocks, a reader whose sampling period divides the number of blocks can also keep seeing the same blocks' parts. GF(2^16) keeps one code over the whole message and the any-`seqLen` guarantee at every size a QR animation can carry, at the cost of 16-bit tables and of padding odd-length fragments by one byte.

### Why an `r` prefix, and not a new path component, a new UR type, or a new scheme?

Each alternative fails in a deployed decoder:

* An extra path component sends every part to Sparrow's 2020-format decoder, which treats any part with more than three components as one of its own.
* A different UR type is fatal to bc-ur, URKit, foundation-ur-py, SeedSigner, and @ngraveio/bc-ur 1.x when a UR3 part is the first part read, because they record the type of the first part they parse and then reject every part of the real type.
* A different URI scheme is no longer a UR, and scanners route it to their other parsers. Sparrow, for one, ends the scan and returns the frame's text as the result.
* Reusing the version 2 `seq` syntax is misread as a fixed-rate or mixed part.

A letter at the start of the `seq` component fails every version 2 integer parser and keeps the part a three-component UR of the message's own type.

### Why may a UR3 stream not be sent to any receiver?

Because a version 2 receiver can read none of it. The encoder of an animated QR code gets no reply, so it cannot fall back after a failure; the user just sees a scan that never finishes, or in Sparrow, an error. The negotiation rule costs nothing for receivers that support version 3 and protects those that do not.

### Why not BBQr?

BBQr is simple and widely shipped. Coldcard Q speaks only BBQr, and Sparrow, Krux, BlueWallet, Nunchuk, and Bitcoin Safe show it as well (`wallet-animated-qr-survey-2026-12-14.md`). Its 8-character header is shorter than a UR3 header, so at version 10, level L, a BBQr part carries 240 bytes where a UR3 part carries 208 ([Capacity](#capacity)). Its optional zlib encoding shrinks a typical PSBT by about a third (BBQr's own table: 32% to 38% for its sample PSBTs). Three things keep it from doing what UR3 does:

* **It is a loop.** A BBQr series is a fixed set of parts with no repair or mixed parts, so a missed part comes back one pass later, and its reception is the loop column of [Parts Needed](#parts-needed). For 20 KB in version 10 codes, the simulation (`chart_frames_data.py`) gives 199 frames for BBQr, 153 for a version 2 LT stream, and 108 for UR3 at a 90% read rate; 358, 233, and 138 at 70%. Zlib narrows the gap for a compressible file but does not change the shape: a loop's cost per part grows with the read loss and with display speed, and a UR3 stream's does not. Compression also helps least where the payloads are growing, because signatures and keys are random bytes; BBQr's own table shows a signed 100 KB transaction shrinking 23.5%.
* **It stops at 1,295 parts.** The part count is two base-36 digits. A 73 KB PSBT at the 30-byte fragments SeedSigner uses by default would need about 2,400 parts, so BBQr must use larger QR versions; Coldcard Q goes to version 15, 25, or 40 by design. That suits a Coldcard Q screen and camera, not every signing device.
* **It has no checksum.** The BBQr specification leaves error detection to the QR code's own error correction. That is a fair choice for a loop, where each part stands alone. With repair parts it is not, because one damaged part that slipped past the QR code's check would corrupt every fragment it helped recover; that is why each UR3 part carries a CRC-32.

Nothing in the repair code of [Section 3](#3-additions-to-the-consensus-stack) depends on the UR syntax, and a BBQr extension could carry it. BBQr's header has no field for a repair part or a code identifier, though, so that extension would need a new header and the same negotiation rule as UR3. This proposal targets the UR stack because that is where the readers are: 13 of the 15 wallets surveyed read UR2, and 7 read BBQr.

### Why does a UR3 part carry a code identifier?

The `r` prefix distinguishes UR3 parts in URs, but MUR can be carried on binary channels where parts are bare CBOR arrays. The sixth element keeps UR3 parts distinguishable there, and lets a later specification define a different code without a new syntax.
