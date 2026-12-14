#!/usr/bin/env python3
"""dbg2.py -- host client for the DM-32UV stock .032 debuglink v2 (dbg2).

Talks to the radio's UART0 (Digirig / USB-serial, 115200 8N1) or to QEMU (socket://host:port).
Every reply is checksum-verified; idempotent requests are retried.

  python3 dbg2.py info
  python3 dbg2.py peek 0x42238 64
  python3 dbg2.py readw 0x42408 1 -w 4
  python3 dbg2.py rdlist --preset os
  python3 dbg2.py regs
  python3 dbg2.py fault            # newest record (fault / watch trigger / halt) + backtrace
  python3 dbg2.py fault prev       # the record from before the last reset
  python3 dbg2.py watch set 0 0x3a298 0x80 --crit --mode freeze
  python3 dbg2.py watch events --follow
  python3 dbg2.py watch diff 0
  python3 dbg2.py report -o radio_state.json

Options: --port (or $DBG2_PORT), --fw <stock or patched image> for call-site validated backtraces
(default: $DBG2_FW, else the newest image in ../out/), --manifest (default ../build/dbg2_manifest.json).
Note: a Digirig keys PTT on RTS; the port is opened with RTS and DTR held low.
"""
import argparse, glob, json, os, struct, sys, time, zlib

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_PORT = os.environ.get("DBG2_PORT", "/dev/cu.usbserial-83420")

# ---- protocol (mirrors src/dbg2_layout.h) -------------------------------------------------------
CMD = dict(PING=0x01, INFO=0x02, QUIET=0x03, CONFIG=0x04, PEEK=0x10, POKE=0x11, READW=0x12, WRITEW=0x13,
           RDLIST=0x14, MODIFY=0x15, CRC32=0x16, CALL=0x17, REGS=0x20, FAULT_GET=0x30, FAULT_CLEAR=0x31,
           FAULT_CTL=0x32, WATCH_SET=0x40, WATCH_CLR=0x41, WATCH_LIST=0x42, WATCH_EVENTS=0x43, WATCH_DIFF=0x44,
           WATCH_SNAP=0x45, WATCH_SHADOW=0x46, WATCH_CTL=0x47, HALT=0x50, RESUME=0x51, RESET=0x5E)
NO_RETRY = {CMD["RESET"], CMD["FAULT_CTL"], CMD["HALT"], CMD["RESUME"], CMD["QUIET"], CMD["CALL"]}
ST = {0: "OK", 1: "UNKNOWN_CMD", 2: "BAD_ARGS", 3: "BAD_CKSUM", 4: "MEM_FAULT", 5: "BAD_STATE", 6: "DENIED", 8: "NO_DATA"}
MAX_PAYLOAD = 512
WF = dict(TICK=0x1, CRIT=0x2, LOG=0x0, ONESHOT=0x4, FREEZE=0x8, FORCE=0x10, ARMED=0x100, TRIGGERED=0x200)
CFG_KEYS = {"rx_timeout": 0, "tick_budget": 1, "crit_budget": 2, "tick_div": 3, "fault_svc": 4, "uart_claim": 5,
            "claim_idle": 6}
RESET_MAGIC, TEST_MAGIC = 0x21544252, 0x54534554
EV_SRC = {1: "tick", 2: "crit", 3: "FAULT", 4: "halt", 5: "boot"}
REC_KIND = {1: "CPU fault", 2: "watch trigger (freeze)", 3: "manual halt"}
RF = [(0x1, "r13-not-recoverable"), (0x2, "stack"), (0x4, "IN-ISR"), (0x8, "isr-frame"), (0x10, "IN-DEBUGGER"),
      (0x20, "NESTED"), (0x40, "tcb"), (0x80, "STACK-OVERFLOW"), (0x100, "STACK-LOW")]
INFO_FLAGS = ["blob_ok", "fault_capture", "tick_hook", "watch_paused", "halted", "prev_record", "cur_record",
              "canary_ok", "quiet", "in_fault", "wdt_fixed", "uart_claimed", "late_init"]
HALT_MODE = {0: "running", 1: "halted (manual)", 2: "halted (watch)", 3: "halted (fault)"}
SVC_CTX = {0: "none", 1: "hook", 2: "halt", 3: "fault"}
VEC = {1: "misaligned access", 2: "access error", 3: "divide by zero", 4: "illegal instruction",
       5: "privilege violation", 6: "trace", 7: "breakpoint", 8: "unrecoverable (exception with EE=0)",
       16: "trap #0", 17: "trap #1", 18: "trap #2", 19: "trap #3", 0xFF: "nested fault"}
CR_NAMES = {0: "PSR", 1: "VBR", 2: "EPSR", 4: "EPC", 13: "CPUID", 18: "CCR", 19: "CAPR", 20: "PACR", 21: "PRSR",
            24: "cr24", 31: "cr31"}

# stock .032 addresses (see writeups/ and the patcher's dependency list)
T = dict(OSTCBCurPtr=0x42238, OSTickCtr=0x42408, OSIntNestingCtr=0x42410, OSIdleTaskCtr=0x4224c,
         OS_AppTimeTickHookPtr=0x423ec, ISR_saved_sp=0x18000bcc)
NAMED = {
    0x0300c000: "_start", 0x0002e0ec: "main", 0x0001018c: "CPU_SR_Save", 0x0001019c: "CPU_SR_Restore",
    0x0001023c: "CPU_IntDisMeasStart", 0x0001064c: "CPU_IntHandler", 0x00010854: "OSTimeTickHook",
    0x0306c12c: "OSTimeGet", 0x0306b4a0: "OSTmr_dispatch_callback",
}
PRESETS = {
    "os": [(T["OSTCBCurPtr"], 4), (T["OSTickCtr"], 4), (T["OSIntNestingCtr"], 1), (T["OSIdleTaskCtr"], 4),
           (T["OS_AppTimeTickHookPtr"], 4), (T["ISR_saved_sp"], 4)],
    "uart0": [(0x14030000 + o, 4) for o in (0x04, 0x08, 0x0c, 0x10, 0x14, 0x18, 0x7c)],
    "wdt": [(0x14010000 + o, 4) for o in (0x00, 0x04, 0x08, 0x0c, 0x10)],
    "dbg": [(0x50000 + 4 * i, 4) for i in range(8)],
}
# OS_TCB, standard uC/OS-III v3 layout (verified live on .032: idle task NamePtr -> "uC/OS-III Idle Task")
TCB_STKPTR, TCB_STKLIMIT, TCB_NAME, TCB_STKBASE, TCB_ENTRY, TCB_PRIO, TCB_STKSIZE = 0x00, 0x08, 0x20, 0x24, 0x28, 0x37, 0x38


class DbgError(Exception):
    pass


