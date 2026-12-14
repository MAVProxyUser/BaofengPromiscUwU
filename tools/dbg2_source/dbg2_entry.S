/* dbg2_entry.S -- assembly entry points of the stock DM-32UV .032 debuglink v2 (C-SKY CK803S, ABIv2).
 *
 *   _dbg_tramp        idle/critical-section hook. MUST be the first word of the blob (0x030e1080): the
 *                     patched bsr at IRAM 0x1024e (inside CPU_IntDisMeasStart) lands here.
 *   _dbg_boot         crt0's `bsr main` (0x0300c074) lands here: initialise state, install the fault
 *                     vectors, then tail-jump to the real main.
 *   _dbg_tick_tramp   installed in OS_AppTimeTickHookPtr while a tick-scanned watch is armed.
 *   _dbg_fault_entry  every CPU-exception vector that stock points at a `br .` spin is redirected here.
 *   dbg_probe_*       fault-safe memory / control-register access: a fault inside the probe window
 *                     is turned into an error code instead of a crash.
 *   _reset_code_*     position-independent watchdog-reset routine, copied to RAM before it runs
 *                     (it switches the XIP controller off, so it cannot run from flash).
 *   dbg_test_fault    deliberate faults for validating the capture pipeline.
 */
#include "dbg2_layout.h"

    .text

/* ============================================================================================
 * _dbg_tramp
 *
 * Reached through `bsr` from CPU_IntDisMeasStart (IRAM 0x1023c), i.e. at the start of every
 * outermost critical section, in any task and sometimes inside an ISR. r15 = 0x10252.
 * Contract with the call site: r0-r3, r12, r13, r15 are caller-saved; we preserve r0-r3 anyway,
 * keep r4-r11 and r14, and finish with a plain jump to the real callee (OSTimeGet) with r15
 * intact, so it returns straight to the call site.
 *
 * Fast path (no UART byte, nothing pending): 12 instructions + one LSR read, no stack use.
 * Slow path only when PSR.EE=1 (not in an exception) and PSR.IE=0 (inside the critical section,
 * so nothing can preempt us while we run on the private service stack).
 * ============================================================================================ */
    .section .text.tramp, "ax"
    .global _dbg_tramp
    .type   _dbg_tramp, @function
_dbg_tramp:
    mfcr    r12, cr<0, 0>
    btsti   r12, 8                  /* PSR.EE */
    bf      .Lt_tail                /* exception/ISR context: never service here */
    btsti   r12, 6                  /* PSR.IE */
    bt      .Lt_tail                /* interrupts on: not inside a critical section, unsafe */
    lrw     r13, DBG_STATE_ADDR
    ld.w    r12, (r13, ST_IN_CALL)
    bnez    r12, .Lt_tail           /* CMD_CALL's callee is running: behave exactly like stock */
    ld.w    r12, (r13, ST_HOOK_FLAGS)
    bnez    r12, .Lt_slow
    lrw     r12, (T_UART0_BASE + 0x14)
    ld.w    r12, (r12, 0)
    btsti   r12, 0                  /* LSR.DR: a byte is waiting */
    bt      .Lt_slow
.Lt_tail:
    lrw     r13, T_OSTIMEGET
    jmp     r13

.Lt_slow:
    /* r13 = state. Save the caller's register file (used by halt records and REGS). r13 itself was
       a caller-saved scratch already clobbered above, so its slot holds 0. */
    addi    r13, r13, ST_HOOK_CTX
    stm     r0-r12, (r13)
    st.w    r14, (r13, 0x38)
    st.w    r15, (r13, 0x3c)
    movi    r12, 0
    st.w    r12, (r13, 0x34)
    mfcr    r12, cr<0, 0>
    st.w    r12, (r13, 0x40)
    mov     r0, r14                 /* arg0 = task SP at the hook */
    lrw     r14, DBG_SVCSTK_TOP     /* private stack: the task's may be tiny */
    bsr     dbg_hook_c
    lrw     r13, (DBG_STATE_ADDR + ST_HOOK_CTX)
    ldm     r0-r3, (r13)
    ld.w    r14, (r13, 0x38)
    ld.w    r15, (r13, 0x3c)
    br      .Lt_tail
    .size   _dbg_tramp, . - _dbg_tramp

    .text
    .align  2

