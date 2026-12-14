/* dbg2.c -- stock DM-32UV .032 debuglink v2: protocol, fault capture, watchpoints, halt/resume.
 *
 * Runs from XIP flash (blob at 0x030e1080). All state lives at fixed RAM addresses in
 * 0x50000..0x57FFF (dbg2_layout.h); there is no .data/.bss (the link fails if any appears).
 *
 * Contexts this code runs in:
 *   hook   dbg_hook_c: start of an outermost critical section, any task, IE=0 EE=1, service stack
 *   tick   dbg_tick_c: tick ISR via OS_AppTimeTickHookPtr, IE=0 EE=0, service stack
 *   halt   service_loop() entered from hook or tick: IE=0, EE forced to 1 while halted
 *   fault  dbg_fault_c: CPU exception, IE=0, EE set to 1 by the entry, fault stack
 *   boot   dbg_boot_c: before main, IE=0 EE=1, startup stack
 * Nothing here calls stock code, takes a lock, or waits without a bound (except the deliberate
 * service loops).
 *
 * Wire format (unchanged from v1, so the old live.py still works for ping/peek/poke):
 *   request  A5 5A cmd len_lo len_hi payload[len] sum8(cmd..payload)
 *   reply    5A A5 cmd status len_lo len_hi payload[len] sum8(cmd..payload)
 */
#include "dbg2_layout.h"

typedef unsigned int u32;
typedef unsigned short u16;
typedef unsigned char u8;
typedef int s32;

#define REG32(a)    (*(volatile u32 *)(a))
#define RAM32(a)    (*(volatile u32 *)(a))
#define UART_DATA   REG32(T_UART0_BASE + 0x00)
#define UART_LSR    REG32(T_UART0_BASE + 0x14)
#define UART_IER    REG32(T_UART0_BASE + 0x04)
#define UART_LCR    REG32(T_UART0_BASE + 0x0c)
#define LCR_DLAB    0x80u           /* +0/+4 are the divisor latches while set: never touch them then */
#define IER_RX      0x05u           /* ERBFI | ELSI: what the stock CPS receive ISR needs */
#define LSR_DR      0x01u
#define LSR_TEMT    0x40u
#define PSR_EE      0x100u
#define PSR_IE      0x40u
#define PSR_FE      0x10u

/* ---------------------------------------------------------------------------- asm interface */
extern u32  dbg_probe_read(u32 addr, u32 width);
extern void dbg_probe_write(u32 addr, u32 width, u32 value);
extern u32  dbg_probe_cr(u32 index);
extern void dbg_test_fault(u32 type);
extern u32  dbg_do_call(u32 target, const u32 *args4);
extern void _dbg_tramp(void);
extern void _dbg_fault_entry(void);
extern void _dbg_tick_tramp(void);
extern const u8 _reset_code_begin[], _reset_code_end[];
extern const u8 __blob_start[], __blob_end[];
extern const volatile u32 dbg_build_id;

void dbg_hook_c(u32 task_sp);
u32  dbg_tick_c(void);
void dbg_fault_c(void);
void dbg_fault_nested_c(void);
void dbg_boot_c(void);

/* control registers readable through dbg_probe_cr(index) */
static const u8 cr_list[] = { 0, 1, 2, 4, 13, 18, 19, 20, 21, 24, 31 };
#define N_CR ((u32)sizeof(cr_list))

/* ---------------------------------------------------------------------------- structures */
struct fscratch {                 /* offsets fixed: dbg2_entry.S uses them */
    u32 probe_armed;              /* 0x00 */
    u32 probe_vec;                /* 0x04 */
    u32 probe_epc;                /* 0x08 */
    u32 in_fault;                 /* 0x0c */
    u32 r11, r12;                 /* 0x10 0x14 */
    u32 nest_count;               /* 0x18 */
    u32 nest_epc, nest_psr;       /* 0x1c 0x20 */
    u32 rsv[3];                   /* 0x24..0x2f */
    u32 raw[16];                  /* 0x30 r0..r15 */
    u32 raw_epc, raw_epsr, raw_psr, rsv2;   /* 0x70.. */
};

struct watch {                    /* 32 B, reported raw by WATCH_LIST */
    u32 addr, len, flags, shoff;
    u32 cursor, hits, last_tick, last_seq;
};

struct stats {
    u32 frames, bad_cksum, rx_timeouts, junk, probe_faults, hook_slow, tick_calls,
        events, halts, oversize, scans, claim_reasserts, tickhook_rearms, dlab_skips;
};

struct dbg_state {
    struct fscratch fs;           /* 0x000 */
    u32 hook_flags;               /* 0x080 */
    u32 in_call;                  /* 0x084 set while a CMD_CALL callee runs (asm reads ST_IN_CALL) */
    u32 rsv_a[2];
    u32 hook_ctx[17];             /* 0x090 r0..r15, PSR */
    u32 rsv_b[3];
    u32 magic;                    /* 0x0e0 */
    u32 boot;
    u32 cfg[8];
    u32 quiet_until;
    u32 halt_mode, halt_reason, resume_req;
    u32 test_fault_type;
    u32 tick_hook_prev, tick_hook_armed, tick_div_ctr;
    u32 scan_slot, tick_scan_on, watch_paused;
    u32 fault_capture_on, vec_mask, blob_ok, wdt_fixed, cold, tx_fail;
    u32 svc_ctx;                  /* where the current frame is being served */
    u32 uart_claimed, uart_ier_saved, last_frame_tick;
    u32 vec_orig[32];
    struct stats st;
    struct watch w[DBG_WATCH_SLOTS];
};

struct persist {                  /* 64 B */
    u32 magic, version, boot_count, flags;
    u32 reset_count, wdt_fixups, fault_seq, ev_seq;
    u32 rsv0, last_reset_boot, rsv[5];
    u32 crc;
};
#define PF_RESET_REQ 0x1u
#define FREC_NSTACK  58

struct frec {                     /* 512 B */
    u32 magic, size, seq, boot;
    u32 kind, vec, flags, tick;
    u32 r[16];
    u32 epc, epsr, psr, sp;
    u32 tcb, int_nest, isr_sp, nstack;
    u32 stack_base, nest_count, nest_epc, nest_psr;
    u32 tcbw[16];
    u32 isr_frame[17];
    u32 stack[FREC_NSTACK];
    u32 crc;
};

struct event {                    /* 64 B */
    u32 seq, boot, tick;
    u8  src, slot, flags, nchg;
    u32 addr, oldv, newv, aux;
    u32 tcb, pc, lr, sp, psr;
    u32 x0, x1;
    u32 check;
};

#define S   ((struct dbg_state *)DBG_STATE_ADDR)
#define P   ((struct persist *)DBG_PERSIST_ADDR)
#define FREC_CUR   ((struct frec *)DBG_FREC_CUR_ADDR)
#define FREC_PREV  ((struct frec *)DBG_FREC_PREV_ADDR)
#define EVENTS     ((struct event *)DBG_EVENTS_ADDR)
#define TXB ((u8 *)DBG_TXBUF_ADDR)
#define RXB ((u8 *)DBG_RXBUF_ADDR)
#define SHADOW ((u32 *)DBG_SHADOW_ADDR)

#define CT_ASSERT(name, cond) typedef char ct_assert_##name[(cond) ? 1 : -1]
CT_ASSERT(fs_size, sizeof(struct fscratch) == 0x80);
CT_ASSERT(off_probe_vec, __builtin_offsetof(struct fscratch, probe_vec) == FS_PROBE_VEC);
CT_ASSERT(off_in_fault, __builtin_offsetof(struct fscratch, in_fault) == FS_IN_FAULT);
CT_ASSERT(off_r11, __builtin_offsetof(struct fscratch, r11) == FS_R11);
CT_ASSERT(off_nest, __builtin_offsetof(struct fscratch, nest_psr) == FS_NEST_PSR);
CT_ASSERT(off_raw, __builtin_offsetof(struct fscratch, raw) == FS_RAW);
CT_ASSERT(off_raw_psr, __builtin_offsetof(struct fscratch, raw_psr) == FS_RAW_PSR);
CT_ASSERT(off_hook_flags, __builtin_offsetof(struct dbg_state, hook_flags) == ST_HOOK_FLAGS);
CT_ASSERT(off_in_call, __builtin_offsetof(struct dbg_state, in_call) == ST_IN_CALL);
CT_ASSERT(off_call_sp, __builtin_offsetof(struct fscratch, rsv) == FS_CALL_SP);
CT_ASSERT(off_hook_ctx, __builtin_offsetof(struct dbg_state, hook_ctx) == ST_HOOK_CTX);
CT_ASSERT(state_fits, sizeof(struct dbg_state) <= DBG_STATE_MAX);
CT_ASSERT(persist_size, sizeof(struct persist) == 64);
CT_ASSERT(frec_size, sizeof(struct frec) == 512);
CT_ASSERT(event_size, sizeof(struct event) == DBG_EVENT_SIZE);
CT_ASSERT(watch_size, sizeof(struct watch) == 32);
CT_ASSERT(frecs_fit, DBG_FREC_PREV_ADDR + 512 <= DBG_SPARE_ADDR);
CT_ASSERT(events_fit, DBG_EVENTS_ADDR + DBG_EVENTS_N * DBG_EVENT_SIZE <= DBG_STATE_ADDR);

