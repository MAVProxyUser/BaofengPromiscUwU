/* dbg2_layout.h -- shared memory layout + protocol constants for the DM-32UV stock .032 debuglink v2.
 *
 * Included by C (dbg2.c) and assembly (dbg2_entry.S). Assembly sees only the #defines.
 * The host client (host/dbg2.py) mirrors these values; tests/check_layout.py cross-checks them
 * against the built ELF.
 *
 * ---------------------------------------------------------------------------------------------
 * RAM map of the debuglink's private region, 0x00050000..0x00057FFF (32 KB of IRAM).
 * Why here: the stock .032 crt0 sets SP=0x50000 and zeroes BSS only up to 0x4a4f0; the
 * bootloader also uses SP=0x50000 and BSS <= 0x17090. No literal in the stock image points into
 * 0x50000..0x57FFF, so nothing in stock writes it, and a warm (watchdog) reset leaves it intact.
 * A cold power-up fills it with noise: everything here is validated (magic + CRC) before use.
 *
 *   0x50000  persist header (64 B)                     survives warm reset
 *   0x50040  fault record "cur"  (512 B)               survives warm reset
 *   0x50240  fault record "prev" (512 B)               survives warm reset (moved at boot)
 *   0x50440  .. 0x507FF spare (canary filled)
 *   0x50800  event ring, 64 x 64 B                     survives warm reset (per-entry check)
 *   0x51800  volatile state (struct dbg_state, < 2 KB) re-initialised every boot
 *   0x52000  watch shadow pool (16 KB)
 *   0x56000  TX buffer (0x220)
 *   0x56220  RX buffer (0x220)
 *   0x56440  RAM copy of the reset routine (0x100)
 *   0x56600  canary fill (detects any foreign writer) .. 0x56FFF
 *   0x57000  service stack  (2 KB, top 0x57800)       hook slow path, tick hook, halts
 *   0x57800  fault stack    (2 KB, top 0x58000)       CPU exception capture + its service loop
 * --------------------------------------------------------------------------------------------- */
#ifndef DBG2_LAYOUT_H
#define DBG2_LAYOUT_H

#define DBG_RAM_BASE        0x00050000
#define DBG_RAM_END         0x00058000

#define DBG_PERSIST_ADDR    0x00050000
#define DBG_FREC_CUR_ADDR   0x00050040
#define DBG_FREC_PREV_ADDR  0x00050240
#define DBG_SPARE_ADDR      0x00050440
#define DBG_SPARE_END       0x00050800
#define DBG_EVENTS_ADDR     0x00050800
#define DBG_EVENTS_N        64
#define DBG_EVENT_SIZE      64
#define DBG_STATE_ADDR      0x00051800
#define DBG_STATE_MAX       0x00000800
#define DBG_SHADOW_ADDR     0x00052000
#define DBG_SHADOW_SIZE     0x00004000
#define DBG_TXBUF_ADDR      0x00056000
#define DBG_RXBUF_ADDR      0x00056220
#define DBG_BUF_SIZE        0x00000220
#define DBG_RESETCODE_ADDR  0x00056440
#define DBG_RESETCODE_MAX   0x00000100
#define DBG_CANARY_ADDR     0x00056600
#define DBG_CANARY_END      0x00057000
#define DBG_SVCSTK_BASE     0x00057000
#define DBG_SVCSTK_TOP      0x00057800
#define DBG_FLTSTK_BASE     0x00057800
#define DBG_FLTSTK_TOP      0x00058000
/* CMD_CALL runs the callee on the fault stack: a normal call uses it while no fault is in progress,
 * and a callee that faults is captured on the same region (the fault entry resets SP to the top and
 * never returns to the call), so the two never overlap in use. */
#define DBG_CALLSTK_TOP     DBG_FLTSTK_TOP

#define DBG_CANARY_WORD     0xC0DEDB61
#define DBG_STACK_FILL      0x5AC5A5C5

/* Max request / reply payload (bytes). Replies stream with IRQs masked (115200 baud ~ 87 us/byte),
 * so 512 B is ~45 ms of interrupt blackout per frame. Host chunks peeks at 240 by default. */
#define DBG_MAX_PAYLOAD     512

