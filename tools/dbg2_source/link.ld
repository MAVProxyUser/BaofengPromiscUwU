/* Debuglink v2 blob: one flash-resident section at the free XIP area 0x030e1080.
 * _dbg_tramp must be first (the idle-loop bsr lands on 0x030e1080).
 * No initialised data and no BSS: all RAM state is at fixed addresses (dbg2_layout.h). */
ENTRY(_dbg_tramp)
SECTIONS
{
  . = 0x030e1080;
  .blob : {
    __blob_start = .;
    KEEP(*(.text.tramp))
    *(.text .text.*)
    *(.rodata .rodata.*)
    . = ALIGN(4);
    __blob_end = .;
  }
  .data : { *(.data .data.* .sdata .sdata.*) }
  .bss (NOLOAD) : { *(.bss .bss.* .sbss .sbss.* COMMON) }
  /DISCARD/ : { *(.comment) *(.eh_frame*) *(.csky_attributes) *(.note*) *(.csky_stack_size) }
}
ASSERT(SIZEOF(.data) == 0, "dbg2: initialised data is not allowed (flash-resident blob)")
ASSERT(SIZEOF(.bss) == 0, "dbg2: .bss is not allowed: use the fixed RAM layout")
ASSERT(_dbg_tramp == 0x030e1080, "dbg2: _dbg_tramp must be the first word of the blob")
ASSERT(__blob_end <= 0x030e8000, "dbg2: blob overruns the app region (codec slot starts at 0x030e8000)")