enum { CTX_NONE = 0, CTX_HOOK = 1, CTX_HALT = 2, CTX_FAULT = 3 };
enum { HALT_NONE = 0, HALT_MANUAL = 1, HALT_WATCH = 2, HALT_FAULT = 3 };

/* ---------------------------------------------------------------------------- small helpers */
static inline u32 get_psr(void) { u32 v; __asm__ volatile("mfcr %0, cr<0, 0>" : "=r"(v)); return v; }
static inline void set_psr(u32 v) { __asm__ volatile("mtcr %0, cr<0, 0>" :: "r"(v) : "memory"); }

void *memset(void *d, int c, unsigned n)
{
    u8 *p = (u8 *)d;
    while (n--) { *p++ = (u8)c; }
    return d;
}

void *memcpy(void *d, const void *s, unsigned n)
{
    u8 *p = (u8 *)d; const u8 *q = (const u8 *)s;
    while (n--) { *p++ = *q++; }
    return d;
}

static void zero32(u32 *p, u32 nwords) { while (nwords--) { *p++ = 0; } }
static void fill32(u32 a, u32 b, u32 v) { while (a < b) { RAM32(a) = v; a += 4; } }

static u32 rd16(const u8 *p) { return (u32)p[0] | ((u32)p[1] << 8); }
static u32 rd32(const u8 *p) { return rd16(p) | (rd16(p + 2) << 16); }
static void wr16(u8 *p, u32 v) { p[0] = (u8)v; p[1] = (u8)(v >> 8); }
static void wr32(u8 *p, u32 v) { wr16(p, v); wr16(p + 2, v >> 16); }

static const u32 crc_tab[16] = {
    0x00000000, 0x1DB71064, 0x3B6E20C8, 0x26D930AC, 0x76DC4190, 0x6B6B51F4, 0x4DB26158, 0x5005713C,
    0xEDB88320, 0xF00F9344, 0xD6D6A3E8, 0xCB61B38C, 0x9B64C2B0, 0x86D3D2D4, 0xA00AE278, 0xBDBDF21C,
};
static u32 crc_byte(u32 c, u32 b)
{
    c ^= b & 0xFFu;
    c = (c >> 4) ^ crc_tab[c & 15u];
    c = (c >> 4) ^ crc_tab[c & 15u];
    return c;
}
static u32 crc_words(const u32 *p, u32 nwords)
{
    u32 c = 0xFFFFFFFFu, i, v;
    for (i = 0; i < nwords; i++) {
        v = p[i];
        c = crc_byte(c, v); c = crc_byte(c, v >> 8); c = crc_byte(c, v >> 16); c = crc_byte(c, v >> 24);
    }
    return ~c;
}

static int in_range(u32 a, u32 n, u32 lo, u32 hi) { return a >= lo && a < hi && n <= hi - a; }
static int is_ram(u32 a, u32 n)
{
    return in_range(a, n, T_IRAM_LO, T_IRAM_HI) || in_range(a, n, T_SRAM_LO, T_SRAM_HI);
}
static int overlaps_own(u32 a, u32 n) { return a < DBG_RAM_END && a + n > DBG_RAM_BASE; }
static int is_code(u32 v)
{
    if (v & 1u) { return 0; }
    return (v >= T_IRAM_LO && v < T_IRAM_TEXT_END) || (v >= 0x0300c000u && v < 0x030e8000u);
}

/* probe wrappers: return 1 on success */
static int pread(u32 a, u32 w, u32 *v)
{
    u32 x = dbg_probe_read(a, w);
    if (S->fs.probe_vec) { S->st.probe_faults++; return 0; }
    *v = x;
    return 1;
}
static int pwrite(u32 a, u32 w, u32 v)
{
    dbg_probe_write(a, w, v);
    if (S->fs.probe_vec) { S->st.probe_faults++; return 0; }
    return 1;
}
static u32 pread32_or0(u32 a) { u32 v; return pread(a, 4, &v) ? v : 0u; }

static u32 os_tick(void) { return RAM32(T_OSTICKCTR); }

/* ---------------------------------------------------------------------------- persist */
static void persist_seal(void) { P->crc = crc_words((const u32 *)P, 15); }
static int persist_valid(void)
{
    return P->magic == PERSIST_MAGIC && P->version == DBG_PROTO_VERSION && P->crc == crc_words((const u32 *)P, 15);
}
static void frec_seal(struct frec *r) { r->crc = crc_words((const u32 *)r, 127); }
static int frec_valid(const struct frec *r)
{
    return r->magic == FREC_MAGIC && r->size == sizeof(struct frec) && r->crc == crc_words((const u32 *)r, 127);
}

static u32 ev_check(const struct event *e)
{
    const u32 *w = (const u32 *)e;
    u32 s = 0, i;
    for (i = 0; i < 15; i++) { s += w[i] ^ (w[i] >> 16); }
    return EVENT_MAGIC | (s & 0xFFFFu);
}

/* first two code-looking words on a stack (a cheap call-chain hint for events) */
static void stack_hints(u32 sp, u32 *x0, u32 *x1)
{
    u32 i, v, n = 0;
    *x0 = 0; *x1 = 0;
    if (!is_ram(sp, 4) || (sp & 3u)) { return; }
    for (i = 0; i < 32 && n < 2; i++) {
        if (!is_ram(sp + i * 4u, 4)) { break; }
        v = RAM32(sp + i * 4u);
        if (is_code(v)) { if (n == 0) { *x0 = v; } else { *x1 = v; } n++; }
    }
}

static u32 log_event(u32 src, u32 slot, u32 flags, u32 addr, u32 oldv, u32 newv, u32 aux, u32 nchg,
                     u32 pc, u32 lr, u32 sp, u32 psr)
{
    u32 seq = P->ev_seq;
    struct event *e = &EVENTS[seq % DBG_EVENTS_N];
    e->seq = seq; e->boot = P->boot_count; e->tick = os_tick();
    e->src = (u8)src; e->slot = (u8)slot; e->flags = (u8)flags; e->nchg = (u8)(nchg > 255u ? 255u : nchg);
    e->addr = addr; e->oldv = oldv; e->newv = newv; e->aux = aux;
    e->tcb = RAM32(T_OSTCBCURPTR);
    e->pc = pc; e->lr = lr; e->sp = sp; e->psr = psr;
    stack_hints(sp, &e->x0, &e->x1);
    e->check = ev_check(e);
    P->ev_seq = seq + 1u;
    persist_seal();
    S->st.events++;
    return seq;
}

/* ---------------------------------------------------------------------------- UART */
static int rx_byte(u32 *out)
{
    u32 n = S->cfg[CFG_RX_TIMEOUT];
    while (n--) {
        if (UART_LSR & LSR_DR) { *out = UART_DATA & 0xFFu; return 1; }
    }
    S->st.rx_timeouts++;
    return 0;
}

static void tx_byte(u32 c)
{
    u32 n = 4000000u;               /* bounded: a wedged UART must not hang the radio */
    if (S->tx_fail) { return; }     /* one timeout drops the rest of this reply */
    while (!(UART_LSR & LSR_TEMT)) {
        if (!--n) { S->tx_fail = 1; return; }
    }
    UART_DATA = c & 0xFFu;
}

static void tx_drain(void)
{
    u32 n = 4000000u;
    while (!(UART_LSR & LSR_TEMT) && --n) { }
}

static void reply(u32 cmd, u32 status, const u8 *buf, u32 len)
{
    u32 s, i;
    S->tx_fail = 0;
    tx_byte(0x5A); tx_byte(0xA5);
    tx_byte(cmd); tx_byte(status); tx_byte(len & 0xFFu); tx_byte(len >> 8);
    s = cmd + status + (len & 0xFFu) + (len >> 8);
    for (i = 0; i < len; i++) { tx_byte(buf[i]); s += buf[i]; }
    tx_byte(s & 0xFFu);
}

static void reply_fault(u32 cmd, u32 off)
{
    wr32(TXB, S->fs.probe_epc);
    TXB[4] = (u8)S->fs.probe_vec;
    wr16(TXB + 5, off);
    reply(cmd, ST_MEM_FAULT, TXB, 7);
}

