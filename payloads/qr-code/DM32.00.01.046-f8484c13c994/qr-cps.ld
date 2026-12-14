ENTRY(cps_tx)
SECTIONS { . = 0x56800; .text : { *(.text*) *(.rodata*) } /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) } }
