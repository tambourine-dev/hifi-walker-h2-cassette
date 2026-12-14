ENTRY(cassette_tick)
SECTIONS { . = 0x900000; .text : { KEEP(*(.entry)) *(.text*) } .rodata : { *(.rodata*) } .data : { *(.data*) *(.sdata*) } .bss : { *(.bss*) *(.sbss*) *(COMMON) } /DISCARD/ : { *(.comment) *(.note*) *(.MIPS.abiflags) *(.reginfo) *(.pdr) *(.mdebug*) *(.eh_frame*) } }