/* ---------------------------------------------------------------------------- fault vectors */
static void vectors_install(void)
{
    u32 v, t, mask = 0;
    volatile u32 *vbr = (volatile u32 *)T_VBR;
    for (v = 1; v < 32; v++) {
        t = vbr[v];
        if (t == (u32)_dbg_fault_entry) { mask |= 1u << v; continue; }
        /* only entries stock aims at a `br .` spin (00 04); vector 7 (-> rte) and anything else stays */
        if (in_range(t, 2, T_XIP_LO, T_XIP_HI) && !(t & 1u) && *(const volatile u16 *)t == 0x0400u) {
            S->vec_orig[v] = t;
            vbr[v] = (u32)_dbg_fault_entry;
            mask |= 1u << v;
        }
    }
    S->vec_mask = mask;
    S->fault_capture_on = 1;
}

static void vectors_restore(void)
{
    u32 v;
    volatile u32 *vbr = (volatile u32 *)T_VBR;
    for (v = 1; v < 32; v++) {
        if ((S->vec_mask & (1u << v)) && S->vec_orig[v] && vbr[v] == (u32)_dbg_fault_entry) {
            vbr[v] = S->vec_orig[v];
        }
    }
    S->vec_mask = 0;
    S->fault_capture_on = 0;
}

/* ---------------------------------------------------------------------------- records */
static void rec_task_info(struct frec *r)
{
    u32 i, tcb = pread32_or0(T_OSTCBCURPTR), nest;
    r->tcb = tcb;
    if (pread(T_OSINTNESTING, 1, &nest)) { r->int_nest = nest; }
    if (is_ram(tcb, 64)) {
        for (i = 0; i < 16; i++) { r->tcbw[i] = pread32_or0(tcb + i * 4u); }
        r->flags |= RF_TCB_VALID;
    }
}

/* Stack words from sp upward, stopping at the top of the stack sp belongs to when that is known
 * (the debuglink's own stacks, or the current task's [StkBase, StkBase + 4*StkSize)). For a task
 * stack, SP below StkBase / StkLimit is flagged as an overflow / a low stack. */
static void rec_stack(struct frec *r, u32 sp)
{
    u32 i, v, n = 0, top = 0;
    r->stack_base = sp;
    if (sp >= DBG_SVCSTK_BASE && sp < DBG_SVCSTK_TOP) { top = DBG_SVCSTK_TOP; }
    else if (sp >= DBG_FLTSTK_BASE && sp < DBG_FLTSTK_TOP) { top = DBG_FLTSTK_TOP; }
    else if (r->flags & RF_TCB_VALID) {
        u32 base = r->tcbw[T_TCB_STKBASE / 4], words = r->tcbw[T_TCB_STKSIZE / 4], lim = r->tcbw[T_TCB_STKLIMIT / 4];
        if (is_ram(base, 4) && words && words < 0x10000u) {
            u32 end = base + words * 4u;
            if (sp >= base && sp < end) { top = end; }
            if (sp < base && base - sp < 0x10000u) { r->flags |= RF_STACK_OVERFLOW; }
            else if (lim > base && lim < end && sp < lim) { r->flags |= RF_STACK_LOW; }
        }
    }
    if (!(sp & 3u) && is_ram(sp, 4)) {
        for (i = 0; i < FREC_NSTACK; i++) {
            u32 a = sp + i * 4u;
            if ((top && a >= top) || !is_ram(a, 4) || !pread(a, 4, &v)) { break; }
            r->stack[i] = v;
            n++;
        }
        if (n) { r->flags |= RF_STACK_VALID; }
    }
    r->nstack = n;
}

static void rec_isr_frame(struct frec *r)
{
    u32 i, f = pread32_or0(T_ISR_SAVED_SP);
    r->isr_sp = f;
    if (f && !(f & 3u) && is_ram(f, 0x44)) {
        for (i = 0; i < 17; i++) { r->isr_frame[i] = pread32_or0(f + i * 4u); }
        r->flags |= RF_ISR_FRAME;
    }
}

static struct frec *rec_begin(u32 kind, u32 vec)
{
    struct frec *r = FREC_CUR;
    zero32((u32 *)r, 128);
    r->magic = FREC_MAGIC; r->size = sizeof(struct frec);
    r->seq = P->fault_seq; r->boot = P->boot_count;
    r->kind = kind; r->vec = vec; r->tick = os_tick();
    return r;
}

static void rec_finish(struct frec *r)
{
    frec_seal(r);
    P->fault_seq++;
    persist_seal();
}

/* A halt from the hook: the critical-section caller's registers are in hook_ctx. */
static void halt_record_hook(u32 kind, u32 reason, u32 task_sp)
{
    struct frec *r = rec_begin(kind, reason);
    u32 i;
    for (i = 0; i < 16; i++) { r->r[i] = S->hook_ctx[i]; }
    r->flags |= RF_R13_INVALID;
    r->psr = S->hook_ctx[16];
    r->epc = pread32_or0(task_sp);      /* return address CPU_IntDisMeasStart pushed: the critical-section site */
    r->sp = task_sp;
    rec_task_info(r);
    rec_stack(r, task_sp);
    rec_finish(r);
}

/* A halt from the tick ISR: the interrupted context's complete frame (incl. r13) is at *ISR_SAVED_SP. */
static void halt_record_tick(u32 kind, u32 reason)
{
    struct frec *r = rec_begin(kind, reason);
    u32 i, f = pread32_or0(T_ISR_SAVED_SP);
    if (f && !(f & 3u) && is_ram(f, 0x44)) {
        for (i = 0; i < 14; i++) { r->r[i] = pread32_or0(f + i * 4u); }
        r->r[15] = pread32_or0(f + 0x38);
        r->epsr = pread32_or0(f + 0x3c);
        r->epc = pread32_or0(f + 0x40);
        r->sp = r->r[14] = f + 0x44;
        r->isr_sp = f;
        r->flags |= RF_ISR_FRAME;
    }
    r->psr = get_psr();
    rec_task_info(r);
    rec_stack(r, r->sp);
    rec_finish(r);
}

/* ---------------------------------------------------------------------------- service loop */
static void dbg_frame(void);

static void service_loop(u32 mode, u32 reason)
{
    u32 psr = get_psr();
    u32 saved_ctx = S->svc_ctx;
    set_psr((psr | PSR_EE) & ~(PSR_IE | PSR_FE));
    S->halt_mode = mode; S->halt_reason = reason; S->resume_req = 0;
    S->st.halts++;
    for (;;) {
        S->svc_ctx = (mode == HALT_FAULT) ? CTX_FAULT : CTX_HALT;
        if (UART_LSR & LSR_DR) { dbg_frame(); }
        if (S->resume_req && mode != HALT_FAULT) { break; }
    }
    S->resume_req = 0; S->halt_mode = HALT_NONE; S->svc_ctx = saved_ctx;
    set_psr(psr);
}

/* ---------------------------------------------------------------------------- tick hook, UART0 claim */
/* The tick hook stays installed once the OS runs (OSInit clears OS_AppTimeTickHookPtr, so it is
 * installed after the first tick). A hook stock had installed is chained (tail-called). */
static void tick_hook_arm(void)
{
    volatile u32 *hp = (volatile u32 *)T_TICKHOOK_PTR;
    u32 cur = *hp;
    if (cur != (u32)_dbg_tick_tramp) {
        S->tick_hook_prev = is_code(cur) ? cur : 0u;
        *hp = (u32)_dbg_tick_tramp;
        if (S->tick_hook_armed) { S->st.tickhook_rearms++; }
    }
    S->tick_hook_armed = 1;
}

/* The stock CPS receive ISR (UART0 RX IRQ) drains every byte that arrives while IE=1 into its own
 * ring, so a request whose first byte lands outside a critical section is lost. A valid frame
 * claims the port: the RX/line-status IRQ enables are cleared (and kept clear by the tick hook) until
 * the claim is released (idle timeout, QUIET, CONFIG uart_claim=0); then stock's enables come back. */
static void uart_claim(void)
{
    u32 ier;
    if (UART_LCR & LCR_DLAB) { S->st.dlab_skips++; return; }
    ier = UART_IER;
    if (!S->uart_claimed) { S->uart_ier_saved = ier & 0xFFu; S->uart_claimed = 1; }
    if (ier & IER_RX) { S->uart_ier_saved |= ier & IER_RX; UART_IER = ier & ~IER_RX; }
}

static void uart_release(void)
{
    if (!S->uart_claimed) { return; }
    if (UART_LCR & LCR_DLAB) { S->st.dlab_skips++; return; }          /* retried by the tick hook */
    UART_IER = (UART_IER & ~IER_RX) | (S->uart_ier_saved & IER_RX);
    S->uart_claimed = 0;
}