class StatusError(DbgError):
    def __init__(self, cmd, status, payload=b""):
        self.cmd, self.status, self.payload = cmd, status, payload
        super().__init__("cmd 0x%02x -> %s" % (cmd, ST.get(status, "status %d" % status)))


class MemFault(StatusError):
    def __init__(self, cmd, payload):
        super().__init__(cmd, 4, payload)
        self.epc, self.vec, self.off = struct.unpack_from("<IBH", payload) if len(payload) >= 7 else (0, 0, 0)

    def __str__(self):
        return "memory fault (vector %d %s) at offset 0x%x" % (self.vec, VEC.get(self.vec, ""), self.off)


def u32s(b, n=None):
    n = len(b) // 4 if n is None else n
    return list(struct.unpack_from("<%dI" % n, b))


# ---- transport ---------------------------------------------------------------------------------
class Link:
    def __init__(self, url=DEFAULT_PORT, baud=115200, timeout=1.5, retries=4, trace=False):
        import serial
        self.timeout, self.retries, self.trace = timeout, retries, trace
        if "://" in url:
            self.s = serial.serial_for_url(url, baudrate=baud, timeout=0.02)
        else:
            self.s = serial.Serial()
            self.s.port, self.s.baudrate, self.s.timeout = url, baud, 0.02
            self.s.rtscts = self.s.dsrdtr = False
            self.s.rts = False              # Digirig: RTS = PTT. Applied at open.
            self.s.dtr = False
            self.s.open()
            time.sleep(0.25)
        self.stats = {"tx": 0, "retries": 0, "bad_cksum": 0, "timeouts": 0}

    def close(self):
        self.s.close()

    def _drain(self):
        try:
            self.s.reset_input_buffer()
        except Exception:
            pass
        t0 = time.time()
        while time.time() - t0 < 0.05:
            if not self.s.read(4096):
                break

    def _read_frame(self, cmd, timeout):
        buf, t0 = b"", time.time()
        while time.time() - t0 < timeout:
            chunk = self.s.read(max(1, getattr(self.s, "in_waiting", 0) or 1))
            if chunk:
                buf += chunk
            while True:
                i = buf.find(b"\x5a\xa5")
                if i < 0:
                    buf = buf[-1:]
                    break
                if len(buf) < i + 6:
                    break
                n = buf[i + 4] | (buf[i + 5] << 8)
                if n > MAX_PAYLOAD:
                    buf = buf[i + 2:]
                    continue
                if len(buf) < i + 7 + n:
                    break
                fr = buf[i:i + 7 + n]
                if (sum(fr[2:6 + n]) & 0xFF) != fr[6 + n]:
                    self.stats["bad_cksum"] += 1
                    buf = buf[i + 2:]
                    return "cksum", None, None
                if fr[2] != cmd:            # stale reply to an earlier request: skip it
                    buf = buf[i + 7 + n:]
                    continue
                return "ok", fr[3], bytes(fr[6:6 + n])
        return "timeout", None, None

    def xfer_resync(self, cmd, payload=b""):
        """Send one bounded command after a paced, protocol-valid sync train."""
        if len(payload)>MAX_PAYLOAD:raise DbgError("payload too large")
        self._drain()
        # Once an idle-hook payload owns the idle loop, service may happen
        # only on the 100 Hz tick.  A bulk sync train overruns the UART FIFO
        # before that tick. Pace the entire frame, including its payload.
        for _ in range(64):
            self.s.write(b"\xa5")
            self.s.flush()
            time.sleep(.003)
        body=bytes([cmd,len(payload)&255,len(payload)>>8])+payload
        frame=b"\x5a"+body+bytes([sum(body)&255])
        for value in frame:
            self.s.write(bytes([value]));self.s.flush();time.sleep(.003)
        self.s.flush()
        result,status,reply=self._read_frame(cmd,self.timeout)
        if result!="ok":raise DbgError("no valid resynchronized reply to 0x%02x"%cmd)
        return status,reply

    def wake(self):
        """Claim an idle stock UART using its documented resynchronizer."""
        try:status,payload=self.xfer_resync(CMD["PING"])
        except DbgError:return False
        return status==0 and payload==b"UCOS-DBG1"

    def xfer(self, cmd, payload=b"", timeout=None, retry=None):
        if len(payload) > MAX_PAYLOAD:
            raise DbgError("payload too large (%d > %d)" % (len(payload), MAX_PAYLOAD))
        body = bytes([cmd, len(payload) & 0xFF, len(payload) >> 8]) + bytes(payload)
        # The monitor accepts (A5)+5A. A short sync train survives stock UART IRQ races.
        frame = b"\xa5" * 4 + b"\x5a" + body + bytes([sum(body) & 0xFF])
        tries = 1 if (retry is False or (retry is None and cmd in NO_RETRY)) else self.retries
        for attempt in range(tries):
            if attempt:
                self.stats["retries"] += 1
            self._drain()
            self.s.write(frame)
            self.s.flush()
            self.stats["tx"] += 1
            if self.trace:
                sys.stderr.write("> %s\n" % frame.hex(" "))
            res, st, pl = self._read_frame(cmd, timeout or self.timeout)
            if self.trace:
                sys.stderr.write("< %s st=%s %s\n" % (res, st, pl.hex(" ") if pl else ""))
            if res == "ok":
                if st == 3 and attempt + 1 < tries:     # radio saw a corrupted request
                    continue
                return st, pl
            if res == "timeout":
                self.stats["timeouts"] += 1
        raise DbgError("no valid reply to cmd 0x%02x after %d attempt(s)" % (cmd, tries))