/* ---- struct dbg_state field offsets that assembly needs (asserted in dbg2.c) ---- */
#define FS_PROBE_ARMED      0x00
#define FS_PROBE_VEC        0x04
#define FS_PROBE_EPC        0x08
#define FS_IN_FAULT         0x0c
#define FS_R11              0x10
#define FS_R12              0x14
#define FS_NEST_COUNT       0x18
#define FS_NEST_EPC         0x1c
#define FS_NEST_PSR         0x20
#define FS_CALL_SP          0x24    /* dbg_do_call saves the service-stack SP here across the callee */
#define FS_RAW              0x30    /* r0..r15, 16 words; r13 slot written 0 (not recoverable) */
#define FS_RAW_EPC          0x70
#define FS_RAW_EPSR         0x74
#define FS_RAW_PSR          0x78
#define ST_HOOK_FLAGS       0x80
#define ST_IN_CALL          0x84    /* set while dbg_do_call's callee runs: the trampoline fast-tails */
#define ST_HOOK_CTX         0x90    /* r0..r15 + PSR at the hooked call (17 words) */

/* hook_flags bits: any nonzero value sends the trampoline to the slow path */
#define HF_CRIT_SCAN        0x01
#define HF_HALT_REQ         0x02
#define HF_TEST_FAULT       0x04
#define HF_RESET_REQ        0x08
#define HF_LATE_INIT        0x10     /* until the OS ticks: then install the permanent tick hook */
#define HF_UNINIT           0x80000000u   /* never set by firmware; noise before boot init is harmless */

/* ---------------------------------------------------------------------------------------------
 * Target constants: stock DM32.01.01.032 (app md5 a44ffb38). The patcher re-verifies the code
 * bytes behind every one of these before it writes anything.
 * --------------------------------------------------------------------------------------------- */
#define T_UART0_BASE        0x14030000      /* DW_apb_uart: RBR/THR +0, IER +4, LCR +0xc, LSR +0x14 (DR=bit0, TEMT=bit6) */
#define T_WDT_BASE          0x14010000      /* HR_C7000 WDT: LOCK +0 OT_H +4 OT_L +8 RST +0xc EN +0x10 KNOCK +0x14 */
#define T_SYS_BASE          0x11000000      /* LCSFC_BAUDR +0x30, QUAD_ENABLE +0x5c, LAYER2_TXRX_CTRL +0x408, FM_PTT +0x560 */
#define T_DAC_BASE          0x140F0000      /* DAC_PD_CTRL +0, DAC_DATA_B +0xc */
#define T_OSTIMEGET         0x0306c12c      /* tail target of the trampoline (the hooked bsr's original callee) */
#define T_MAIN              0x0002e0ec      /* crt0's `bsr main` original target */
#define T_OSTCBCURPTR       0x00042238      /* OS_TCB *OSTCBCurPtr */
#define T_OSTICKCTR         0x00042408      /* OS_TICK OSTickCtr (OSTimeGet reads it) */
#define T_OSINTNESTING      0x00042410      /* u8 OSIntNestingCtr */
#define T_OSIDLECTR         0x0004224c      /* OSIdleTaskCtr (OS_IdleTask increments it) */
#define T_TICKHOOK_PTR      0x000423ec      /* OS_AppTimeTickHookPtr (called from the tick ISR) */
#define T_ISR_SAVED_SP      0x18000bcc      /* IRQ entry stores the interrupted frame's SP here (0 outside ISRs) */
#define T_VBR               0x00010000      /* vector table (RAM copy of flash 0x030c07d8) */
#define T_IRAM_TEXT_END     0x0002f02c      /* end of the IRAM .text copy */

/* OS_TCB (standard uC/OS-III v3 layout, verified live: the idle task's NamePtr -> "uC/OS-III Idle Task") */
#define T_TCB_STKPTR        0x00
#define T_TCB_STKLIMIT      0x08
#define T_TCB_NAME          0x20
#define T_TCB_STKBASE       0x24            /* lowest address of the task stack */
#define T_TCB_ENTRY         0x28
#define T_TCB_PRIO          0x37            /* u8 */
#define T_TCB_STKSIZE       0x38            /* in CPU_STK words */

/* memory classes for range checks */
#define T_IRAM_LO           0x00010000
#define T_IRAM_HI           0x00058000
#define T_SRAM_LO           0x18000000
#define T_SRAM_HI           0x18008000
#define T_XIP_LO            0x03000000
#define T_XIP_HI            0x03100000