static void uart_guard(void)
{
    u32 ier;
    if (!S->uart_claimed) { return; }
    if (S->cfg[CFG_CLAIM_IDLE] && os_tick() - S->last_frame_tick > S->cfg[CFG_CLAIM_IDLE]) { uart_release(); return; }
    if (UART_LCR & LCR_DLAB) { return; }
    ier = UART_IER;
    if (ier & IER_RX) {                 /* stock re-enabled its receive IRQ: note it, mask it again */
        S->uart_ier_saved |= ier & IER_RX;
        UART_IER = ier & ~IER_RX;
        S->st.claim_reasserts++;
    }
}

static void late_init(void)
{
    if (!os_tick()) { return; }         /* OS not ticking yet: OSInit may still clear the hook pointer */
    S->hook_flags &= ~HF_LATE_INIT;
    tick_hook_arm();
}

/* ---------------------------------------------------------------------------- watches */
static void recompute_scan(void)
{
    u32 i, t = 0, c = 0;
    for (i = 0; i < DBG_WATCH_SLOTS; i++) {
        if (S->w[i].flags & WF_ARMED) {
            if (S->w[i].flags & WF_SCAN_TICK) { t++; }
            if (S->w[i].flags & WF_SCAN_CRIT) { c++; }
        }
    }
    S->tick_scan_on = t;
    if (c && !S->watch_paused) { S->hook_flags |= HF_CRIT_SCAN; } else { S->hook_flags &= ~HF_CRIT_SCAN; }
    if (t && !S->tick_hook_armed) { tick_hook_arm(); }
}

/* Event context. tick: the interrupted frame. crit: *task_sp = the critical-section call site. */
static void ev_context(u32 src, u32 task_sp, u32 *pc, u32 *lr, u32 *sp, u32 *psr)
{
    *pc = *lr = *sp = *psr = 0;
    if (src == EV_SRC_TICK) {
        u32 f = RAM32(T_ISR_SAVED_SP);
        if (f && !(f & 3u) && is_ram(f, 0x44)) {
            *pc = RAM32(f + 0x40); *lr = RAM32(f + 0x38); *psr = RAM32(f + 0x3c); *sp = f + 0x44;
        }
    } else if (task_sp && !(task_sp & 3u) && is_ram(task_sp, 4)) {
        *pc = RAM32(task_sp); *lr = S->hook_ctx[15]; *psr = S->hook_ctx[16]; *sp = task_sp + 4u;
    }
}

static void watch_scan(u32 src, u32 task_sp)
{
    u32 k, budget, srcflag;
    if (S->watch_paused) { return; }
    budget = S->cfg[src == EV_SRC_TICK ? CFG_TICK_BUDGET : CFG_CRIT_BUDGET];
    srcflag = (src == EV_SRC_TICK) ? WF_SCAN_TICK : WF_SCAN_CRIT;
    S->st.scans++;
    for (k = 0; k < DBG_WATCH_SLOTS && budget; k++) {
        u32 i = (S->scan_slot + k) & (DBG_WATCH_SLOTS - 1u);
        struct watch *w = &S->w[i];
        u32 nw, cur, end, j, first = 0, fo = 0, fn = 0, second = 0, nchg = 0, mode;
        volatile u32 *live;
        u32 *sh;
        if ((w->flags & (WF_ARMED | srcflag)) != (WF_ARMED | srcflag)) { continue; }
        nw = w->len >> 2;
        cur = w->cursor;
        end = cur + budget; if (end > nw) { end = nw; }
        live = (volatile u32 *)w->addr;
        sh = SHADOW + (w->shoff >> 2);
        mode = w->flags & WF_MODE_MASK;
        for (j = cur; j < end; j++) {
            u32 v = live[j];
            if (v != sh[j]) {
                if (!nchg) { first = j; fo = sh[j]; fn = v; } else if (nchg == 1) { second = w->addr + j * 4u; }
                nchg++;
                if (mode == WF_MODE_LOG) { sh[j] = v; }
            }
        }
        budget -= end - cur;
        w->cursor = (end >= nw) ? 0u : end;
        if (nchg) {
            u32 pc, lr, sp, psr;
            ev_context(src, task_sp, &pc, &lr, &sp, &psr);
            w->hits++;
            w->last_tick = os_tick();
            w->last_seq = log_event(src, i, 0, w->addr + first * 4u, fo, fn, second, nchg, pc, lr, sp, psr);
            if (mode != WF_MODE_LOG) {
                w->flags = (w->flags & ~WF_ARMED) | WF_TRIGGERED;
                recompute_scan();
            }
            if (mode == WF_MODE_FREEZE) {
                S->scan_slot = (i + 1u) & (DBG_WATCH_SLOTS - 1u);
                if (src == EV_SRC_TICK) { halt_record_tick(REC_KIND_WATCH, i); }
                else { halt_record_hook(REC_KIND_WATCH, i, task_sp); }
                service_loop(HALT_WATCH, i);
                return;
            }
        }
    }
    S->scan_slot = (S->scan_slot + 1u) & (DBG_WATCH_SLOTS - 1u);
}

/* first-fit allocation in the shadow pool, skipping the other configured slots */
static int shadow_alloc(u32 slot, u32 len, u32 *off)
{
    u32 o = 0, i, moved;
    do {
        moved = 0;
        for (i = 0; i < DBG_WATCH_SLOTS; i++) {
            struct watch *w = &S->w[i];
            if (i == slot || !w->len) { continue; }
            if (o < w->shoff + w->len && w->shoff < o + len) { o = w->shoff + w->len; moved = 1; }
        }
    } while (moved);
    if (o + len > DBG_SHADOW_SIZE) { return 0; }
    *off = o;
    return 1;
}

static int shadow_fill(struct watch *w, u32 *faultoff)
{
    u32 j, v, *sh = SHADOW + (w->shoff >> 2);
    for (j = 0; j < (w->len >> 2); j++) {
        if (!pread(w->addr + j * 4u, 4, &v)) { *faultoff = j * 4u; return 0; }
        sh[j] = v;
    }
    w->cursor = 0;
    return 1;
}

/* ---------------------------------------------------------------------------- commands */
static void cmd_ping(void)
{
    static const u8 v[9] = { 'U', 'C', 'O', 'S', '-', 'D', 'B', 'G', '1' };
    reply(CMD_PING, ST_OK, v, 9);
}

static u32 stack_used(u32 base, u32 top)
{
    u32 a = base;
    while (a < top && RAM32(a) == DBG_STACK_FILL) { a += 4; }
    return top - a;
}

static u32 canary_bad(void)
{
    u32 a, bad = 0;
    for (a = DBG_CANARY_ADDR; a < DBG_CANARY_END; a += 4) { if (RAM32(a) != DBG_CANARY_WORD) { bad++; } }
    for (a = DBG_SPARE_ADDR; a < DBG_SPARE_END; a += 4) { if (RAM32(a) != DBG_CANARY_WORD) { bad++; } }
    return bad;
}

