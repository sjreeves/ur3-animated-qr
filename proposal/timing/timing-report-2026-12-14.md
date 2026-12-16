# UR3 Repair Parts: Computational Cost

Companion measurements for the UR3 repair-parts proposal. December 14, 2026; revised December 16, 2026.

## Summary

* **Per frame, the cost is small everywhere.** Producing a repair part costs about one multiply-add (one field multiplication and one XOR) per two bytes of message, plus one coefficient per part. Absorbing an arriving repair part at the receiver costs the same. For messages up to 70 KB on a 120 MHz Cortex-M4, the class of chip in the Coldcard Q, that is at most about 7 ms with full lookup tables, 23 ms with small tables, and 73 ms with no tables. Wallets show animated QR frames every 125 to 450 ms.
* **The receiver pays once more at the end.** It solves for the missing parts in one step whose cost grows with the number of missing parts times the missing bytes. Signing devices receive unsigned PSBTs, which stayed under 15 KB in the post-quantum study, so the 20 KB rows bound them. For those, the solve takes at most about 0.2 s at Jade-size frames and 0.9 s at SeedSigner-size frames with 30% of the first pass missed (small tables, Cortex-M4). Coordinators receive the large signed PSBTs, and a desktop solves the worst 70 KB case in 24 ms.
* **The trade is lopsided.** Each repair stream in the table at the end saves 10 to 150 seconds of scanning, and the extra computation costs 0.02 to 2.6 seconds on a microcontroller, or milliseconds on a desktop.
* **Two gaps remain.** The device figures come from exact instruction counts in an emulator, not from hardware, so treat them as good to within a factor of two until someone runs `rs16.c` on a board. And pure Python on SeedSigner's Pi Zero was not measured.

## What Was Measured, and How

**Kernels.** `rs16.c` implements the arithmetic of Section 3 of the implementation guide in freestanding C (no C library), so the same file builds for a desktop and for microcontrollers. It also implements the version 2.1 mixed-part encoder (the SHA-256-seeded Xoshiro256\*\* fragment chooser plus XOR) as a baseline, and the Bytewords and Base32 text encoders. Every kernel was checked against the Python reference `ur_repair.py`:

* repair data for six repair numbers on two messages, by all three multiply methods;
* decoding of a third of each message's fragments, by all three methods;
* 32 fragment-chooser vectors per message; and
* the Bytewords text of a repair part.

All matched byte for byte.

**Three ways to multiply**, because signing devices differ in memory:

| Method | Memory | Used for |
|---|---|---|
| Tables | 256 KB of logarithm tables (384 KB as built here) | Phones, desktops, and devices with the RAM to spare |
| Small tables | 128 bytes per coefficient, built on the fly; coefficients by batch inversion | Microcontrollers |
| No tables | None; multiply by shifts and XORs | The smallest devices |

**Desktop.** Wall-clock time on this machine: one core of an Intel Xeon at 2.3 GHz, GCC 13.3 at `-O2`, best of five runs.

**Signing devices.** There was no hardware here, so the same C was cross-compiled with Zig 0.17.1 (clang, `-O2`) and run in the Unicorn emulator, which counts executed instructions exactly. All 750 emulated kernel calls returned the same values as the native build. The targets:

| Emulated CPU | Stands for | Clock used |
|---|---|---|
| Cortex-M4 (Thumb-2) | Coldcard Q (STM32L4S5) | 120 MHz |
| RV32IMC | Jade and Jade Plus, which use Xtensa ESP32 and ESP32-S3 chips the emulator cannot run | 240 MHz |
| ARM1176 | SeedSigner's Pi Zero 1.3, for a C extension | 1 GHz |

Time is estimated as (instructions + loads + 2 per taken branch) / clock. That is a planning figure for zero-wait-state memory. Flash wait states, caches, and PSRAM (the slower external RAM on ESP32 boards) can make a real device slower. In particular, the 256 KB tables would live in PSRAM on an ESP32 and miss the cache, which is why the small-tables method is the one to use there.

**Workloads.** Message sizes come from the post-quantum payload study:

* 3 KB: a one-input signed PSBT;
* 20 KB: ten inputs with a stateful hash-based signature, or the largest unsigned PSBTs; and
* 70 KB: ten inputs with a stateless hash-based signature.

Fragment sizes are wallet defaults: SeedSigner's 30 bytes, Jade's 68, and a larger 138.

## Where the Work Falls

| Who | When | Work |
|---|---|---|
| Encoder | Each repair part | One row: every fragment times its coefficient, summed |
| Decoder | Each repair part that arrives | The same row work, removing the fragments it already has |
| Decoder | Once, when known fragments plus repair parts reach `seqLen` | Solve for the missing fragments |