/* ============================================================================================
 * _dbg_boot -- runs once per boot, after crt0 has copied .data/.text and zeroed .bss, before main.
 * IE=0, EE=1, SP = 0x50000 (the startup stack grows down, below our region).
 * ============================================================================================ */
    .global _dbg_boot
    .type   _dbg_boot, @function
_dbg_boot:
    subi    r14, r14, 24
    st.w    r0, (r14, 0)
    st.w    r1, (r14, 4)
    st.w    r2, (r14, 8)
    st.w    r3, (r14, 12)
    st.w    r15, (r14, 16)          /* = 0x0300c078, the original bsr's return address */
    bsr     dbg_boot_c
    ld.w    r0, (r14, 0)
    ld.w    r1, (r14, 4)
    ld.w    r2, (r14, 8)
    ld.w    r3, (r14, 12)
    ld.w    r15, (r14, 16)
    addi    r14, r14, 24
    lrw     r13, T_MAIN
    jmp     r13
    .size   _dbg_boot, . - _dbg_boot

/* ============================================================================================
 * _dbg_tick_tramp -- OS_AppTimeTickHookPtr target. Called with `jsr` from OSTimeTickHook inside
 * the tick ISR (IE=0, EE=0, on the 4 KB ISR stack). Runs dbg_tick_c on the service stack.
 * The service stack is free here: its only other users run with IE=0, so a tick cannot land
 * while they hold it.
 * EE is turned on for the duration (IE stays 0): the stock IRQ entry has already saved EPC/EPSR
 * in the interrupt frame, so a fault in here (a probe on a bad address, a FORCE watch on MMIO) is
 * an ordinary recoverable exception instead of an EE=0 "unrecoverable" one. PSR is restored after.
 * A previously installed hook is NOT called from here: with EE=1 its critical sections would take
 * the trampoline's slow path onto the service stack we are standing on. dbg_tick_c returns it and
 * it is tail-called after PSR and the ISR stack are back to what stock had.
 * ============================================================================================ */
    .global _dbg_tick_tramp
    .type   _dbg_tick_tramp, @function
_dbg_tick_tramp:
    lrw     r13, DBG_SVCSTK_TOP
    subi    r13, r13, 12
    st.w    r14, (r13, 0)
    st.w    r15, (r13, 4)
    mfcr    r12, cr<0, 0>
    st.w    r12, (r13, 8)
    mov     r14, r13
    psrset  ee
    bsr     dbg_tick_c              /* returns the chained (previous) hook, or 0, in r0 */
    ld.w    r12, (r14, 8)
    mtcr    r12, cr<0, 0>           /* EE back off before any stock code runs */
    ld.w    r15, (r14, 4)
    ld.w    r14, (r14, 0)           /* back on the ISR stack */
    bez     r0, 1f
    jmp     r0                      /* tail call: the previous hook runs exactly as stock calls it */
1:  rts
    .size   _dbg_tick_tramp, . - _dbg_tick_tramp

/* ============================================================================================
 * _dbg_fault_entry -- CPU exception (vectors 1..31 that stock spins on). On entry EE=IE=0,
 * EPC = faulting PC, EPSR = PSR at the fault, PSR[23:16] = vector.
 *
 * The faulting SP is never touched (a smashed or pivoted SP must not stop the capture). The price:
 * r13 is overwritten to reach the scratch area, so it is not recoverable (record flag RF_R13_INVALID).
 *
 * 1. probe recovery: a probe is armed and EPC is inside [_probe_begin, _probe_end) -> note the
 *    vector and address, resume at _probe_fail. r13 holds DBG_STATE_ADDR there, which is what the
 *    probe routines keep in it anyway; r11/r12 are restored.
 * 2. nested: a fault while a previous one is being handled -> count it, keep the first record.
 * 3. capture: raw registers into the scratch area, switch to the fault stack, EE back on (so the
 *    C side can use probes), dbg_fault_c (never returns).
 * ============================================================================================ */
    .global _dbg_fault_entry
    .type   _dbg_fault_entry, @function
    .align  2
_dbg_fault_entry:
    lrw     r13, DBG_STATE_ADDR
    st.w    r12, (r13, FS_R12)
    ld.w    r12, (r13, FS_PROBE_ARMED)
    bez     r12, .Lf_capture
    st.w    r11, (r13, FS_R11)
    mfcr    r12, cr<4, 0>
    lrw     r11, _probe_begin
    cmphs   r12, r11
    bf      .Lf_not_probe
    lrw     r11, _probe_end
    cmphs   r12, r11
    bt      .Lf_not_probe
    st.w    r12, (r13, FS_PROBE_EPC)
    mfcr    r12, cr<0, 0>
    lsri    r12, r12, 16
    zextb   r12, r12
    bnez    r12, 1f
    movi    r12, 0xff               /* a vector of 0 would read as success */