static void cmd_info(void)
{
    u8 *b = TXB;
    u32 flags = 0, bad = canary_bad(), n = 0, i;
    if (S->blob_ok) { flags |= 1u << 0; }
    if (S->fault_capture_on) { flags |= 1u << 1; }
    if (S->tick_hook_armed) { flags |= 1u << 2; }
    if (S->watch_paused) { flags |= 1u << 3; }
    if (S->halt_mode) { flags |= 1u << 4; }
    if (frec_valid(FREC_PREV)) { flags |= 1u << 5; }
    if (frec_valid(FREC_CUR)) { flags |= 1u << 6; }
    if (!bad) { flags |= 1u << 7; }
    if (S->quiet_until) { flags |= 1u << 8; }
    if (S->fs.in_fault) { flags |= 1u << 9; }
    if (S->wdt_fixed) { flags |= 1u << 10; }
    if (S->uart_claimed) { flags |= 1u << 11; }
    if (S->hook_flags & HF_LATE_INIT) { flags |= 1u << 12; }
#define PUT(v) do { wr32(b + n, (u32)(v)); n += 4; } while (0)
    PUT(0x32474244u);                                     /*   0 "DBG2" */
    PUT(DBG_PROTO_VERSION | (0u << 16));                  /*   4 version | info size (patched below) */
    PUT(dbg_build_id);                                    /*   8 */
    PUT(flags);                                           /*  12 */
    PUT(P->boot_count);                                   /*  16 */
    PUT(P->reset_count);                                  /*  20 */
    PUT(P->wdt_fixups);                                   /*  24 */
    PUT(S->cold);                                         /*  28 */
    PUT(S->halt_mode | (S->halt_reason << 8) | (S->svc_ctx << 16));  /*  32 */
    PUT(P->fault_seq);                                    /*  36 */
    PUT(P->ev_seq);                                       /*  40 */
    PUT(DBG_EVENTS_N);                                    /*  44 */
    PUT(os_tick());                                       /*  48 */
    PUT(RAM32(T_OSTCBCURPTR));                            /*  52 */
    PUT(S->vec_mask);                                     /*  56 */
    PUT(stack_used(DBG_SVCSTK_BASE, DBG_SVCSTK_TOP));     /*  60 */
    PUT(stack_used(DBG_FLTSTK_BASE, DBG_FLTSTK_TOP));     /*  64 */
    PUT(bad);                                             /*  68 */
    PUT(S->st.frames);                                    /*  72 */
    PUT(S->st.bad_cksum);                                 /*  76 */
    PUT(S->st.rx_timeouts);                               /*  80 */
    PUT(S->st.junk);                                      /*  84 */
    PUT(S->st.probe_faults);                              /*  88 */
    PUT(S->st.hook_slow);                                 /*  92 */
    PUT(S->st.tick_calls);                                /*  96 */
    PUT(S->st.events);                                    /* 100 */
    PUT(S->st.halts);                                     /* 104 */
    PUT(S->fs.nest_count);                                /* 108 */
    PUT(DBG_PERSIST_ADDR);                                /* 112 */
    PUT(DBG_FREC_CUR_ADDR);                               /* 116 */
    PUT(DBG_FREC_PREV_ADDR);                              /* 120 */
    PUT(DBG_EVENTS_ADDR);                                 /* 124 */
    PUT(DBG_STATE_ADDR);                                  /* 128 */
    PUT(DBG_SHADOW_ADDR);                                 /* 132 */
    PUT(DBG_SHADOW_SIZE);                                 /* 136 */
    PUT(__blob_start);                                    /* 140 */
    PUT(__blob_end);                                      /* 144 */
    PUT(_dbg_tramp);                                      /* 148 */
    PUT(_dbg_fault_entry);                                /* 152 */
    PUT(DBG_MAX_PAYLOAD);                                 /* 156 */
    for (i = 0; i < 5; i++) { PUT(S->cfg[i]); }           /* 160..179 */
    PUT(DBG_WATCH_SLOTS | (DBG_EVENT_SIZE << 8) | (sizeof(struct frec) << 16));   /* 180 */
    PUT(RAM32(T_TICKHOOK_PTR));                           /* 184 */
    PUT(S->st.scans);                                     /* 188 */
    PUT(S->quiet_until);                                  /* 192 */
    PUT(P->last_reset_boot);                              /* 196 */
    PUT(S->uart_claimed | (S->uart_ier_saved << 8) | ((UART_IER & 0xFFu) << 16) | ((UART_LCR & 0xFFu) << 24));  /* 200 */
    PUT(S->st.claim_reasserts);                           /* 204 */
    PUT(S->last_frame_tick);                              /* 208 */
    PUT(S->st.tickhook_rearms);                           /* 212 */
    PUT(S->cfg[CFG_UART_CLAIM]);                          /* 216 */
    PUT(S->cfg[CFG_CLAIM_IDLE]);                          /* 220 */
    PUT(S->st.dlab_skips);                                /* 224 */
#undef PUT
    wr16(b + 6, n);
    reply(CMD_INFO, ST_OK, b, n);
}

static void cmd_quiet(const u8 *p, u32 len)
{
    u32 t;
    if (len != 4) { reply(CMD_QUIET, ST_BAD_ARGS, 0, 0); return; }
    t = rd32(p);
    reply(CMD_QUIET, ST_OK, 0, 0);
    tx_drain();
    if (t) { uart_release(); }          /* hand the port back to stock (CPS) for the quiet period */
    S->quiet_until = t ? (os_tick() + t) | 1u : 0u;
}

static void cmd_config(const u8 *p, u32 len)
{
    u32 k, old;
    if (len != 1 && len != 5) { reply(CMD_CONFIG, ST_BAD_ARGS, 0, 0); return; }
    k = p[0];
    if (k >= 8) { reply(CMD_CONFIG, ST_BAD_ARGS, 0, 0); return; }
    old = S->cfg[k];
    if (len == 5) {
        u32 v = rd32(p + 1);
        if ((k == CFG_RX_TIMEOUT && v < 1000u) || ((k == CFG_TICK_BUDGET || k == CFG_CRIT_BUDGET || k == CFG_TICK_DIV) && v == 0) ||
            (k == CFG_UART_CLAIM && v > 1u) || k >= DBG_NCFG) {
            reply(CMD_CONFIG, ST_BAD_ARGS, 0, 0); return;
        }
        S->cfg[k] = v;
        if (k == CFG_UART_CLAIM && !v) { uart_release(); }
    }
    wr32(TXB, old); wr32(TXB + 4, S->cfg[k]);
    reply(CMD_CONFIG, ST_OK, TXB, 8);
}

static void cmd_peek(const u8 *p, u32 len)
{
    u32 a, n, i, v;
    if (len != 6) { reply(CMD_PEEK, ST_BAD_ARGS, 0, 0); return; }
    a = rd32(p); n = rd16(p + 4);
    if (n > DBG_MAX_PAYLOAD) { n = DBG_MAX_PAYLOAD; }
    for (i = 0; i < n; i++) {
        if (!pread(a + i, 1, &v)) { reply_fault(CMD_PEEK, i); return; }
        TXB[i] = (u8)v;
    }
    reply(CMD_PEEK, ST_OK, TXB, n);
}

static void cmd_poke(const u8 *p, u32 len)
{
    u32 a, i;
    if (len < 4) { reply(CMD_POKE, ST_BAD_ARGS, 0, 0); return; }
    a = rd32(p);
    for (i = 4; i < len; i++) {           /* the checksum was verified before we got here */
        if (!pwrite(a + i - 4u, 1, p[i])) { reply_fault(CMD_POKE, i - 4u); return; }
    }
    reply(CMD_POKE, ST_OK, 0, 0);
}

static int width_ok(u32 w) { return w == 1 || w == 2 || w == 4; }

static void cmd_readw(const u8 *p, u32 len)
{
    u32 a, cnt, w, i, v;
    if (len != 7) { reply(CMD_READW, ST_BAD_ARGS, 0, 0); return; }
    a = rd32(p); cnt = rd16(p + 4); w = p[6];
    if (!width_ok(w) || !cnt || cnt * w > DBG_MAX_PAYLOAD) { reply(CMD_READW, ST_BAD_ARGS, 0, 0); return; }
    for (i = 0; i < cnt; i++) {
        if (!pread(a + i * w, w, &v)) { reply_fault(CMD_READW, i * w); return; }
        if (w == 1) { TXB[i] = (u8)v; } else if (w == 2) { wr16(TXB + i * 2u, v); } else { wr32(TXB + i * 4u, v); }
    }
    reply(CMD_READW, ST_OK, TXB, cnt * w);
}

static void cmd_writew(const u8 *p, u32 len)
{
    u32 a, w, i, cnt, v;
    if (len < 6) { reply(CMD_WRITEW, ST_BAD_ARGS, 0, 0); return; }
    w = p[0]; a = rd32(p + 1);
    if (!width_ok(w) || (len - 5u) % w) { reply(CMD_WRITEW, ST_BAD_ARGS, 0, 0); return; }
    cnt = (len - 5u) / w;
    for (i = 0; i < cnt; i++) {
        const u8 *q = p + 5u + i * w;
        v = (w == 1) ? q[0] : (w == 2) ? rd16(q) : rd32(q);
        if (!pwrite(a + i * w, w, v)) { reply_fault(CMD_WRITEW, i * w); return; }
    }
    reply(CMD_WRITEW, ST_OK, 0, 0);
}

static void cmd_rdlist(const u8 *p, u32 len)
{
    u32 n, i, a, w, v, ok;
    if (!len || len % 5u || (len / 5u) * 10u > DBG_MAX_PAYLOAD) { reply(CMD_RDLIST, ST_BAD_ARGS, 0, 0); return; }
    n = len / 5u;
    for (i = 0; i < n; i++) {
        a = rd32(p + i * 5u); w = p[i * 5u + 4u];
        ok = width_ok(w) && pread(a, w, &v);
        wr32(TXB + i * 10u, a);
        TXB[i * 10u + 4u] = (u8)w;
        TXB[i * 10u + 5u] = ok ? 0u : (width_ok(w) ? (u8)S->fs.probe_vec : 0xFEu);
        wr32(TXB + i * 10u + 6u, ok ? v : 0u);
    }
    reply(CMD_RDLIST, ST_OK, TXB, n * 10u);
}