/* ---- protocol ---- */
#define DBG_PROTO_VERSION   2
#define CMD_PING            0x01
#define CMD_INFO            0x02
#define CMD_QUIET           0x03
#define CMD_CONFIG          0x04
#define CMD_PEEK            0x10
#define CMD_POKE            0x11
#define CMD_READW           0x12
#define CMD_WRITEW          0x13
#define CMD_RDLIST          0x14
#define CMD_MODIFY          0x15
#define CMD_CRC32           0x16
#define CMD_CALL            0x17
#define CMD_REGS            0x20
#define CMD_FAULT_GET       0x30
#define CMD_FAULT_CLEAR     0x31
#define CMD_FAULT_CTL       0x32
#define CMD_WATCH_SET       0x40
#define CMD_WATCH_CLR       0x41
#define CMD_WATCH_LIST      0x42
#define CMD_WATCH_EVENTS    0x43
#define CMD_WATCH_DIFF      0x44
#define CMD_WATCH_SNAP      0x45
#define CMD_WATCH_SHADOW    0x46
#define CMD_WATCH_CTL       0x47
#define CMD_HALT            0x50
#define CMD_RESUME          0x51
#define CMD_RESET           0x5E

#define ST_OK               0x00
#define ST_UNKNOWN_CMD      0x01
#define ST_BAD_ARGS         0x02
#define ST_BAD_CKSUM        0x03
#define ST_MEM_FAULT        0x04
#define ST_BAD_STATE        0x05
#define ST_DENIED           0x06
#define ST_NO_DATA          0x08

/* watch flags (u16 on the wire) */
#define WF_SCAN_TICK        0x0001   /* compare in the OS tick hook (ISR context, exact interrupted frame) */
#define WF_SCAN_CRIT        0x0002   /* compare at every critical-section entry (task context, fine-grained) */
#define WF_MODE_MASK        0x000C
#define WF_MODE_LOG         0x0000   /* log every change, follow the new value */
#define WF_MODE_ONESHOT     0x0004   /* log the first change, stop, keep the pre-image in the shadow */
#define WF_MODE_FREEZE      0x0008   /* like ONESHOT, then halt the radio (resumable) with a full context record */
#define WF_FORCE            0x0010   /* allow a range outside plain RAM (MMIO/flash: beware read side effects) */
#define WF_ARMED            0x0100   /* status: slot is comparing */
#define WF_TRIGGERED        0x0200   /* status: a ONESHOT/FREEZE slot fired */
#define DBG_WATCH_SLOTS     8

/* event sources */
#define EV_SRC_TICK         1
#define EV_SRC_CRIT         2
#define EV_SRC_FAULT        3
#define EV_SRC_HALT         4
#define EV_SRC_BOOT         5

/* record kinds */
#define REC_KIND_FAULT      1
#define REC_KIND_WATCH      2
#define REC_KIND_HALT       3

/* record flags */
#define RF_R13_INVALID      0x0001   /* CPU fault: r13 is used to reach the scratch area and is not recoverable */
#define RF_STACK_VALID      0x0002
#define RF_IN_ISR           0x0004   /* EPSR vector field >= 32 (fault inside an interrupt handler) */
#define RF_ISR_FRAME        0x0008   /* isr_frame[] holds the interrupted task's frame */
#define RF_IN_DEBUGGER      0x0010   /* EPC inside the debuglink blob itself */
#define RF_NESTED           0x0020   /* another fault happened while this one was being handled */
#define RF_TCB_VALID        0x0040
#define RF_STACK_OVERFLOW   0x0080   /* task context and SP below the task's StkBasePtr */
#define RF_STACK_LOW        0x0100   /* task context and SP below the task's StkLimitPtr (watermark) */

/* CONFIG keys */
#define CFG_RX_TIMEOUT      0        /* LSR polls per byte before a frame is abandoned */
#define CFG_TICK_BUDGET     1        /* words compared per tick-hook call */
#define CFG_CRIT_BUDGET     2        /* words compared per critical-section call */
#define CFG_TICK_DIV        3        /* scan every Nth tick */
#define CFG_FAULT_SVC       4        /* 1: after a fault, keep servicing the debuglink (default); 0: spin like stock */
#define CFG_UART_CLAIM      5        /* 1: a valid frame claims UART0 (stock CPS RX IRQ masked); 0: share/release */
#define CFG_CLAIM_IDLE      6        /* release the claim after this many OS ticks without a frame (0 = never) */
#define DBG_NCFG            7

#define PERSIST_MAGIC       0x50474244u  /* "DBGP" */
#define STATE_MAGIC         0x53474244u  /* "DBGS" */
#define FREC_MAGIC          0x43455246u  /* "FREC" */
#define EVENT_MAGIC         0x56450000u  /* "EV" in the top half; low half = checksum */
#define RESET_MAGIC         0x21544252u  /* "RBT!" */
#define TEST_MAGIC          0x54534554u  /* "TEST" */

#endif
