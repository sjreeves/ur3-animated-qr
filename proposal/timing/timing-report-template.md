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

{{table:per_frame}}

A repair part costs 1.2 to 6 times as much as a version 2.1 mixed part with tables, and 4 to 12 times as much with small tables. The cost tracks message size, not fragment size, because every byte of the message enters every repair part. Building the full tables once at startup takes {{init_m4}} ms on the Cortex-M4.

## End-of-Transfer Cost

Milliseconds to solve for the missing parts once enough repair parts have arrived, with 10% or 30% of the fixed-rate parts missed:

{{table:final_solve}}

The cost grows as (missing parts) × (missing bytes), so it falls when fragments are larger: the same 70 KB message solves 7 to 14 times faster at 138-byte fragments than at 30-byte fragments, depending on the method. The expensive rows are 70 KB messages, and those travel from the signing device to the coordinator, where the right-hand column applies.

## Desktop Cost (Measured)

{{table:desktop}}

## Pure Python (Measured on the Desktop)

SeedSigner decodes and encodes UR in Python. These are one simulated transfer each, through the reference implementation: the same message, the same read pattern, a version 2.1 stream against a repair stream. CPU time includes parsing every part.

{{table:python}}

In Python, a repair part costs 15 to 55 times a mixed part, and decoding a repair stream costs 2 to 8 times as much CPU as decoding a version 2.1 stream. Both factors should carry over to a slower machine running the same interpreter, but the absolute times on a Pi Zero were not measured. These figures were measured when the reference decoder left the row work to the end. It now does that work as parts arrive, which leaves the total about the same and shortens the wait after the last part; a SeedSigner implementation could also use a small C extension, which the ARM1176 column above puts at a few milliseconds per frame.

## Text Encoding

Bytewords and Base32 both cost well under a millisecond per part. For a 1,150-byte part on the Cortex-M4, Bytewords takes {{bw}} ms and Base32 takes {{b32}} ms, both including the CRC-32 checksum. The choice of text encoding is a capacity question, not a computing question.

## What It Buys

Frames saved in one simulated transfer by a repair stream instead of a version 2.1 stream, against the computation that the receiver adds at the end:

{{table:trade}}

## Limits

* **Device times come from an emulator.** Instruction counts are exact; cycles per instruction and memory waits are estimated. The next step is to run `rs16.c` on a Cortex-M4 board and an ESP32-S3 board and replace the estimates.
* **Xtensa is a stand-in.** Jade's chips were represented by RISC-V instruction counts.
* **Pi Zero Python is unmeasured.**
* **The final solve is only partly incremental.** Subtracting the known fragments happens as parts arrive; the `e × e` solve uses the closed-form Cauchy inverse at the end. An online elimination could spread that work over the arriving frames too; it was not tried.

## Files

All in this folder. `rs16.c` holds the kernels. `bench_host.c` runs the checks and desktop timing. `target_main.c`, `emu.py`, and `run_emu.py` run the emulated counts. `compare_returns.py` checks the emulated results against native. `python_timing.py` and `python_e2e.py` time the Python reference. `make_timing_tables.py` builds the tables, and the raw results are in `*.jsonl` and `*.json`. `README.md` gives the commands.