static void cmd_modify(const u8 *p, u32 len)
{
    u32 w, a, clr, set, old, nv;
    if (len != 13) { reply(CMD_MODIFY, ST_BAD_ARGS, 0, 0); return; }
    w = p[0]; a = rd32(p + 1); clr = rd32(p + 5); set = rd32(p + 9);
    if (!width_ok(w)) { reply(CMD_MODIFY, ST_BAD_ARGS, 0, 0); return; }
    if (!pread(a, w, &old)) { reply_fault(CMD_MODIFY, 0); return; }
    if (!pwrite(a, w, (old & ~clr) | set)) { reply_fault(CMD_MODIFY, 0); return; }
    if (!pread(a, w, &nv)) { reply_fault(CMD_MODIFY, 0); return; }
    wr32(TXB, old); wr32(TXB + 4, nv);
    reply(CMD_MODIFY, ST_OK, TXB, 8);
}

static void cmd_crc32(const u8 *p, u32 len)
{
    u32 a, n, i, v, c = 0xFFFFFFFFu;
    if (len != 8) { reply(CMD_CRC32, ST_BAD_ARGS, 0, 0); return; }
    a = rd32(p); n = rd32(p + 4);
    if (n > 0x100000u) { reply(CMD_CRC32, ST_BAD_ARGS, 0, 0); return; }
    for (i = 0; i < n; i++) {
        if (!pread(a + i, 1, &v)) { reply_fault(CMD_CRC32, i); return; }
        c = crc_byte(c, v);
    }
    wr32(TXB, ~c); wr32(TXB + 4, n);
    reply(CMD_CRC32, ST_OK, TXB, 8);
}

/* CALL: run an arbitrary code address with up to 4 register args, return its r0. Interrupts are masked
 * for the duration, so the callee must not block on an ISR or another task. Only from the hook/halt
 * context (EE=1, IE=0); the callee runs on its own stack and a fault inside it is captured as a record. */
static void cmd_call(const u8 *p, u32 len)
{
    u32 target, argc, args[4] = { 0, 0, 0, 0 }, i, ret;
    if (len < 5) { reply(CMD_CALL, ST_BAD_ARGS, 0, 0); return; }
    target = rd32(p);
    argc = p[4];
    if (argc > 4 || len != 5u + argc * 4u) { reply(CMD_CALL, ST_BAD_ARGS, 0, 0); return; }
    /* target must be a 16-bit-aligned instruction address in executable memory: flash XIP code, the IRAM
     * .text copy, or anywhere in IRAM (0x10000..0x58000) so staged shellcode can be called. */
    if ((target & 1u) || (!is_code(target) && !in_range(target, 2, T_IRAM_LO, T_IRAM_HI))) {
        reply(CMD_CALL, ST_BAD_ARGS, 0, 0); return;
    }
    if (S->svc_ctx != CTX_HOOK && S->svc_ctx != CTX_HALT) { reply(CMD_CALL, ST_BAD_STATE, 0, 0); return; }
    for (i = 0; i < argc; i++) { args[i] = rd32(p + 5u + i * 4u); }
    tx_drain();                     /* nothing half-sent if the callee never returns */
    ret = dbg_do_call(target, args);
    wr32(TXB, ret);
    reply(CMD_CALL, ST_OK, TXB, 4);
}

static void cmd_regs(void)
{
    u8 *b = TXB;
    u32 i, n = 0, v;
    static const u32 osw[6] = { T_OSTCBCURPTR, T_OSTICKCTR, T_OSINTNESTING, T_OSIDLECTR, T_TICKHOOK_PTR, T_ISR_SAVED_SP };
    b[n++] = (u8)S->svc_ctx;
    b[n++] = (u8)N_CR;
    for (i = 0; i < N_CR; i++) {
        v = dbg_probe_cr(i);
        b[n++] = cr_list[i];
        b[n++] = (u8)S->fs.probe_vec;
        wr32(b + n, S->fs.probe_vec ? 0u : v); n += 4;
    }
    for (i = 0; i < 17; i++) { wr32(b + n, S->hook_ctx[i]); n += 4; }
    for (i = 0; i < 6; i++) {
        u32 w = (osw[i] == T_OSINTNESTING) ? 1u : 4u;
        if (!pread(osw[i], w, &v)) { v = 0xFFFFFFFFu; }
        wr32(b + n, osw[i]); n += 4;
        wr32(b + n, v); n += 4;
    }
    reply(CMD_REGS, ST_OK, b, n);
}

static struct frec *frec_sel(u32 which) { return which ? FREC_PREV : FREC_CUR; }

static void cmd_fault_get(const u8 *p, u32 len)
{
    struct frec *r;
    u32 off, n;
    if (len != 5 || p[0] > 1) { reply(CMD_FAULT_GET, ST_BAD_ARGS, 0, 0); return; }
    r = frec_sel(p[0]); off = rd16(p + 1); n = rd16(p + 3);
    if (off > sizeof(struct frec)) { off = sizeof(struct frec); }
    if (n > sizeof(struct frec) - off) { n = sizeof(struct frec) - off; }
    if (n > DBG_MAX_PAYLOAD) { n = DBG_MAX_PAYLOAD; }
    reply(CMD_FAULT_GET, frec_valid(r) ? ST_OK : ST_NO_DATA, (const u8 *)r + off, n);
}

static void cmd_fault_clear(const u8 *p, u32 len)
{
    if (len != 1 || p[0] > 2) { reply(CMD_FAULT_CLEAR, ST_BAD_ARGS, 0, 0); return; }
    if (p[0] == 0 || p[0] == 2) { FREC_CUR->magic = 0; }
    if (p[0] == 1 || p[0] == 2) { FREC_PREV->magic = 0; }
    reply(CMD_FAULT_CLEAR, ST_OK, 0, 0);
}

static void cmd_fault_ctl(const u8 *p, u32 len)
{
    if (len < 1) { reply(CMD_FAULT_CTL, ST_BAD_ARGS, 0, 0); return; }
    if (p[0] == 0 && len == 1) { vectors_restore(); }
    else if (p[0] == 1 && len == 1) { vectors_install(); }
    else if (p[0] == 2 && len == 6 && rd32(p + 1) == TEST_MAGIC && p[5] >= 1 && p[5] <= 5) {
        if (S->svc_ctx != CTX_HOOK) { reply(CMD_FAULT_CTL, ST_BAD_STATE, 0, 0); return; }
        S->test_fault_type = p[5];
        S->hook_flags |= HF_TEST_FAULT;
    } else { reply(CMD_FAULT_CTL, ST_BAD_ARGS, 0, 0); return; }
    wr32(TXB, S->vec_mask); TXB[4] = (u8)S->fault_capture_on;
    reply(CMD_FAULT_CTL, ST_OK, TXB, 5);
}

static void cmd_watch_set(const u8 *p, u32 len)
{
    u32 slot, flags, a, n, off, foff;
    struct watch *w;
    if (len != 11) { reply(CMD_WATCH_SET, ST_BAD_ARGS, 0, 0); return; }
    slot = p[0]; flags = rd16(p + 1); a = rd32(p + 3); n = rd32(p + 7);
    if (slot >= DBG_WATCH_SLOTS || (a & 3u) || (n & 3u) || !n || n > DBG_SHADOW_SIZE ||
        !(flags & (WF_SCAN_TICK | WF_SCAN_CRIT)) || (flags & WF_MODE_MASK) == WF_MODE_MASK) {
        reply(CMD_WATCH_SET, ST_BAD_ARGS, 0, 0); return;
    }
    if (!(flags & WF_FORCE) && (!is_ram(a, n) || overlaps_own(a, n))) { reply(CMD_WATCH_SET, ST_DENIED, 0, 0); return; }
    w = &S->w[slot];
    w->flags = 0; w->len = 0;
    recompute_scan();
    if (!shadow_alloc(slot, n, &off)) { reply(CMD_WATCH_SET, ST_BAD_STATE, 0, 0); return; }
    w->addr = a; w->len = n; w->shoff = off;
    w->hits = 0; w->last_tick = 0; w->last_seq = 0xFFFFFFFFu;
    w->flags = flags & (WF_SCAN_TICK | WF_SCAN_CRIT | WF_MODE_MASK | WF_FORCE);
    if (!shadow_fill(w, &foff)) { w->len = 0; w->flags = 0; reply_fault(CMD_WATCH_SET, foff); return; }
    w->flags |= WF_ARMED;
    recompute_scan();
    TXB[0] = (u8)slot; wr32(TXB + 1, off); wr32(TXB + 5, n);
    reply(CMD_WATCH_SET, ST_OK, TXB, 9);
}

static void cmd_watch_clr(const u8 *p, u32 len)
{
    u32 i;
    if (len != 1 || (p[0] >= DBG_WATCH_SLOTS && p[0] != 0xFF)) { reply(CMD_WATCH_CLR, ST_BAD_ARGS, 0, 0); return; }
    for (i = 0; i < DBG_WATCH_SLOTS; i++) {
        if (p[0] == 0xFF || p[0] == i) { zero32((u32 *)&S->w[i], sizeof(struct watch) / 4u); }
    }
    recompute_scan();
    reply(CMD_WATCH_CLR, ST_OK, 0, 0);
}

