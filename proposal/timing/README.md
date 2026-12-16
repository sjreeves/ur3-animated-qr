# Timing measurements for UR3 repair parts (December 14, 2026)

The report is `timing-report-2026-12-14.md`. Everything else reproduces it. Run from this folder; `ur_repair.py` is in the folder above.

| Step | Command | Time on a desktop |
|---|---|---|
| Expected outputs from the Python reference | `python3 gen_testdata.py` | seconds |
| Check the C kernels against Python, then time them | `gcc -O2 -o bench_host bench_host.c rs16.c bw_table.c && ./bench_host testdata.txt > host_results.jsonl` | about 1 minute |
| Build for the emulated CPUs (needs `pip install ziglang unicorn capstone pyelftools`) | see "Cross-compiling" below | seconds |
| Count instructions | `python3 run_emu.py t_m4.elf m4 > emu_m4.jsonl` (likewise `rv32`, `arm11`) | about 5 minutes each |
| Check emulated results against native | `gcc -O2 -DHOSTED -o host_driver host_driver.c target_main.c rs16.c bw_table.c && ./host_driver > host_driver.out && python3 compare_returns.py emu_*.jsonl` | seconds |
| Time the Python reference | `python3 python_timing.py`, `python3 python_e2e.py`, `python3 python_parts.py` | a few minutes |
| Rebuild the tables and the report | `python3 make_timing_tables.py && python3 build_timing_report.py` | seconds |

## Cross-compiling

```
COMMON="-O2 -ffreestanding -fno-builtin -Wl,-T,link.ld -Wl,--gc-sections -Wl,-e,t_setup -fno-stack-protector"
SRC="target_main.c rs16.c bw_table.c"
python3 -m ziglang cc -target thumb-freestanding-eabi -mcpu=cortex_m4 -mfloat-abi=soft $COMMON $SRC -o t_m4.elf
python3 -m ziglang cc -target arm-freestanding-eabi -mcpu=arm1176jzf_s -marm -mfloat-abi=soft $COMMON $SRC -o t_arm11.elf
python3 -m ziglang cc -target riscv32-freestanding-none -mcpu=generic_rv32+m+c -mno-relax $COMMON $SRC -o t_rv32.elf
```

## Running on real hardware

`rs16.c` needs no C library. To replace the emulator estimates, build it into a board's firmware, call `repair_row` and `cauchy_solve` with the sizes in `target_main.c`, and time them with the board's cycle counter.