class Dbg:
    """One method per debuglink command. Raises StatusError / MemFault on a non-OK status."""

    def __init__(self, link, chunk=240):
        self.l, self.chunk = link, chunk

    def _ok(self, cmd, payload=b"", ok=(0,), **kw):
        st, pl = self.l.xfer(cmd, payload, **kw)
        if st == 4:
            raise MemFault(cmd, pl)
        if st not in ok:
            raise StatusError(cmd, st, pl)
        return st, pl

    def ping(self):
        return self._ok(CMD["PING"])[1]

    def info(self):
        return decode_info(self._ok(CMD["INFO"])[1])

    def quiet(self, ticks):
        self._ok(CMD["QUIET"], struct.pack("<I", ticks))

    def config(self, key, value=None):
        p = bytes([key]) + (struct.pack("<I", value) if value is not None else b"")
        return struct.unpack("<II", self._ok(CMD["CONFIG"], p)[1])

    def peek(self, addr, n):
        out = b""
        while n > 0:
            k = min(n, self.chunk)
            try:
                out += self._ok(CMD["PEEK"], struct.pack("<IH", addr, k))[1]
            except MemFault as e:
                e.off += len(out)
                raise
            addr, n = addr + k, n - k
        return out

    def poke(self, addr, data):
        data = bytes(data)
        for o in range(0, len(data), self.chunk):
            self._ok(CMD["POKE"], struct.pack("<I", addr + o) + data[o:o + self.chunk])

    def readw(self, addr, count, width=4):
        fmt = {1: "B", 2: "H", 4: "I"}[width]
        out, per = [], min(self.chunk, MAX_PAYLOAD) // width
        while count > 0:
            k = min(count, per)
            pl = self._ok(CMD["READW"], struct.pack("<IHB", addr, k, width))[1]
            out += list(struct.unpack("<%d%s" % (k, fmt), pl))
            addr, count = addr + k * width, count - k
        return out

    def writew(self, addr, values, width=4):
        fmt = {1: "B", 2: "H", 4: "I"}[width]
        per = (self.chunk - 5) // width
        for i in range(0, len(values), per):
            part = values[i:i + per]
            self._ok(CMD["WRITEW"], bytes([width]) + struct.pack("<I", addr + i * width) +
                     struct.pack("<%d%s" % (len(part), fmt), *part))

    def rdlist(self, items):
        out = []
        for i in range(0, len(items), 51):
            part = items[i:i + 51]
            pl = self._ok(CMD["RDLIST"], b"".join(struct.pack("<IB", a, w) for a, w in part))[1]
            out += [struct.unpack_from("<IBBI", pl, 10 * j) for j in range(len(part))]
        return out          # (addr, width, fault_vec (0 ok, 0xfe bad width), value)

    def modify(self, addr, clr, set_, width=4):
        return struct.unpack("<II", self._ok(CMD["MODIFY"], bytes([width]) + struct.pack("<III", addr, clr, set_))[1])

    def crc32(self, addr, n):
        return struct.unpack("<II", self._ok(CMD["CRC32"], struct.pack("<II", addr, n), timeout=max(2.0, n / 50000))[1])

    def call(self, target, args=(), timeout=3.0):
        """call code at `target` with up to 4 u32 args (r0..r3); returns its r0. Not retried (side effects)."""
        args = list(args)
        if len(args) > 4:
            raise DbgError("call takes at most 4 register args")
        payload = struct.pack("<I", target) + bytes([len(args)]) + b"".join(struct.pack("<I", a & 0xFFFFFFFF) for a in args)
        return struct.unpack("<I", self._ok(CMD["CALL"], payload, timeout=timeout)[1])[0]

    def regs(self):
        return decode_regs(self._ok(CMD["REGS"])[1])

    def fault_get(self, which=0):
        st, pl = self._ok(CMD["FAULT_GET"], struct.pack("<BHH", which, 0, 512), ok=(0, 8))
        return pl if st == 0 else None

    def fault_clear(self, which):
        self._ok(CMD["FAULT_CLEAR"], bytes([which]))

    def fault_ctl(self, op, test_type=None):
        p = bytes([op]) if test_type is None else bytes([2]) + struct.pack("<I", TEST_MAGIC) + bytes([test_type])
        pl = self._ok(CMD["FAULT_CTL"], p)[1]
        return struct.unpack("<IB", pl)

    def watch_set(self, slot, addr, length, flags):
        pl = self._ok(CMD["WATCH_SET"], struct.pack("<BHII", slot, flags, addr, length))[1]
        return struct.unpack("<BII", pl)

    def watch_clr(self, slot):
        self._ok(CMD["WATCH_CLR"], bytes([slot]))

    def watch_list(self):
        pl = self._ok(CMD["WATCH_LIST"])[1]
        keys = ("addr", "len", "flags", "shoff", "cursor", "hits", "last_tick", "last_seq")
        return [dict(zip(keys, struct.unpack_from("<8I", pl, 32 * i)), slot=i) for i in range(len(pl) // 32)]

    def watch_events(self, from_seq, maxn=7):
        pl = self._ok(CMD["WATCH_EVENTS"], struct.pack("<IB", from_seq, maxn))[1]
        cnt, nxt = struct.unpack_from("<BI", pl)
        return [decode_event(pl[5 + 64 * i: 69 + 64 * i]) for i in range(cnt)], nxt

    def events_all(self, from_seq=0):
        out = []
        while True:
            evs, nxt = self.watch_events(from_seq)
            out += evs
            if len(evs) < 7:            # the radio stops early only when it reached the newest event
                return out, nxt
            from_seq = nxt

    def watch_diff(self, slot):
        j, out = 0, []
        while True:
            pl = self._ok(CMD["WATCH_DIFF"], struct.pack("<BIH", slot, j, 42))[1]
            j, cnt = struct.unpack_from("<IH", pl)
            out += [struct.unpack_from("<III", pl, 6 + 12 * i) for i in range(cnt)]
            if cnt < 42:                # a full page means there may be more after index j
                return out

    def watch_snap(self, slot, rearm=True):
        self._ok(CMD["WATCH_SNAP"], bytes([slot, 1 if rearm else 0]))

    def watch_shadow(self, slot, length):
        out = b""
        while len(out) < length:
            k = min(self.chunk, length - len(out))
            pl = self._ok(CMD["WATCH_SHADOW"], struct.pack("<BIH", slot, len(out), k))[1]
            if not pl:
                break
            out += pl
        return out

    def watch_ctl(self, enable):
        self._ok(CMD["WATCH_CTL"], bytes([1 if enable else 0]))

    def halt(self):
        self._ok(CMD["HALT"])

    def resume(self):
        self._ok(CMD["RESUME"])

    def reset(self):
        self._ok(CMD["RESET"], struct.pack("<I", RESET_MAGIC), retry=False)

    def cstring(self, addr, maxlen=32):
        try:
            b = self.peek(addr, maxlen)
        except DbgError:
            return None
        s = b.split(b"\0")[0]
        return s.decode("latin-1") if s and all(32 <= c < 127 for c in s) else None


# ---- decoders ----------------------------------------------------------------------------------
INFO_FIELDS = ["magic", "ver_size", "build_id", "flags", "boot_count", "reset_count", "wdt_fixups", "cold", "halt",
               "fault_seq", "ev_seq", "events_n", "os_tick", "tcb_cur", "vec_mask", "svc_stack_used", "flt_stack_used",
               "canary_bad", "frames", "bad_cksum", "rx_timeouts", "junk", "probe_faults", "hook_slow", "tick_calls",
               "events", "halts", "nest_count", "persist_addr", "frec_cur_addr", "frec_prev_addr", "events_addr",
               "state_addr", "shadow_addr", "shadow_size", "blob_start", "blob_end", "tramp", "fault_entry",
               "max_payload", "cfg_rx_timeout", "cfg_tick_budget", "cfg_crit_budget", "cfg_tick_div", "cfg_fault_svc",
               "geometry", "tickhook_ptr", "scans", "quiet_until", "last_reset_boot", "uart", "claim_reasserts",
               "last_frame_tick", "tickhook_rearms", "cfg_uart_claim", "cfg_claim_idle", "dlab_skips"]


def decode_info(b):
    if len(b) < 8 or b[:4] != b"DBG2":
        raise DbgError("INFO: not a dbg2 reply: %s" % b[:16].hex())
    w = u32s(b)
    d = dict(zip(INFO_FIELDS, w))
    d["version"], d["size"] = d["ver_size"] & 0xFFFF, d["ver_size"] >> 16
    d["flag_names"] = [n for i, n in enumerate(INFO_FLAGS) if d["flags"] >> i & 1]
    d["halt_mode"], d["halt_reason"], d["svc_ctx"] = d["halt"] & 0xFF, (d["halt"] >> 8) & 0xFF, d["halt"] >> 16
    if "uart" in d:
        u = d["uart"]
        d["uart_claimed"], d["uart_ier_saved"], d["uart_ier"], d["uart_lcr"] = u & 0xFF, (u >> 8) & 0xFF, (u >> 16) & 0xFF, u >> 24
    return d


def decode_regs(b):
    svc, n = b[0], b[1]
    crs, o = [], 2
    for _ in range(n):
        idx, vec, val = struct.unpack_from("<BBI", b, o)
        crs.append((idx, vec, val))
        o += 6
    ctx = u32s(b[o:o + 68])
    o += 68
    osw = [struct.unpack_from("<II", b, o + 8 * i) for i in range((len(b) - o) // 8)]
    return {"svc_ctx": svc, "cr": crs, "hook_ctx": ctx, "os": osw}


REC_FIELDS = ["magic", "size", "seq", "boot", "kind", "vec", "flags", "tick"]


def decode_record(b):
    w = u32s(b, 128)
    r = dict(zip(REC_FIELDS, w[:8]))
    r["r"] = w[8:24]
    r["epc"], r["epsr"], r["psr"], r["sp"] = w[24:28]
    r["tcb"], r["int_nest"], r["isr_sp"], r["nstack"] = w[28:32]
    r["stack_base"], r["nest_count"], r["nest_epc"], r["nest_psr"] = w[32:36]
    r["tcbw"], r["isr_frame"] = w[36:52], w[52:69]
    r["stack"] = w[69:69 + min(r["nstack"], 58)]
    r["crc"], r["crc_ok"] = w[127], (zlib.crc32(b[:508]) & 0xFFFFFFFF) == w[127]
    return r


EV_FIELDS = ["seq", "boot", "tick", "_b", "addr", "oldv", "newv", "aux", "tcb", "pc", "lr", "sp", "psr", "x0", "x1", "check"]


def decode_event(b):
    w = u32s(b, 16)
    e = dict(zip(EV_FIELDS, w))
    e["src"], e["slot"], e["flags"], e["nchg"] = b[12], b[13], b[14], b[15]
    s = sum(x ^ (x >> 16) for x in w[:15]) & 0xFFFF
    e["check_ok"] = w[15] == (0x56450000 | s)
    del e["_b"]
    return e


# ---- firmware image + backtrace ----------------------------------------------------------------
def is_code(v):
    return not v & 1 and (0x10000 <= v < 0x2f02c or 0x0300c000 <= v < 0x030e8000)


class Image:
    def __init__(self, path):
        d = open(path, "rb").read()
        if len(d) == 0x100000:
            self.flash = d
        elif len(d) == 0xdc000:
            self.flash = b"\xff" * 0xc000 + d + b"\xff" * (0x100000 - 0xe8000)
        else:
            raise DbgError("%s: neither a full dump nor an app region image" % path)
        self.path = path

    def read(self, addr, n):
        if 0x03000000 <= addr and addr + n <= 0x03100000:
            o = addr - 0x03000000
        elif 0x10000 <= addr and addr + n <= 0x2f02c:
            o = 0xc07d8 + addr - 0x10000
        else:
            return None
        return self.flash[o:o + n]

    def hw(self, addr):
        b = self.read(addr, 2)
        return None if b is None else struct.unpack("<H", b)[0]

    def call_before(self, ret):
        """the call instruction that a return address `ret` comes back from, or None"""
        if not is_code(ret):
            return None
        h, l = self.hw(ret - 4), self.hw(ret - 2)
        if h is not None and l is not None and (h & 0xFC00) == 0xE000:
            off = ((h << 16) | l) & 0x3FFFFFF
            if off & 0x2000000:
                off -= 0x4000000
            return ("bsr", ret - 4, (ret - 4 + (off << 1)) & 0xFFFFFFFF)
        if l is not None and (l & 0xFFC3) == 0x7BC1:
            return ("jsr", ret - 2, "r%d" % ((l >> 2) & 0xF))
        return None

    def func_start(self, addr, limit=0x2000):
        """nearest preceding `push` (16-bit 0x14c0-0x14df or 32-bit 0xebe0....): a heuristic"""
        a = addr & ~1
        for k in range(2, limit, 2):
            h = self.hw(a - k)
            if h is None:
                return None
            if 0x14C0 <= h <= 0x14DF or h == 0xEBE0:
                return a - k
        return None


class Symbols:
    def __init__(self, image=None, manifest=None):
        self.img, self.blob = image, []
        self.blob_range = (0x030e1080, 0x030e8000)
        if manifest and os.path.exists(manifest):
            m = json.load(open(manifest))
            self.blob = sorted((int(v, 16), n) for n, v in m.get("code_symbols", m.get("symbols", {})).items())
            self.blob_range = (int(m["base"], 16), int(m["end"], 16))
            self.build_id = m.get("build_id")
        else:
            self.build_id = None

    def name(self, a):
        if a in NAMED:
            return NAMED[a]
        if self.blob_range[0] <= a < self.blob_range[1]:
            best = None
            for v, n in self.blob:
                if v <= a:
                    best = (v, n)
            return "dbg2:%s+0x%x" % (best[1], a - best[0]) if best else "dbg2:0x%x" % a
        if self.img and is_code(a):
            f = self.img.func_start(a)
            if f is not None:
                return "%s+0x%x" % (NAMED.get(f, "fn~%x" % f), a - f)
        if 0x10000 <= a < 0x2f02c:
            return "iram"
        if 0x0300c000 <= a < 0x030e8000:
            return "xip"
        if 0x2f02c <= a < 0x58000 or 0x18000000 <= a < 0x18008000:
            return "ram"
        return ""

    def fmt(self, a):
        n = self.name(a)
        return "0x%08x%s" % (a, " <%s>" % n if n else "")


def backtrace(rec, syms):
    """frames from a record: pc, lr, then validated return addresses found on the captured stack"""
    img = syms.img
    frames = [{"where": "pc", "addr": rec["epc"]}]
    lr = rec["r"][15]
    cands = [("lr", lr)] + [("sp+0x%03x" % (4 * i), v) for i, v in enumerate(rec["stack"])]
    for where, v in cands:
        if not is_code(v) and not (syms.blob_range[0] <= v < syms.blob_range[1] and not v & 1):
            continue
        call = img.call_before(v) if img else None
        if img and not call and not (syms.blob_range[0] <= v < syms.blob_range[1]):
            continue
        frames.append({"where": where, "addr": v, "call": call})
    # chain check: the bsr in frame k+1 should target the function that contains frame k
    if img:
        for k in range(len(frames) - 1):
            c = frames[k + 1].get("call")
            if c and c[0] == "bsr":
                frames[k + 1]["chain"] = img.func_start(frames[k]["addr"] + 2) == c[2]
        if len(frames) > 1 and frames[1]["where"] == "lr":
            f0 = img.func_start(rec["epc"] + 2)
            if f0 is not None and f0 == img.func_start(lr + 2):
                frames[1]["stale"] = True       # lr already pushed: it points back into the current function
    return frames


# ---- presentation ------------------------------------------------------------------------------
def hexdump(addr, b):
    for i in range(0, len(b), 16):
        row = b[i:i + 16]
        print("  %08x: %-47s |%s|" % (addr + i, row.hex(" "), "".join(chr(c) if 32 <= c < 127 else "." for c in row)))


def print_info(d, syms=None):
    print("dbg2 v%d  build %08x  flags: %s" % (d["version"], d["build_id"], " ".join(d["flag_names"])))
    if syms and syms.build_id and int(syms.build_id, 16) != d["build_id"]:
        print("  WARNING: radio build %08x != local manifest %s (symbols may be wrong)" % (d["build_id"], syms.build_id))
    if "blob_ok" not in d["flag_names"]:
        print("  WARNING: blob self-check FAILED (flash content differs from the build)")
    if "canary_ok" not in d["flag_names"]:
        print("  WARNING: %d canary words in the debuglink RAM changed: something else writes 0x50000..0x57fff" % d["canary_bad"])
    print("  boot %d (cold=%d)  resets %d (last at boot %d)  wdt fixups %d" % (
        d["boot_count"], d["cold"], d["reset_count"], d["last_reset_boot"], d["wdt_fixups"]))
    print("  state: %s  svc ctx %s  os tick %d  OSTCBCurPtr 0x%08x" % (
        HALT_MODE.get(d["halt_mode"], d["halt_mode"]), SVC_CTX.get(d["svc_ctx"], d["svc_ctx"]), d["os_tick"], d["tcb_cur"]))
    print("  records: fault_seq %d   events: ev_seq %d (ring %d)   nested faults %d" % (
        d["fault_seq"], d["ev_seq"], d["events_n"], d["nest_count"]))
    print("  fault vectors redirected 0x%08x   tick hook ptr 0x%08x" % (d["vec_mask"], d["tickhook_ptr"]))
    print("  stacks used: service %d/2048  fault %d/2048" % (d["svc_stack_used"], d["flt_stack_used"]))
    print("  link: frames %d  bad cksum %d  rx timeouts %d  junk %d  probe faults %d" % (
        d["frames"], d["bad_cksum"], d["rx_timeouts"], d["junk"], d["probe_faults"]))
    print("  hook slow %d  tick calls %d  scans %d  events %d  halts %d" % (
        d["hook_slow"], d["tick_calls"], d["scans"], d["events"], d["halts"]))
    print("  config: rx_timeout %d  tick_budget %d  crit_budget %d  tick_div %d  fault_svc %d" % (
        d["cfg_rx_timeout"], d["cfg_tick_budget"], d["cfg_crit_budget"], d["cfg_tick_div"], d["cfg_fault_svc"]))
    print("  blob 0x%08x..0x%08x  tramp 0x%08x  fault entry 0x%08x" % (d["blob_start"], d["blob_end"], d["tramp"], d["fault_entry"]))
    if "uart" in d:
        print("  UART0: %s  IER 0x%02x (stock wants 0x%02x)  LCR 0x%02x  re-masked %d  claim %s, release after %d idle ticks" % (
            "CLAIMED by the debuglink (stock CPS RX IRQ masked)" if d["uart_claimed"] else "shared with stock CPS",
            d["uart_ier"], d["uart_ier_saved"], d["uart_lcr"], d["claim_reasserts"],
            "on" if d["cfg_uart_claim"] else "off", d["cfg_claim_idle"]))


def task_desc(dbg, tcbw, tcb):
    if not tcb:
        return "-"
    s = "TCB 0x%08x" % tcb
    if tcbw:
        name = dbg.cstring(tcbw[TCB_NAME // 4], 40) if dbg else None
        base, words = tcbw[TCB_STKBASE // 4], tcbw[TCB_STKSIZE // 4]
        prio = (tcbw[TCB_PRIO // 4] >> 24) & 0xFF
        if name:
            s += ' "%s"' % name
        s += "  prio %d  stack 0x%08x..0x%08x (%d words, limit 0x%08x)  entry 0x%08x" % (
            prio, base, base + 4 * words, words, tcbw[TCB_STKLIMIT // 4], tcbw[TCB_ENTRY // 4])
    return s


def stack_check(rec):
    """(message, severity) for the record's SP against the current task's stack, or None"""
    if not rec["flags"] & 0x40:
        return None
    t = rec["tcbw"]
    base, words, lim, sp = t[TCB_STKBASE // 4], t[TCB_STKSIZE // 4], t[TCB_STKLIMIT // 4], rec["sp"]
    if not is_ram(base) or not words or 0x57000 <= sp < 0x58000:
        return None
    top = base + 4 * words
    if sp < base:
        return ("STACK OVERFLOW: sp 0x%08x is %d B below the task stack base 0x%08x" % (sp, base - sp, base), 2)
    if sp >= top:
        return ("sp 0x%08x is outside the current task's stack 0x%08x..0x%08x (ISR or switched stack)" % (sp, base, top), 1)
    if lim and sp < lim:
        return ("STACK LOW: sp is below the task's StkLimit 0x%08x (%d B headroom)" % (lim, sp - base), 1)
    return ("stack headroom %d B of %d" % (sp - base, 4 * words), 0)


def print_record(rec, syms, dbg=None):
    flags = [n for bit, n in RF if rec["flags"] & bit]
    kind = REC_KIND.get(rec["kind"], "kind %d" % rec["kind"])
    detail = ""
    if rec["kind"] == 1:
        detail = "vector %d (%s)" % (rec["vec"], VEC.get(rec["vec"], "?"))
    elif rec["kind"] == 2:
        detail = "watch slot %d" % rec["vec"]
    print("record #%d  boot %d  tick %d  %s  %s  crc %s" % (rec["seq"], rec["boot"], rec["tick"], kind, detail,
                                                           "ok" if rec["crc_ok"] else "BAD"))
    print("  flags: %s" % " ".join(flags))
    print("  pc   %s" % syms.fmt(rec["epc"]))
    print("  lr   %s" % syms.fmt(rec["r"][15]))
    print("  sp   0x%08x   epsr 0x%08x   psr 0x%08x" % (rec["sp"], rec["epsr"], rec["psr"]))
    for i in range(0, 16, 4):
        print("  " + "  ".join("r%-2d %08x" % (j, rec["r"][j]) + ("*" if j == 13 and rec["flags"] & 1 else " ")
                               for j in range(i, i + 4)))
    if rec["flags"] & 1:
        print("  (* r13 is used by the capture path and not recoverable)")
    tcbw = rec["tcbw"] if rec["flags"] & 0x40 else None
    print("  task: %s   int nesting %d" % (task_desc(dbg, tcbw, rec["tcb"]), rec["int_nest"]))
    sc = stack_check(rec)
    if sc:
        print("  %s%s" % ("!! " if sc[1] == 2 else "", sc[0]))
    if rec["flags"] & 0x8:
        f = rec["isr_frame"]
        print("  interrupted frame @0x%08x: pc %s lr 0x%08x epsr 0x%08x" % (rec["isr_sp"], syms.fmt(f[16]), f[14], f[15]))
    if rec["flags"] & 0x20:
        print("  nested: %d more fault(s), last at %s psr 0x%08x" % (rec["nest_count"], syms.fmt(rec["nest_epc"]), rec["nest_psr"]))
    print("  backtrace%s:" % ("" if syms.img else " (no --fw image: call sites NOT validated)"))
    for k, fr in enumerate(backtrace(rec, syms)):
        call = fr.get("call")
        cs = ""
        if call:
            cs = "  <- %s @0x%08x" % (call[0], call[1]) + (" -> 0x%08x" % call[2] if call[0] == "bsr" else " " + call[2])
        chain = {True: " [chain ok]", False: ""}.get(fr.get("chain"), "") + (" [stale lr]" if fr.get("stale") else "")
        print("   #%-2d %-9s %s%s%s" % (k, fr["where"], syms.fmt(fr["addr"]), cs, chain))
    if rec["nstack"]:
        print("  stack @0x%08x (%d words):" % (rec["stack_base"], rec["nstack"]))
        st = rec["stack"]
        for i in range(0, len(st), 4):
            print("   +%03x  %s" % (4 * i, "  ".join("%08x%s" % (v, "c" if is_code(v) else " ") for v in st[i:i + 4])))


def is_ram(a):
    return 0x10000 <= a < 0x58000 or 0x18000000 <= a < 0x18008000


def print_events(evs, syms):
    for e in evs:
        src = EV_SRC.get(e["src"], str(e["src"]))
        bad = "" if e["check_ok"] else "  [check BAD]"
        if e["src"] in (1, 2):
            more = (" +%d more (next @0x%08x)" % (e["nchg"] - 1, e["aux"])) if e["nchg"] > 1 else ""
            print("#%-5d b%d t%-8d %-4s slot %d  [0x%08x] %08x -> %08x (xor %08x)%s%s" % (
                e["seq"], e["boot"], e["tick"], src, e["slot"], e["addr"], e["oldv"], e["newv"], e["oldv"] ^ e["newv"], more, bad))
            print("        pc %s  lr %s  sp 0x%08x  tcb 0x%08x" % (syms.fmt(e["pc"]), syms.fmt(e["lr"]), e["sp"], e["tcb"]))
            if e["x0"]:
                print("        stack hints: %s%s" % (syms.fmt(e["x0"]), ("  " + syms.fmt(e["x1"])) if e["x1"] else ""))
        elif e["src"] == 3:
            print("#%-5d b%d t%-8d FAULT vector %d (%s) pc %s lr %s sp 0x%08x flags 0x%x%s" % (
                e["seq"], e["boot"], e["tick"], e["slot"], VEC.get(e["slot"], "?"), syms.fmt(e["pc"]), syms.fmt(e["lr"]),
                e["sp"], e["flags"], bad))
        elif e["src"] == 5:
            print("#%-5d b%d       boot  wdt_fixed=%d blob_ok=%d cold=%d resets=%d%s" % (
                e["seq"], e["boot"], e["flags"] & 1, e["flags"] >> 1 & 1, e["flags"] >> 2 & 1, e["oldv"], bad))
        else:
            print("#%-5d b%d t%-8d %s pc %s sp 0x%08x%s" % (e["seq"], e["boot"], e["tick"], src, syms.fmt(e["pc"]), e["sp"], bad))


def wflags(f):
    mode = {0: "log", 4: "oneshot", 8: "freeze"}.get(f & 0xC, "?")
    s = [n for n, b in (("tick", 1), ("crit", 2), ("force", 0x10), ("ARMED", 0x100), ("TRIGGERED", 0x200)) if f & b]
    return mode + " " + ",".join(s)


# ---- CLI ---------------------------------------------------------------------------------------
def num(s):
    return int(s, 0)


def default_fw():
    if os.environ.get("DBG2_FW"):
        return os.environ["DBG2_FW"]
    imgs = sorted(glob.glob(os.path.join(HERE, "..", "out", "DM32_032_dbg2_*_app.bin")), key=os.path.getmtime)
    return imgs[-1] if imgs else None


def main(argv=None):
    ap = argparse.ArgumentParser(description="DM-32UV stock .032 debuglink v2 client")
    ap.add_argument("--port", default=DEFAULT_PORT, help="serial device or socket://host:port (env DBG2_PORT)")
    ap.add_argument("--fw", default=None, help="firmware image (stock or patched) for backtraces (env DBG2_FW)")
    ap.add_argument("--manifest", default=os.path.join(HERE, "..", "build", "dbg2_manifest.json"))
    ap.add_argument("--timeout", type=float, default=1.5)
    ap.add_argument("--retries", type=int, default=4, help="the first request may lose bytes to the stock CPS ISR until the port is claimed")
    ap.add_argument("--chunk", type=int, default=240, help="bytes per frame (IRQs are masked while a frame streams)")
    ap.add_argument("--trace", action="store_true", help="hex trace of every frame on stderr")
    ap.add_argument("--json", action="store_true", help="machine-readable output where supported")
    sp = ap.add_subparsers(dest="cmd", required=True)

    sp.add_parser("ping")
    sp.add_parser("info")
    p = sp.add_parser("quiet", help="ignore the link for N OS ticks (0 = cancel)"); p.add_argument("ticks", type=num)
    p = sp.add_parser("config", help="get/set a config key"); p.add_argument("key", choices=sorted(CFG_KEYS)); p.add_argument("value", type=num, nargs="?")
    p = sp.add_parser("peek"); p.add_argument("addr", type=num); p.add_argument("len", type=num); p.add_argument("-o", "--out")
    p = sp.add_parser("poke"); p.add_argument("addr", type=num); p.add_argument("hex")
    p = sp.add_parser("readw"); p.add_argument("addr", type=num); p.add_argument("count", type=num, nargs="?", default=1); p.add_argument("-w", type=int, default=4, choices=(1, 2, 4))
    p = sp.add_parser("writew"); p.add_argument("addr", type=num); p.add_argument("values", type=num, nargs="+"); p.add_argument("-w", type=int, default=4, choices=(1, 2, 4))
    p = sp.add_parser("rdlist", help="register/value pairs: ADDR[:width] ... or --preset")
    p.add_argument("items", nargs="*"); p.add_argument("--preset", action="append", choices=sorted(PRESETS), default=[])
    p = sp.add_parser("modify", help="read-modify-write: new = (old & ~clr) | set"); p.add_argument("addr", type=num); p.add_argument("clr", type=num); p.add_argument("set", type=num); p.add_argument("-w", type=int, default=4, choices=(1, 2, 4))
    p = sp.add_parser("crc"); p.add_argument("addr", type=num); p.add_argument("len", type=num); p.add_argument("--fw-compare", action="store_true", help="compare with the --fw image")
    p = sp.add_parser("call", help="call code at ADDR with up to 4 u32 args (r0..r3); prints the r0 return. Interrupts are masked during the call")
    p.add_argument("addr", type=num); p.add_argument("args", type=num, nargs="*")
    sp.add_parser("regs")
    p = sp.add_parser("fault", help="show a record (fault / watch freeze / halt) with backtrace"); p.add_argument("which", nargs="?", default="cur", choices=("cur", "prev"))
    p = sp.add_parser("fault-clear"); p.add_argument("which", choices=("cur", "prev", "all"))
    p = sp.add_parser("fault-ctl", help="restore|install fault vectors, or test N (1 trap, 2 misaligned, 3 bad fetch, 4 bad load, 5 div0)")
    p.add_argument("op", choices=("restore", "install", "test")); p.add_argument("type", type=int, nargs="?")
    w = sp.add_parser("watch").add_subparsers(dest="wcmd", required=True)
    p = w.add_parser("set"); p.add_argument("slot", type=int); p.add_argument("addr", type=num); p.add_argument("len", type=num)
    p.add_argument("--tick", action="store_true", help="compare in the OS tick (ISR, exact interrupted frame)")
    p.add_argument("--crit", action="store_true", help="compare at every critical-section entry (task context)")
    p.add_argument("--mode", choices=("log", "oneshot", "freeze"), default="log"); p.add_argument("--force", action="store_true")
    p = w.add_parser("clr"); p.add_argument("slot")
    w.add_parser("list")
    p = w.add_parser("events"); p.add_argument("--from", dest="frm", type=num, default=None); p.add_argument("--follow", action="store_true"); p.add_argument("--interval", type=float, default=0.5)
    p = w.add_parser("diff", help="live vs shadow (pre-image)"); p.add_argument("slot", type=int)
    p = w.add_parser("snap", help="re-take the shadow (and re-arm)"); p.add_argument("slot", type=int); p.add_argument("--no-arm", action="store_true")
    p = w.add_parser("shadow"); p.add_argument("slot", type=int)
    w.add_parser("pause"); w.add_parser("resume")
    sp.add_parser("halt"); sp.add_parser("resume")
    p = sp.add_parser("reset", help="watchdog reset (RF safed first)"); p.add_argument("--wait", type=float, default=0, help="seconds to wait for the radio to answer again")
    p = sp.add_parser("report", help="dump info, regs, records, events, watches to JSON"); p.add_argument("-o", "--out", default="dbg2_report.json")
    a = ap.parse_args(argv)

    fw = a.fw or default_fw()
    img = Image(fw) if fw and os.path.exists(fw) else None
    syms = Symbols(img, a.manifest)
    link = Link(a.port, timeout=a.timeout, retries=a.retries, trace=a.trace)
    d = Dbg(link, chunk=a.chunk)
    try:
        return run(a, d, syms)
    except MemFault as e:
        print("error: %s (faulting access at %s)" % (e, syms.fmt(e.epc)))
        return 2
    except StatusError as e:
        print("error: %s" % e)
        return 2
    finally:
        link.close()


def out(a, obj, text_fn):
    if a.json:
        print(json.dumps(obj, indent=2, default=lambda x: x.hex() if isinstance(x, bytes) else str(x)))
    else:
        text_fn()


def run(a, d, syms):
    c = a.cmd
    if c == "ping":
        print(d.ping().decode("latin-1"))
    elif c == "info":
        i = d.info()
        out(a, i, lambda: print_info(i, syms))
    elif c == "quiet":
        d.quiet(a.ticks)
    elif c == "config":
        old, new = d.config(CFG_KEYS[a.key], a.value)
        print("%s: %d -> %d" % (a.key, old, new) if a.value is not None else "%s = %d" % (a.key, new))
    elif c == "peek":
        b = d.peek(a.addr, a.len)
        if a.out:
            open(a.out, "wb").write(b)
            print("wrote %d B to %s" % (len(b), a.out))
        else:
            hexdump(a.addr, b)
    elif c == "poke":
        d.poke(a.addr, bytes.fromhex(a.hex.replace(" ", "")))
        print("ok")
    elif c == "readw":
        vals = d.readw(a.addr, a.count, a.w)
        for i, v in enumerate(vals):
            ad = a.addr + i * a.w
            print("0x%08x = 0x%0*x  %s" % (ad, a.w * 2, v, syms.name(v) if a.w == 4 and is_code(v) else ""))
    elif c == "writew":
        d.writew(a.addr, a.values, a.w)
        print("ok")
    elif c == "rdlist":
        items = []
        for pr in a.preset:
            items += PRESETS[pr]
        for it in a.items:
            ad, _, wd = it.partition(":")
            items.append((num(ad), int(wd) if wd else 4))
        if not items:
            raise SystemExit("rdlist: give ADDR[:width] items or --preset")
        res = d.rdlist(items)
        names = {v: k for k, v in T.items()}
        out(a, [dict(addr=r[0], width=r[1], fault=r[2], value=r[3]) for r in res], lambda: [
            print("0x%08x/%d = %s  %s" % (r[0], r[1], ("0x%0*x" % (r[1] * 2, r[3])) if not r[2] else
                                          ("FAULT vec %d" % r[2] if r[2] != 0xFE else "bad width"), names.get(r[0], "")))
            for r in res])
    elif c == "modify":
        old, new = d.modify(a.addr, a.clr, a.set, a.w)
        print("0x%08x: 0x%08x -> 0x%08x" % (a.addr, old, new))
    elif c == "crc":
        crc, n = d.crc32(a.addr, a.len)
        line = "crc32(0x%08x, %d) = 0x%08x" % (a.addr, n, crc)
        if a.fw_compare and syms.img:
            ref = syms.img.read(a.addr, a.len)
            line += "  image: %s" % ("0x%08x %s" % (zlib.crc32(ref) & 0xFFFFFFFF, "MATCH" if zlib.crc32(ref) & 0xFFFFFFFF == crc else "DIFFER")
                                     if ref is not None else "not mapped")
        print(line)
    elif c == "call":
        ret = d.call(a.addr, a.args)
        tgt = syms.fmt(a.addr) if syms else "0x%08x" % a.addr
        argstr = ", ".join("0x%08x" % (x & 0xFFFFFFFF) for x in a.args)
        print("call %s(%s) = 0x%08x (%d)" % (tgt, argstr, ret, ret))
    elif c == "regs":
        r = d.regs()
        def show():
            print("served from: %s" % SVC_CTX.get(r["svc_ctx"], r["svc_ctx"]))
            for idx, vec, val in r["cr"]:
                print("  cr<%d,0> %-6s %s" % (idx, CR_NAMES.get(idx, ""), "0x%08x" % val if not vec else "fault vec %d" % vec))
            names = ["r%d" % i for i in range(16)] + ["psr"]
            print("  context at the hooked call (critical-section entry):")
            for i in range(0, 17, 4):
                print("   " + "  ".join("%-3s %08x" % (names[j], r["hook_ctx"][j]) for j in range(i, min(i + 4, 17))))
            rn = {v: k for k, v in T.items()}
            for ad, v in r["os"]:
                print("  %-22s 0x%08x = 0x%08x" % (rn.get(ad, hex(ad)), ad, v))
        out(a, r, show)
    elif c == "fault":
        b = d.fault_get(0 if a.which == "cur" else 1)
        if b is None:
            print("no %s record" % a.which)
            return 1
        rec = decode_record(b)
        out(a, rec, lambda: print_record(rec, syms, d))
    elif c == "fault-clear":
        d.fault_clear({"cur": 0, "prev": 1, "all": 2}[a.which])
        print("ok")
    elif c == "fault-ctl":
        if a.op == "test":
            if a.type not in (1, 2, 3, 4, 5):
                raise SystemExit("test type 1..5")
            mask, on = d.fault_ctl(2, a.type)
            print("test fault %d armed (fires at the next critical-section entry); then: dbg2.py fault" % a.type)
        else:
            mask, on = d.fault_ctl(0 if a.op == "restore" else 1)
            print("fault capture %s, vectors 0x%08x" % ("on" if on else "off", mask))
    elif c == "watch":
        return run_watch(a, d, syms)
    elif c == "halt":
        d.halt()
        print("halt requested (radio stops at the next critical-section entry; record via: dbg2.py fault)")
    elif c == "resume":
        d.resume()
        print("resumed")
    elif c == "reset":
        d.reset()
        print("reset issued")
        if a.wait:
            t0 = time.time()
            time.sleep(1.0)
            while time.time() - t0 < a.wait:
                try:
                    d.ping()
                    print("radio answers again after %.1f s" % (time.time() - t0))
                    i = d.info()
                    print("boot %d, resets %d, last reset at boot %d" % (i["boot_count"], i["reset_count"], i["last_reset_boot"]))
                    return 0
                except DbgError:
                    time.sleep(0.5)
            print("no answer within %.0f s" % a.wait)
            return 1
    elif c == "report":
        rep = {"time": time.strftime("%Y-%m-%dT%H:%M:%S"), "info": d.info(), "regs": d.regs()}
        for k, which in (("record_cur", 0), ("record_prev", 1)):
            b = d.fault_get(which)
            if b:
                rec = decode_record(b)
                rec["backtrace"] = [{"where": f["where"], "addr": f["addr"], "sym": syms.name(f["addr"])} for f in backtrace(rec, syms)]
                rep[k] = rec
        rep["events"], _ = d.events_all(max(0, rep["info"]["ev_seq"] - 64))
        rep["watches"] = d.watch_list()
        rep["os"] = d.rdlist(PRESETS["os"])
        json.dump(rep, open(a.out, "w"), indent=2, default=str)
        print("wrote %s" % a.out)
    return 0


def run_watch(a, d, syms):
    c = a.wcmd
    if c == "set":
        if not (a.tick or a.crit):
            a.crit = True
        fl = (WF["TICK"] if a.tick else 0) | (WF["CRIT"] if a.crit else 0) | WF[a.mode.upper()] | (WF["FORCE"] if a.force else 0)
        slot, shoff, n = d.watch_set(a.slot, a.addr, a.len, fl)
        print("slot %d armed: 0x%08x..0x%08x (%d B) shadow +0x%x  %s" % (slot, a.addr, a.addr + n, n, shoff, wflags(fl)))
    elif c == "clr":
        d.watch_clr(0xFF if a.slot == "all" else int(a.slot))
        print("ok")
    elif c == "list":
        ws = d.watch_list()
        out(a, ws, lambda: [print("slot %d  0x%08x +%-5d %-26s hits %-5d last tick %-8d last event %s" % (
            w["slot"], w["addr"], w["len"], wflags(w["flags"]), w["hits"], w["last_tick"],
            "-" if w["last_seq"] == 0xFFFFFFFF else w["last_seq"])) for w in ws if w["len"]] or print("no watches"))
    elif c == "events":
        frm = a.frm
        if frm is None:
            i = d.info()
            frm = max(0, i["ev_seq"] - i["events_n"])
        while True:
            evs, nxt = d.events_all(frm)
            if a.json:
                print(json.dumps(evs, indent=2))
            else:
                print_events(evs, syms)
            frm = nxt
            if not a.follow:
                break
            time.sleep(a.interval)
    elif c == "diff":
        ws = d.watch_list()[a.slot]
        diffs = d.watch_diff(a.slot)
        print("slot %d 0x%08x +%d: %d word(s) differ from the shadow (pre-image)" % (a.slot, ws["addr"], ws["len"], len(diffs)))
        for off, old, new in diffs:
            print("  0x%08x (+0x%04x)  %08x -> %08x  xor %08x" % (ws["addr"] + off, off, old, new, old ^ new))
    elif c == "snap":
        d.watch_snap(a.slot, not a.no_arm)
        print("ok")
    elif c == "shadow":
        ws = d.watch_list()[a.slot]
        hexdump(ws["addr"], d.watch_shadow(a.slot, ws["len"]))
    elif c in ("pause", "resume"):
        d.watch_ctl(c == "resume")
        print("ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
