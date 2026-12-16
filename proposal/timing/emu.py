"""
emu.py: runs the cross-compiled kernels in the Unicorn CPU emulator and counts
executed instructions (and loads, stores, and basic blocks) per kernel call.

Instruction counts are exact for the compiled code. Time on a real device
depends on cycles per instruction, memory wait states, and caches, which the
emulator does not model; the report converts with a stated range.
"""
import sys
from elftools.elf.elffile import ELFFile
import unicorn as U
from unicorn import arm_const as A, riscv_const as R
import capstone as C

FLASH, FLASH_SIZE = 0x00100000, 4 << 20
RAM, RAM_SIZE = 0x20000000, 8 << 20
MAGIC = 0x00F00000


class Target:
    def __init__(self, path, kind):
        self.kind = kind
        if kind == "m4":
            self.uc = U.Uc(U.UC_ARCH_ARM, U.UC_MODE_THUMB | U.UC_MODE_MCLASS)
            self.uc.ctl_set_cpu_model(A.UC_CPU_ARM_CORTEX_M4)
            self.cs = C.Cs(C.CS_ARCH_ARM, C.CS_MODE_THUMB | C.CS_MODE_MCLASS)
        elif kind == "arm11":
            self.uc = U.Uc(U.UC_ARCH_ARM, U.UC_MODE_ARM)
            self.uc.ctl_set_cpu_model(A.UC_CPU_ARM_1176)
            self.cs = C.Cs(C.CS_ARCH_ARM, C.CS_MODE_ARM)
        elif kind == "rv32":
            self.uc = U.Uc(U.UC_ARCH_RISCV, U.UC_MODE_RISCV32)
            self.cs = C.Cs(C.CS_ARCH_RISCV, C.CS_MODE_RISCV32 | C.CS_MODE_RISCVC)
        else:
            raise ValueError(kind)
        uc = self.uc
        uc.mem_map(FLASH, FLASH_SIZE)
        uc.mem_map(RAM, RAM_SIZE)
        uc.mem_map(MAGIC, 0x1000)
        elf = ELFFile(open(path, "rb"))
        for seg in elf.iter_segments():
            if seg["p_type"] == "PT_LOAD" and seg["p_filesz"]:
                uc.mem_write(seg["p_vaddr"], seg.data())
        self.sym = {s.name: s["st_value"] for s in elf.get_section_by_name(".symtab").iter_symbols() if s.name}
        self.blocks = {}
        self.counts = [0, 0, 0, 0]          # instructions, loads, stores, blocks
        uc.hook_add(U.UC_HOOK_BLOCK, self._on_block)

    def _classify(self, addr, size):
        n = loads = stores = 0
        rv = self.kind == "rv32"
        for ins in self.cs.disasm(bytes(self.uc.mem_read(addr, size)), addr):
            n += 1
            m = ins.mnemonic
            if rv:
                if m in ("lb", "lh", "lw", "lbu", "lhu", "c.lw", "c.lwsp"):
                    loads += 1
                elif m in ("sb", "sh", "sw", "c.sw", "c.swsp"):
                    stores += 1
            else:
                if m.startswith(("ldr", "ldm", "pop")):
                    loads += 1
                elif m.startswith(("str", "stm", "push")):
                    stores += 1
        return n, loads, stores

    def _on_block(self, uc, addr, size, _):
        key = (addr, size)
        info = self.blocks.get(key)
        if info is None:
            info = self.blocks[key] = self._classify(addr, size)
        c = self.counts
        c[0] += info[0]; c[1] += info[1]; c[2] += info[2]; c[3] += 1

    def call(self, name, *args):
        uc, addr = self.uc, self.sym[name]
        args = list(args) + [0] * (4 - len(args))
        if self.kind == "rv32":
            for reg, v in zip((R.UC_RISCV_REG_A0, R.UC_RISCV_REG_A1, R.UC_RISCV_REG_A2, R.UC_RISCV_REG_A3), args):
                uc.reg_write(reg, v & 0xFFFFFFFF)
            uc.reg_write(R.UC_RISCV_REG_SP, RAM + RAM_SIZE - 64)
            uc.reg_write(R.UC_RISCV_REG_RA, MAGIC)
            uc.reg_write(R.UC_RISCV_REG_GP, self.sym.get("__global_pointer$", 0))
            begin = addr
        else:
            for reg, v in zip((A.UC_ARM_REG_R0, A.UC_ARM_REG_R1, A.UC_ARM_REG_R2, A.UC_ARM_REG_R3), args):
                uc.reg_write(reg, v & 0xFFFFFFFF)
            uc.reg_write(A.UC_ARM_REG_SP, RAM + RAM_SIZE - 64)
            thumb = self.kind == "m4"
            uc.reg_write(A.UC_ARM_REG_LR, MAGIC | (1 if thumb else 0))
            begin = addr | 1 if thumb else addr
        self.counts = [0, 0, 0, 0]
        uc.emu_start(begin, MAGIC)
        ret = uc.reg_read(R.UC_RISCV_REG_A0 if self.kind == "rv32" else A.UC_ARM_REG_R0)
        return ret, tuple(self.counts)


if __name__ == "__main__":
    import time
    t = Target(sys.argv[1], sys.argv[2])
    t0 = time.time()
    print("tables:", t.call("t_tables"), "%.1fs" % (time.time() - t0))
    t.call("t_setup", 100, 15, 10)
    for m in range(3):
        t0 = time.time()
        print("encode method", m, t.call("t_encode", m), "%.2fs" % (time.time() - t0))