1:  st.w    r12, (r13, FS_PROBE_VEC)
    movi    r12, 0
    st.w    r12, (r13, FS_PROBE_ARMED)
    lrw     r12, _probe_fail
    mtcr    r12, cr<4, 0>
    ld.w    r11, (r13, FS_R11)
    ld.w    r12, (r13, FS_R12)
    rte

.Lf_not_probe:
    ld.w    r11, (r13, FS_R11)
.Lf_capture:
    ld.w    r12, (r13, FS_IN_FAULT)
    bnez    r12, .Lf_nested
    ld.w    r12, (r13, FS_R12)
    addi    r13, r13, FS_RAW
    stm     r0-r12, (r13)
    subi    r13, r13, FS_RAW
    st.w    r14, (r13, FS_RAW + 0x38)
    st.w    r15, (r13, FS_RAW + 0x3c)
    movi    r0, 0
    st.w    r0, (r13, FS_RAW + 0x34)
    mfcr    r0, cr<4, 0>
    st.w    r0, (r13, FS_RAW_EPC)
    mfcr    r0, cr<2, 0>
    st.w    r0, (r13, FS_RAW_EPSR)
    mfcr    r0, cr<0, 0>
    st.w    r0, (r13, FS_RAW_PSR)
    movi    r0, 1
    st.w    r0, (r13, FS_IN_FAULT)
    lrw     r14, DBG_FLTSTK_TOP
    psrset  ee
    bsr     dbg_fault_c
2:  br      2b

.Lf_nested:
    mfcr    r12, cr<4, 0>
    st.w    r12, (r13, FS_NEST_EPC)
    mfcr    r12, cr<0, 0>
    st.w    r12, (r13, FS_NEST_PSR)
    ld.w    r12, (r13, FS_NEST_COUNT)
    addi    r12, r12, 1
    st.w    r12, (r13, FS_NEST_COUNT)
    lrw     r14, DBG_FLTSTK_TOP
    psrset  ee
    bsr     dbg_fault_nested_c
3:  br      3b
    .size   _dbg_fault_entry, . - _dbg_fault_entry

/* ============================================================================================
 * Probe window. Leaf routines, no stack. They clear FS_PROBE_VEC, arm, access, disarm.
 * The caller checks FS_PROBE_VEC: 0 = success, otherwise the exception vector (0xff if 0).
 *
 *   u32  dbg_probe_read (u32 addr, u32 width)            width 1, 2 or 4
 *   void dbg_probe_write(u32 addr, u32 width, u32 value)
 *   u32  dbg_probe_cr   (u32 index)                      index into DBG_CR_LIST (see dbg2.c)
 * ============================================================================================ */
    .align  2
    .global _probe_begin
_probe_begin:

    .global dbg_probe_read
    .type   dbg_probe_read, @function
dbg_probe_read:
    lrw     r13, DBG_STATE_ADDR
    movi    r12, 0
    st.w    r12, (r13, FS_PROBE_VEC)
    movi    r12, 1
    st.w    r12, (r13, FS_PROBE_ARMED)
    cmpnei  r1, 1
    bt      1f
    ld.b    r0, (r0, 0)
    br      .Lp_done
1:  cmpnei  r1, 2
    bt      2f
    ld.h    r0, (r0, 0)
    br      .Lp_done
2:  ld.w    r0, (r0, 0)
.Lp_done:
    movi    r12, 0
    st.w    r12, (r13, FS_PROBE_ARMED)
    rts
    .size   dbg_probe_read, . - dbg_probe_read

    .global dbg_probe_write
    .type   dbg_probe_write, @function
dbg_probe_write:
    lrw     r13, DBG_STATE_ADDR
    movi    r12, 0
    st.w    r12, (r13, FS_PROBE_VEC)
    movi    r12, 1
    st.w    r12, (r13, FS_PROBE_ARMED)
    cmpnei  r1, 1
    bt      1f
    st.b    r2, (r0, 0)
    br      .Lp_done
1:  cmpnei  r1, 2
    bt      2f
    st.h    r2, (r0, 0)
    br      .Lp_done