A decoder should do the per-frame row work as parts arrive. A decoder that saves everything for the end adds (missing parts) × (row work) to the final solve; for 70 KB at 30-byte fragments with 30% missed, that would add about 3 s with tables and 12 s with small tables on the Cortex-M4.

## Per-Frame Cost on Signing Devices

Milliseconds to produce one part (encoder) or absorb one repair part (decoder; the decoder's figure is about 10% lower because it skips the missing fragments):

| Message | Fragment | Parts | 2.1 mixed part, M4 | Tables, M4 | Small tables, M4 | No tables, M4 | Small tables, ESP32-class | Small tables, Pi Zero (C) |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 3 KB | 30 B | 100 | 0.13 | 0.29 | 0.94 | 3.06 | 1.15 | 0.21 |
| 20 KB | 68 B | 295 | 0.80 | 1.65 | 4.06 | 18.9 | 4.21 | 0.78 |
| 20 KB | 30 B | 667 | 1.24 | 1.90 | 6.42 | 20.6 | 7.75 | 1.40 |
| 70 KB | 138 B | 508 | 0.95 | 5.40 | 11.1 | 63.5 | 9.83 | 1.87 |
| 70 KB | 68 B | 1,030 | 2.50 | 5.77 | 14.6 | 66.2 | 14.9 | 2.76 |
| 70 KB | 30 B | 2,334 | 5.63 | 6.63 | 23.4 | 72.8 | 27.6 | 5.00 |

A repair part costs 1.2 to 6 times as much as a version 2.1 mixed part with tables, and 4 to 12 times as much with small tables. The cost tracks message size, not fragment size, because every byte of the message enters every repair part. Building the full tables once at startup takes 5.69 ms on the Cortex-M4.

## End-of-Transfer Cost

Milliseconds to solve for the missing parts once enough repair parts have arrived, with 10% or 30% of the fixed-rate parts missed:

| Message | Fragment | Missing parts | Tables, M4 | Small tables, M4 | No tables, M4 | Small tables, ESP32-class | Small tables, Pi Zero (C) | Tables, desktop (measured) |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 3 KB | 30 B | 10 (10%) | 0.51 | 2.61 | 4.74 | 1.98 | 0.37 | 0.00 |
| 3 KB | 30 B | 30 (30%) | 4.49 | 20.6 | 39.7 | 16.4 | 3.04 | 0.03 |
| 20 KB | 68 B | 30 (10%) | 6.98 | 25.0 | 70.1 | 19.1 | 3.59 | 0.04 |
| 20 KB | 68 B | 89 (30%) | 61.2 | 212 | 609 | 164 | 30.9 | 0.47 |
| 20 KB | 30 B | 67 (10%) | 22.3 | 103 | 198 | 81.7 | 15.2 | 0.19 |
| 20 KB | 30 B | 200 (30%) | 198 | 910 | 1757 | 724 | 134 | 1.92 |
| 70 KB | 138 B | 51 (10%) | 33.2 | 91.9 | 360 | 67.8 | 13.0 | 0.21 |
| 70 KB | 138 B | 152 (30%) | 294 | 801 | 3186 | 594 | 114 | 1.98 |
| 70 KB | 68 B | 103 (10%) | 81.9 | 290 | 820 | 222 | 41.8 | 0.62 |
| 70 KB | 68 B | 309 (30%) | 736 | 2594 | 7370 | 1994 | 375 | 5.96 |
| 70 KB | 30 B | 233 (10%) | 269 | 1263 | 2409 | 996 | 185 | 2.58 |
| 70 KB | 30 B | 700 (30%) | 2424 | 11428 | 21789 | 9006 | 1671 | 24.2 |

The cost grows as (missing parts) × (missing bytes), so it falls when fragments are larger: the same 70 KB message solves 7 to 14 times faster at 138-byte fragments than at 30-byte fragments, depending on the method. The expensive rows are 70 KB messages, and those travel from the signing device to the coordinator, where the right-hand column applies.

## Desktop Cost (Measured)

| Message | Fragment | Parts | 2.1 mixed part | Repair part, tables | Repair part, small tables | Final solve, 30% missing, tables |
|---:|---:|---:|---:|---:|---:|---:|
| 3 KB | 30 B | 100 | 0.7 µs | 1.3 µs | 7.7 µs | 0.03 ms |
| 20 KB | 68 B | 295 | 1.3 µs | 8.1 µs | 30.4 µs | 0.47 ms |
| 20 KB | 30 B | 667 | 2.4 µs | 8.4 µs | 53.9 µs | 1.92 ms |
| 70 KB | 138 B | 508 | 2.7 µs | 27.3 µs | 69.2 µs | 1.98 ms |
| 70 KB | 68 B | 1,030 | 4.0 µs | 28.1 µs | 109.8 µs | 5.96 ms |
| 70 KB | 30 B | 2,334 | 9.7 µs | 28.9 µs | 198.0 µs | 24.22 ms |

## Pure Python (Measured on the Desktop)

SeedSigner decodes and encodes UR in Python. These are one simulated transfer each, through the reference implementation: the same message, the same read pattern, a version 2.1 stream against a repair stream. CPU time includes parsing every part.

| Message | Fragment | Parts | Read rate | Frames shown, 2.1 | Frames shown, repair | Decoder CPU, 2.1 | Decoder CPU, repair | One mixed part | One repair part |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 3 KB | 30 B | 100 | 90% | 116 | 107 | 2 ms | 4 ms | 0.03 ms | 0.46 ms |
| 3 KB | 30 B | 100 | 70% | 181 | 145 | 4 ms | 12 ms | 0.03 ms | 0.46 ms |
| 20 KB | 68 B | 295 | 90% | 370 | 321 | 13 ms | 49 ms | 0.08 ms | 2.29 ms |
| 20 KB | 68 B | 295 | 70% | 540 | 413 | 23 ms | 153 ms | 0.08 ms | 2.29 ms |
| 20 KB | 30 B | 667 | 90% | 888 | 748 | 66 ms | 164 ms | 0.12 ms | 2.23 ms |
| 20 KB | 30 B | 667 | 70% | 1,424 | 947 | 165 ms | 444 ms | 0.12 ms | 2.23 ms |
| 70 KB | 138 B | 508 | 90% | 663 | 566 | 48 ms | 347 ms | 0.12 ms | 6.42 ms |
| 70 KB | 138 B | 508 | 70% | 1,039 | 701 | 102 ms | 849 ms | 0.12 ms | 6.42 ms |
| 70 KB | 68 B | 1,030 | 90% | 1,363 | 1,145 | 182 ms | 705 ms | 0.16 ms | 6.81 ms |
| 70 KB | 68 B | 1,030 | 70% | 2,242 | 1,473 | 433 ms | 2213 ms | 0.16 ms | 6.81 ms |

In Python, a repair part costs 15 to 55 times a mixed part, and decoding a repair stream costs 2 to 8 times as much CPU as decoding a version 2.1 stream. Both factors should carry over to a slower machine running the same interpreter, but the absolute times on a Pi Zero were not measured. These figures were measured when the reference decoder left the row work to the end. It now does that work as parts arrive, which leaves the total about the same and shortens the wait after the last part; a SeedSigner implementation could also use a small C extension, which the ARM1176 column above puts at a few milliseconds per frame.

## Text Encoding

Bytewords and Base32 both cost well under a millisecond per part. For a 1,150-byte part on the Cortex-M4, Bytewords takes 0.29 ms and Base32 takes 0.78 ms, both including the CRC-32 checksum. The choice of text encoding is a capacity question, not a computing question.

## What It Buys

Frames saved in one simulated transfer by a repair stream instead of a version 2.1 stream, against the computation that the receiver adds at the end:

| Message | Fragment | Read rate | Frames saved | Scan time saved at 200 ms per frame | Final solve, small tables, Cortex-M4 | Final solve, tables, desktop |
|---:|---:|---:|---:|---:|---:|---:|
| 20 KB | 68 B | 90% | 49 | 10 s | 0.02 s | 0.04 ms |
| 20 KB | 68 B | 70% | 127 | 25 s | 0.21 s | 0.47 ms |
| 20 KB | 30 B | 90% | 140 | 28 s | 0.10 s | 0.19 ms |
| 20 KB | 30 B | 70% | 477 | 95 s | 0.91 s | 1.92 ms |
| 70 KB | 68 B | 90% | 218 | 44 s | 0.29 s | 0.62 ms |
| 70 KB | 68 B | 70% | 769 | 154 s | 2.59 s | 5.96 ms |

## Limits

* **Device times come from an emulator.** Instruction counts are exact; cycles per instruction and memory waits are estimated. The next step is to run `rs16.c` on a Cortex-M4 board and an ESP32-S3 board and replace the estimates.
* **Xtensa is a stand-in.** Jade's chips were represented by RISC-V instruction counts.
* **Pi Zero Python is unmeasured.**
* **The final solve is only partly incremental.** Subtracting the known fragments happens as parts arrive; the `e × e` solve uses the closed-form Cauchy inverse at the end. An online elimination could spread that work over the arriving frames too; it was not tried.

## Files

All in this folder. `rs16.c` holds the kernels. `bench_host.c` runs the checks and desktop timing. `target_main.c`, `emu.py`, and `run_emu.py` run the emulated counts. `compare_returns.py` checks the emulated results against native. `python_timing.py` and `python_e2e.py` time the Python reference. `make_timing_tables.py` builds the tables, and the raw results are in `*.jsonl` and `*.json`. `README.md` gives the commands.
