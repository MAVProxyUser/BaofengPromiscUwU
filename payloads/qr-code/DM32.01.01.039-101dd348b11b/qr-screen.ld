ENTRY(poll)
SECTIONS { . = 0x56000; .text : { *(.text*) __code_end = .; *(.rodata*) } /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) } }