2:  st.w    r2, (r0, 0)
    br      .Lp_done
    .size   dbg_probe_write, . - dbg_probe_write

    .global dbg_probe_cr
    .type   dbg_probe_cr, @function
dbg_probe_cr:
    lrw     r13, DBG_STATE_ADDR
    movi    r12, 0
    st.w    r12, (r13, FS_PROBE_VEC)
    movi    r12, 1
    st.w    r12, (r13, FS_PROBE_ARMED)
    mov     r1, r0
    movi    r0, 0
    cmpnei  r1, 0
    bt      1f
    mfcr    r0, cr<0, 0>            /* PSR */
    br      .Lp_done
1:  cmpnei  r1, 1
    bt      2f
    mfcr    r0, cr<1, 0>            /* VBR */
    br      .Lp_done
2:  cmpnei  r1, 2
    bt      3f
    mfcr    r0, cr<2, 0>            /* EPSR */
    br      .Lp_done
3:  cmpnei  r1, 3
    bt      4f
    mfcr    r0, cr<4, 0>            /* EPC */
    br      .Lp_done
4:  cmpnei  r1, 4
    bt      5f
    mfcr    r0, cr<13, 0>           /* CPUIDRR */
    br      .Lp_done
5:  cmpnei  r1, 5
    bt      6f
    mfcr    r0, cr<18, 0>           /* CCR */
    br      .Lp_done
6:  cmpnei  r1, 6
    bt      7f
    mfcr    r0, cr<19, 0>           /* CAPR */
    br      .Lp_done
7:  cmpnei  r1, 7
    bt      8f
    mfcr    r0, cr<20, 0>           /* PACR */
    br      .Lp_done
8:  cmpnei  r1, 8
    bt      9f
    mfcr    r0, cr<21, 0>           /* PRSR */
    br      .Lp_done
9:  cmpnei  r1, 9
    bt      10f
    mfcr    r0, cr<24, 0>           /* read by stock code; meaning unknown */
    br      .Lp_done
10: cmpnei  r1, 10
    bt      .Lp_done
    mfcr    r0, cr<31, 0>           /* CHR */
    br      .Lp_done
    .size   dbg_probe_cr, . - dbg_probe_cr

    .global _probe_fail
_probe_fail:
    movi    r0, 0
    rts
    .global _probe_end
_probe_end:

/* ============================================================================================
 * Watchdog reset, copied to DBG_RESETCODE_ADDR and called there. Position independent: constants
 * are built with movih/ori, no literal pool. Mirrors RadioFoundry's hrc_restart (validated on an
 * HR_C7000 radio): transmitter off, XIP controller back to reset mode, watchdog bite after ~1 ms
 * with the next start counting from a 32 s load. dbg_boot_c switches the watchdog off again
 * (stock .032 never enables it), so the radio does not reset a second time.
 * ============================================================================================ */
    .align  2
    .global _reset_code_begin
_reset_code_begin:
    psrclr  ie
    movih   r0, (T_SYS_BASE >> 16)
    movi    r1, 0
    st.w    r1, (r0, 0x408)         /* LAYER2_TXRX_CTRL = TXRX_NONE */
    st.w    r1, (r0, 0x560)         /* FM_PTT = 0 */
    movih   r2, (T_DAC_BASE >> 16)
    st.w    r1, (r2, 0x0c)          /* DAC_DATA_B (PA drive) = 0 */
    ld.w    r3, (r2, 0x00)
    bseti   r3, r3, 1
    st.w    r3, (r2, 0x00)          /* DAC_PD_CTRL |= DAC_B_OFF */
    st.w    r1, (r0, 0x5c)          /* QUAD_ENABLE = 0: no flash fetch after this */
    movi    r3, 4
    st.w    r3, (r0, 0x30)          /* LCSFC_BAUDR = 4 */
    movih   r2, (T_WDT_BASE >> 16)
    movih   r3, 0x5ada
    ori     r3, r3, 0x7200
    st.w    r3, (r2, 0x00)          /* LOCK = key */
    st.w    r1, (r2, 0x10)          /* EN = 0 */
    movi    r3, 7
    st.w    r3, (r2, 0x04)          /* OT_LOAD_H:L = 2^35 - 24000 (1 ms) */
    movih   r3, 0xffff
    ori     r3, r3, 0xa240
    st.w    r3, (r2, 0x08)
    movih   r3, 0x03f8
    st.w    r3, (r2, 0x0c)          /* RST_LOAD = 0x03f80000 (~20 ms pulse) */
    movih   r3, 0x55aa
    ori     r3, r3, 0xdd22
    st.w    r3, (r2, 0x14)          /* KNOCK = feed: count from the 1 ms load */
    movi    r3, 1
    st.w    r3, (r2, 0x10)          /* EN = 1 */
    movi    r3, 7
    st.w    r3, (r2, 0x04)          /* next start counts from 2^35 - 32 s */
    movih   r3, 0xd239
    ori     r3, r3, 0x4000
    st.w    r3, (r2, 0x08)
    st.w    r1, (r2, 0x00)          /* LOCK */
