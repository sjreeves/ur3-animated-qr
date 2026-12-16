MEMORY {
  FLASH (rx) : ORIGIN = 0x00100000, LENGTH = 4M
  RAM (rwx)  : ORIGIN = 0x20000000, LENGTH = 8M
}
SECTIONS {
  .text : { *(.text .text.*) *(.rodata .rodata.*) *(.srodata .srodata.*) } > FLASH
  .data : { *(.data .data.*) *(.sdata .sdata.*) } > RAM
  .bss (NOLOAD) : { *(.bss .bss.* COMMON) *(.sbss .sbss.*) } > RAM
  __global_pointer$ = ADDR(.data) + 0x800;
}