static void cmd_watch_list(void)
{
    reply(CMD_WATCH_LIST, ST_OK, (const u8 *)S->w, sizeof(S->w));
}

static void cmd_watch_events(const u8 *p, u32 len)
{
    u32 from, max, seq, cnt = 0, n = 5;
    if (len != 5) { reply(CMD_WATCH_EVENTS, ST_BAD_ARGS, 0, 0); return; }
    from = rd32(p); max = p[4];
    if (max > 7) { max = 7; }
    if ((s32)(P->ev_seq - from) < 0) { from = P->ev_seq; }                     /* nothing that new yet */
    if (P->ev_seq - from > DBG_EVENTS_N) { from = P->ev_seq - DBG_EVENTS_N; }   /* older ones were overwritten */
    for (seq = from; seq != P->ev_seq && cnt < max; seq++) {
        const struct event *e = &EVENTS[seq % DBG_EVENTS_N];
        if (e->seq != seq || e->check != ev_check(e)) { continue; }
        memcpy(TXB + n, e, sizeof(*e));
        n += sizeof(*e); cnt++;
    }
    TXB[0] = (u8)cnt;
    wr32(TXB + 1, seq);                 /* where to continue */
    reply(CMD_WATCH_EVENTS, ST_OK, TXB, n);
}

static void cmd_watch_diff(const u8 *p, u32 len)
{
    u32 slot, j, max, cnt = 0, n = 6, v;
    struct watch *w;
    u32 *sh;
    if (len != 7) { reply(CMD_WATCH_DIFF, ST_BAD_ARGS, 0, 0); return; }
    slot = p[0]; j = rd32(p + 1); max = rd16(p + 5);
    if (slot >= DBG_WATCH_SLOTS || !S->w[slot].len) { reply(CMD_WATCH_DIFF, ST_BAD_ARGS, 0, 0); return; }
    if (max > 42) { max = 42; }
    w = &S->w[slot];
    sh = SHADOW + (w->shoff >> 2);
    for (; j < (w->len >> 2) && cnt < max; j++) {
        if (!pread(w->addr + j * 4u, 4, &v)) { reply_fault(CMD_WATCH_DIFF, j * 4u); return; }
        if (v != sh[j]) {
            wr32(TXB + n, j * 4u); wr32(TXB + n + 4, sh[j]); wr32(TXB + n + 8, v);
            n += 12; cnt++;
        }
    }
    wr32(TXB, j); wr16(TXB + 4, cnt);
    reply(CMD_WATCH_DIFF, ST_OK, TXB, n);
}

static void cmd_watch_snap(const u8 *p, u32 len)
{
    u32 foff;
    struct watch *w;
    if (len != 2 || p[0] >= DBG_WATCH_SLOTS || !S->w[p[0]].len) { reply(CMD_WATCH_SNAP, ST_BAD_ARGS, 0, 0); return; }
    w = &S->w[p[0]];
    w->flags &= ~WF_ARMED;
    recompute_scan();
    if (!shadow_fill(w, &foff)) { reply_fault(CMD_WATCH_SNAP, foff); return; }
    w->flags &= ~WF_TRIGGERED;
    if (p[1]) { w->flags |= WF_ARMED; }
    recompute_scan();
    reply(CMD_WATCH_SNAP, ST_OK, 0, 0);
}

static void cmd_watch_shadow(const u8 *p, u32 len)
{
    u32 off, n;
    struct watch *w;
    if (len != 7 || p[0] >= DBG_WATCH_SLOTS || !S->w[p[0]].len) { reply(CMD_WATCH_SHADOW, ST_BAD_ARGS, 0, 0); return; }
    w = &S->w[p[0]]; off = rd32(p + 1); n = rd16(p + 5);
    if (off > w->len) { off = w->len; }
    if (n > w->len - off) { n = w->len - off; }
    if (n > DBG_MAX_PAYLOAD) { n = DBG_MAX_PAYLOAD; }
    reply(CMD_WATCH_SHADOW, ST_OK, (const u8 *)SHADOW + w->shoff + off, n);
}

static void cmd_watch_ctl(const u8 *p, u32 len)
{
    if (len != 1 || p[0] > 1) { reply(CMD_WATCH_CTL, ST_BAD_ARGS, 0, 0); return; }
    S->watch_paused = p[0] ? 0u : 1u;
    recompute_scan();
    reply(CMD_WATCH_CTL, ST_OK, 0, 0);
}

static void cmd_halt(void)
{
    if (S->halt_mode || S->svc_ctx != CTX_HOOK) { reply(CMD_HALT, ST_BAD_STATE, 0, 0); return; }
    S->hook_flags |= HF_HALT_REQ;
    reply(CMD_HALT, ST_OK, 0, 0);
}

static void cmd_resume(void)
{
    if (S->halt_mode != HALT_MANUAL && S->halt_mode != HALT_WATCH) { reply(CMD_RESUME, ST_BAD_STATE, 0, 0); return; }
    S->resume_req = 1;
    reply(CMD_RESUME, ST_OK, 0, 0);
}

static void do_reset(void)
{
    u32 n = (u32)(_reset_code_end - _reset_code_begin);
    void (*fn)(void) = (void (*)(void))DBG_RESETCODE_ADDR;
    set_psr(get_psr() & ~(PSR_IE | PSR_FE));
    P->flags |= PF_RESET_REQ;
    P->reset_count++;
    persist_seal();
    if (n > DBG_RESETCODE_MAX) { return; }
    memcpy((void *)DBG_RESETCODE_ADDR, _reset_code_begin, n);
    tx_drain();
    fn();
}

static void cmd_reset(const u8 *p, u32 len)
{
    if (len != 4 || rd32(p) != RESET_MAGIC) { reply(CMD_RESET, ST_BAD_ARGS, 0, 0); return; }
    reply(CMD_RESET, ST_OK, 0, 0);
    do_reset();
}

static void dispatch(u32 cmd, const u8 *p, u32 len)
{
    switch (cmd) {
    case CMD_PING:         cmd_ping(); break;
    case CMD_INFO:         cmd_info(); break;
    case CMD_QUIET:        cmd_quiet(p, len); break;
    case CMD_CONFIG:       cmd_config(p, len); break;
    case CMD_PEEK:         cmd_peek(p, len); break;
    case CMD_POKE:         cmd_poke(p, len); break;
    case CMD_READW:        cmd_readw(p, len); break;
    case CMD_WRITEW:       cmd_writew(p, len); break;
    case CMD_RDLIST:       cmd_rdlist(p, len); break;
    case CMD_MODIFY:       cmd_modify(p, len); break;
    case CMD_CRC32:        cmd_crc32(p, len); break;
    case CMD_CALL:         cmd_call(p, len); break;
    case CMD_REGS:         cmd_regs(); break;
    case CMD_FAULT_GET:    cmd_fault_get(p, len); break;
    case CMD_FAULT_CLEAR:  cmd_fault_clear(p, len); break;
    case CMD_FAULT_CTL:    cmd_fault_ctl(p, len); break;
    case CMD_WATCH_SET:    cmd_watch_set(p, len); break;
    case CMD_WATCH_CLR:    cmd_watch_clr(p, len); break;
    case CMD_WATCH_LIST:   cmd_watch_list(); break;
    case CMD_WATCH_EVENTS: cmd_watch_events(p, len); break;
    case CMD_WATCH_DIFF:   cmd_watch_diff(p, len); break;
    case CMD_WATCH_SNAP:   cmd_watch_snap(p, len); break;
    case CMD_WATCH_SHADOW: cmd_watch_shadow(p, len); break;
    case CMD_WATCH_CTL:    cmd_watch_ctl(p, len); break;
    case CMD_HALT:         cmd_halt(); break;
    case CMD_RESUME:       cmd_resume(); break;
    case CMD_RESET:        cmd_reset(p, len); break;
    default:               reply(cmd, ST_UNKNOWN_CMD, 0, 0); break;
    }
}

/* One frame. Called with LSR.DR set. Every wait is bounded by cfg[CFG_RX_TIMEOUT]; a stalled host
 * costs one timeout, then the radio carries on. Nothing is executed or written before the checksum
 * of the whole frame has been verified. */