4:  br      4b
    .align  2
    .global _reset_code_end
_reset_code_end:

/* ============================================================================================
 * dbg_test_fault(type): 1 trap #0, 2 misaligned ld.w, 3 fetch from 0xDEADBEEE, 4 load from an
 * unmapped address, 5 divide by zero. Returns only if the CPU does not fault.
 * ============================================================================================ */
    .global dbg_test_fault
    .type   dbg_test_fault, @function
dbg_test_fault:
    cmpnei  r0, 1
    bt      1f
    trap    0
    rts
1:  cmpnei  r0, 2
    bt      2f
    movih   r1, 0x0001
    ori     r1, r1, 0x0002
    ld.w    r1, (r1, 0)
    rts
2:  cmpnei  r0, 3
    bt      3f
    movih   r1, 0xdead
    ori     r1, r1, 0xbeee
    jmp     r1
3:  cmpnei  r0, 4
    bt      4f
    movih   r1, 0xf000
    ld.w    r1, (r1, 0)
    rts
4:  cmpnei  r0, 5
    bt      5f
    movi    r1, 0
    divu    r0, r0, r1
5:  rts
    .size   dbg_test_fault, . - dbg_test_fault

/* ============================================================================================
 * u32 dbg_do_call(u32 target [r0], const u32 *args4 [r1])
 *
 * Call an arbitrary code address with up to four register arguments (args4[0..3] -> r0..r3) and
 * return its r0. Reached from cmd_call in the hook or halt context: EE=1, IE=0, so the callee runs
 * with interrupts masked (it must not block on an ISR or another task). The callee gets a fresh 2 KB
 * stack (DBG_CALLSTK_TOP); our own r4-r11/r15 are preserved on the service stack. ST_IN_CALL keeps
 * the critical-section trampoline from re-entering while the callee runs. A fault inside the callee is
 * captured normally (its EPC is outside the probe window) -> a fault record, not a return.
 * ============================================================================================ */
    .text
    .align  2
    .global dbg_do_call
    .type   dbg_do_call, @function
dbg_do_call:
    subi    r14, r14, 40
    stm     r4-r11, (r14)           /* save callee-saved regs on the service stack */
    st.w    r15, (r14, 32)
    lrw     r13, DBG_STATE_ADDR
    st.w    r14, (r13, FS_CALL_SP)  /* remember the service SP */
    movi    r12, 1
    st.w    r12, (r13, ST_IN_CALL)  /* trampoline: behave like stock until the call returns */
    mov     r12, r0                 /* target */
    ld.w    r0, (r1, 0)             /* args4[0] -> r0 */
    ld.w    r2, (r1, 8)             /* args4[2] -> r2 */
    ld.w    r3, (r1, 12)            /* args4[3] -> r3 */
    ld.w    r1, (r1, 4)             /* args4[1] -> r1 (last: r1 was the pointer) */
    lrw     r14, DBG_CALLSTK_TOP    /* fresh stack for the callee */
    jsr     r12
    lrw     r13, DBG_STATE_ADDR
    movi    r12, 0
    st.w    r12, (r13, ST_IN_CALL)
    ld.w    r14, (r13, FS_CALL_SP)  /* back on the service stack */
    ldm     r4-r11, (r14)
    ld.w    r15, (r14, 32)
    addi    r14, r14, 40
    rts                             /* r0 = callee's return value */
    .size   dbg_do_call, . - dbg_do_call

/* Build id: CRC-32 of the blob with this word taken as 0. build.py writes it after linking;
   dbg_boot_c recomputes it to detect a corrupted blob. */
    .section .rodata.buildid, "a"
    .align  2
    .global dbg_build_id
dbg_build_id:
    .word   0