static void dbg_frame(void)
{
    u32 b, cmd, lo, hi, len, sum, i;
    b = UART_DATA & 0xFFu;
    for (;;) {                          /* resync: (A5)+ 5A */
        if (b != 0xA5u) { S->st.junk++; return; }
        if (!rx_byte(&b)) { return; }
        if (b == 0x5Au) { break; }
    }
    if (!rx_byte(&cmd) || !rx_byte(&lo) || !rx_byte(&hi)) { return; }
    len = lo | (hi << 8);
    sum = cmd + lo + hi;
    if (len > DBG_MAX_PAYLOAD) {
        for (i = 0; i <= len; i++) { if (!rx_byte(&b)) { return; } }
        S->st.oversize++;
        reply(cmd, ST_BAD_ARGS, 0, 0);
        return;
    }
    for (i = 0; i < len; i++) {
        if (!rx_byte(&b)) { return; }
        RXB[i] = (u8)b;
        sum += b;
    }
    if (!rx_byte(&b)) { return; }
    if ((sum & 0xFFu) != b) { S->st.bad_cksum++; reply(cmd, ST_BAD_CKSUM, 0, 0); return; }
    S->st.frames++;
    S->last_frame_tick = os_tick();
    if (S->cfg[CFG_UART_CLAIM]) { uart_claim(); }
    dispatch(cmd, RXB, len);
}

/* ---------------------------------------------------------------------------- entry points */
static int quiet_now(void)
{
    if (!S->quiet_until) { return 0; }
    if ((s32)(os_tick() - S->quiet_until) < 0) { return 1; }
    S->quiet_until = 0;
    return 0;
}

void dbg_hook_c(u32 task_sp)
{
    if (S->magic != STATE_MAGIC) { return; }
    S->st.hook_slow++;
    S->svc_ctx = CTX_HOOK;
    if (S->hook_flags & HF_LATE_INIT) { late_init(); }
    else if (S->tick_hook_armed && RAM32(T_TICKHOOK_PTR) != (u32)_dbg_tick_tramp) { tick_hook_arm(); }
    if ((UART_LSR & LSR_DR) && !quiet_now()) {
        if (UART_LCR & LCR_DLAB) { S->st.dlab_skips++; }      /* stock is mid baud change */
        else { dbg_frame(); }
    }
    if (S->hook_flags & HF_CRIT_SCAN) { watch_scan(EV_SRC_CRIT, task_sp); }
    if (S->hook_flags & HF_TEST_FAULT) {
        u32 t = S->test_fault_type;
        S->hook_flags &= ~HF_TEST_FAULT;
        tx_drain();
        dbg_test_fault(t);
    }
    if (S->hook_flags & HF_HALT_REQ) {
        S->hook_flags &= ~HF_HALT_REQ;
        halt_record_hook(REC_KIND_HALT, 0, task_sp);
        log_event(EV_SRC_HALT, 0, 0, 0, 0, 0, 0, 0, FREC_CUR->epc, S->hook_ctx[15], task_sp, S->hook_ctx[16]);
        service_loop(HALT_MANUAL, 0);
    }
    S->svc_ctx = CTX_NONE;
}

u32 dbg_tick_c(void)
{
    u32 prev;
    if (S->magic != STATE_MAGIC) { return 0; }
    S->st.tick_calls++;
    if (S->tick_scan_on && !S->watch_paused) {
        if (++S->tick_div_ctr >= S->cfg[CFG_TICK_DIV]) {
            S->tick_div_ctr = 0;
            watch_scan(EV_SRC_TICK, 0);
        }
    }
    uart_guard();
    prev = S->tick_hook_prev;           /* the trampoline tail-calls it with stock's PSR and stack */
    return (prev && prev != (u32)_dbg_tick_tramp && is_code(prev)) ? prev : 0u;
}

void dbg_fault_c(void)
{
    struct fscratch *f = &S->fs;
    struct frec *r;
    u32 i;
    if (S->magic != STATE_MAGIC || S->cfg[CFG_RX_TIMEOUT] < 1000u) {   /* state clobbered: keep the link usable */
        S->cfg[CFG_RX_TIMEOUT] = 400000u;
        S->cfg[CFG_FAULT_SVC] = 1u;
        S->magic = STATE_MAGIC;
    }
    S->in_call = 0;                 /* a callee that faulted here never returned to clear it */
    r = rec_begin(REC_KIND_FAULT, (f->raw_psr >> 16) & 0xFFu);
    for (i = 0; i < 16; i++) { r->r[i] = f->raw[i]; }
    r->epc = f->raw_epc; r->epsr = f->raw_epsr; r->psr = f->raw_psr; r->sp = f->raw[14];
    r->flags |= RF_R13_INVALID;
    if (r->epc >= (u32)__blob_start && r->epc < (u32)__blob_end) { r->flags |= RF_IN_DEBUGGER; }
    if (((r->epsr >> 16) & 0xFFu) >= 32u) { r->flags |= RF_IN_ISR; }
    rec_isr_frame(r);
    rec_task_info(r);
    rec_stack(r, r->sp);
    rec_finish(r);
    log_event(EV_SRC_FAULT, r->vec, r->flags, r->epc, 0, 0, 0, 0, r->epc, r->r[15], r->sp, r->epsr);
    if (S->cfg[CFG_FAULT_SVC]) { service_loop(HALT_FAULT, r->vec); }
    for (;;) { }
}

void dbg_fault_nested_c(void)
{
    struct frec *r = FREC_CUR;
    if (frec_valid(r)) {
        r->flags |= RF_NESTED;
        r->nest_count = S->fs.nest_count; r->nest_epc = S->fs.nest_epc; r->nest_psr = S->fs.nest_psr;
        frec_seal(r);
    }
    if (S->magic == STATE_MAGIC && S->cfg[CFG_FAULT_SVC]) { service_loop(HALT_FAULT, 0xFF); }
    for (;;) { }
}

void dbg_boot_c(void)
{
    u32 a, c, n, wdt = 0, cold = 0;

    /* stock .032 never touches the watchdog: if it runs now, our own reset left it armed (32 s load) */
    if (REG32(T_WDT_BASE + 0x10) & 1u) {
        REG32(T_WDT_BASE + 0x00) = 0x5ADA7200u;
        REG32(T_WDT_BASE + 0x10) = 0;
        REG32(T_WDT_BASE + 0x00) = 0;
        wdt = 1;
    }

    if (!persist_valid()) {             /* cold power-up: RAM holds noise */
        cold = 1;
        zero32((u32 *)P, 16);
        P->magic = PERSIST_MAGIC; P->version = DBG_PROTO_VERSION;
        FREC_CUR->magic = 0; FREC_PREV->magic = 0;
        zero32((u32 *)DBG_EVENTS_ADDR, DBG_EVENTS_N * DBG_EVENT_SIZE / 4u);
    } else {
        P->boot_count++;
        if (P->flags & PF_RESET_REQ) { P->flags &= ~PF_RESET_REQ; P->last_reset_boot = P->boot_count; }
    }
    if (wdt) { P->wdt_fixups++; }
    if (frec_valid(FREC_CUR)) { memcpy(FREC_PREV, FREC_CUR, sizeof(struct frec)); }
    FREC_CUR->magic = 0;
    persist_seal();

    zero32((u32 *)S, sizeof(struct dbg_state) / 4u);
    S->boot = P->boot_count;
    S->cold = cold;
    S->wdt_fixed = wdt;
    S->cfg[CFG_RX_TIMEOUT] = 400000u;   /* LSR polls: tens of ms, covers USB-serial gaps */
    S->cfg[CFG_TICK_BUDGET] = 1024u;
    S->cfg[CFG_CRIT_BUDGET] = 64u;
    S->cfg[CFG_TICK_DIV] = 1u;
    S->cfg[CFG_FAULT_SVC] = 1u;
    S->cfg[CFG_UART_CLAIM] = 1u;
    S->cfg[CFG_CLAIM_IDLE] = 6000u;     /* ~60 s at the 100 Hz OS tick */

    fill32(DBG_CANARY_ADDR, DBG_CANARY_END, DBG_CANARY_WORD);
    fill32(DBG_SPARE_ADDR, DBG_SPARE_END, DBG_CANARY_WORD);
    fill32(DBG_SVCSTK_BASE, DBG_SVCSTK_TOP, DBG_STACK_FILL);
    fill32(DBG_FLTSTK_BASE, DBG_FLTSTK_TOP, DBG_STACK_FILL);

    /* blob self-check: CRC-32 over the blob with the build-id word taken as 0 */
    c = 0xFFFFFFFFu;
    n = (u32)(__blob_end - __blob_start);
    for (a = 0; a < n; a++) {
        u32 addr = (u32)__blob_start + a;
        u32 v = (addr >= (u32)&dbg_build_id && addr < (u32)&dbg_build_id + 4u) ? 0u : __blob_start[a];
        c = crc_byte(c, v);
    }
    S->blob_ok = (~c == dbg_build_id);

    vectors_install();
    log_event(EV_SRC_BOOT, 0, wdt | (S->blob_ok << 1) | (cold << 2), P->boot_count, P->reset_count, 0, 0, 0, 0, 0, 0, 0);
    S->hook_flags = HF_LATE_INIT;
    S->magic = STATE_MAGIC;             /* last: the hook slow path is live from here */
}
