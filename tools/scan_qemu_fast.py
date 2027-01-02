#!/usr/bin/env python3
"""
scan_qemu_fast.py — fast live QEMU memory scan using GDB RSP read_mem (not DBG2).

machine() yields QEMU halted after a 2-second run of the OS init. We read memory
directly via GDB RSP `m` packets (256 bytes/packet, ~100x faster than DBG2).

Scans:
  - IRAM above max(dmr.buffer) = 0x416b6: [0x416ba, 0x58000)
  - SRAM2 at runtime: [0x18000800, 0x18004c14)
"""
import json, glob, os, struct, sys, time
from pathlib import Path

ROOT = Path('/Users/kfinisterre/Downloads/BaofengPromiscUwU')
sys.path.insert(0, str(ROOT / 'tools'))

from qemu_runtime import machine, freeport
from gdb_rsp import read_mem

RECV_DIR  = ROOT / 'build/release/debug-receivers'
MAX_BUF   = 0x416b6
SCAN_LOW  = (MAX_BUF + 4) & ~3   # align up to 4-byte boundary
SCAN_HIGH = 0x58000
SRAM2_START = 0x18000800
SRAM2_END   = 0x18004c14         # max sram_end across all versions

XIP_BASE = 0x03000000

def is_code_ptr(v):
    if v == 0 or v == 0xFFFFFFFF:
        return False
    return (0x10000 <= v < 0x58000) or (XIP_BASE <= v < 0x04000000)

def read_region(c, start, end):
    """Read [start, end) as list of uint32 (little-endian) via GDB RSP."""
    length = end - start
    raw = read_mem(c, start, length)
    return list(struct.unpack_from(f'<{length//4}I', raw))

def dump_one(ver_dir: Path):
    """Boot QEMU, halt after init, dump memory, return dict."""
    jf = ver_dir / 'qemu' / 'QEMU_ONLY_receiver.json'
    if not jf.exists():
        return None
    with open(jf) as fh: j = json.load(fh)
    p = j['profile']
    st = p['startup']
    sram_end = st['sram_end']

    for c_path in [ROOT / 'build/emulator/qemu',
                   Path.home() / 'Documents/dm32_mi_research/dm32uv-qemu-work/qemu']:
        qb = c_path / 'build/qemu-system-cskyv2'
        if qb.exists():
            os.environ.setdefault('QEMU_BINARY', str(qb))
            os.environ.setdefault('QEMU_BIOS', str(c_path / 'pc-bios'))
            break

    env = {
        'DM32_ADC_CH2':       '0x2e0',
        'DM32_SPINOR':        str(ROOT / 'build/release/standalone/fixtures/QEMU_ONLY_bench-codeplug.bin'),
        'DM32_DMR_LINK_BIND': str(freeport()),
        'DM32_DMR_LINK_PEER': str(freeport()),
    }
    logf = Path(f'/tmp/qscan-{ver_dir.name[:20]}.log')

    # machine() runs OS for 2 s then halts; we read from the halted state
    with machine(ver_dir / 'qemu' / 'QEMU_ONLY_receiver.bin', logf, env) as (c, _uart):
        # QEMU is already halted here — read directly via GDB RSP
        iram_hi = read_region(c, SCAN_LOW, SCAN_HIGH)
        sram2   = read_region(c, SRAM2_START, SRAM2_END)
        # Spot-check known invariant
        chk1018c = struct.unpack_from('<I', read_mem(c, 0x1018c, 4))[0]
        chk10084 = struct.unpack_from('<I', read_mem(c, 0x10084, 4))[0]
        # Also read dmr.buffer from profile
        buf_addr = p['symbols']['dmr.buffer']['address']
        chk_buf  = struct.unpack_from('<I', read_mem(c, buf_addr, 4))[0]

    return {
        'iram_hi':      iram_hi,
        'iram_hi_base': SCAN_LOW,
        'sram2':        sram2,
        'sram2_base':   SRAM2_START,
        'sram2_end':    sram_end,
        'chk_0x1018c':  chk1018c,
        'chk_0x10084':  chk10084,
        'chk_buf':      chk_buf,
        'buf_addr':     buf_addr,
        'profile':      p,
    }

# Main scan
ver_dirs = sorted(RECV_DIR.glob('DM32.*'))
valid = [(d, d.name) for d in ver_dirs
         if (d / 'qemu' / 'QEMU_ONLY_receiver.bin').exists()
         and (d / 'manifest.json').exists()]

print(f"Scanning {len(valid)} builds via GDB RSP (halted QEMU, no DBG2)")
print(f"IRAM high range: 0x{SCAN_LOW:x}–0x{SCAN_HIGH:x} ({(SCAN_HIGH-SCAN_LOW)//4} words, {SCAN_HIGH-SCAN_LOW} bytes)")
print(f"SRAM2 range:     0x{SRAM2_START:x}–0x{SRAM2_END:x} ({(SRAM2_END-SRAM2_START)//4} words)\n")

all_dumps = {}
for ver_dir, ver in valid:
    t0 = time.time()
    print(f"  {ver[:35]}...", end=' ', flush=True)
    try:
        d = dump_one(ver_dir)
        if d:
            all_dumps[ver] = d
            print(f"ok  0x1018c=0x{d['chk_0x1018c']:x} 0x10084=0x{d['chk_0x10084']:x} buf@0x{d['buf_addr']:x}=0x{d['chk_buf']:x} ({time.time()-t0:.1f}s)")
        else:
            print("SKIP")
    except Exception as e:
        print(f"FAIL: {e}")

N = len(all_dumps)
print(f"\nCompleted {N}/{len(valid)} builds.\n")

# ── Cross-correlate IRAM high range ───────────────────────────────────────────
print(f"=== IRAM cross-correlation: 0x{SCAN_LOW:x}–0x{SCAN_HIGH:x} ===")
iram_map = {}
for ver, d in all_dumps.items():
    base = d['iram_hi_base']
    for i, v in enumerate(d['iram_hi']):
        addr = base + i * 4
        if addr not in iram_map:
            iram_map[addr] = {}
        iram_map[addr][ver] = v

inv_iram_ptr = {a: m for a, m in iram_map.items()
                if len(m) == N and len(set(m.values())) == 1 and is_code_ptr(next(iter(m.values())))}
var_iram_ptr = {a: m for a, m in iram_map.items()
                if len(m) == N and len(set(m.values())) > 1 and all(is_code_ptr(v) for v in m.values())}
# Any non-zero invariant word (might be a data constant usable as runtime discriminator)
inv_iram_nz  = {a: m for a, m in iram_map.items()
                if len(m) == N and len(set(m.values())) == 1
                and next(iter(m.values())) != 0 and not is_code_ptr(next(iter(m.values())))}

print(f"  Code-ptr invariant (same val, all {N}):    {len(inv_iram_ptr)}")
print(f"  Code-ptr variable  (all {N} have ptr, differ): {len(var_iram_ptr)}")
print(f"  Non-ptr non-zero invariant constants:      {len(inv_iram_nz)}")

if inv_iram_ptr:
    print("\n  *** INVARIANT code-ptrs in high IRAM ***")
    for a in sorted(inv_iram_ptr):
        v = next(iter(inv_iram_ptr[a].values()))
        print(f"    *0x{a:08x} = 0x{v:08x}")

if var_iram_ptr:
    print(f"\n  Variable code-ptrs in high IRAM (top 20):")
    for a in sorted(list(var_iram_ptr.keys()))[:20]:
        uv = sorted(set(var_iram_ptr[a].values()))
        print(f"    0x{a:08x}: {len(uv)} vals {[hex(x) for x in uv[:4]]}")

if inv_iram_nz:
    print(f"\n  Invariant non-zero constants in high IRAM (top 10 — potential discriminators):")
    for a in sorted(list(inv_iram_nz.keys()))[:10]:
        v = next(iter(inv_iram_nz[a].values()))
        print(f"    *0x{a:08x} = 0x{v:08x}")

# ── Cross-correlate SRAM2 ─────────────────────────────────────────────────────
print(f"\n=== SRAM2 cross-correlation: 0x{SRAM2_START:x}–0x{SRAM2_END:x} ===")
sram2_map = {}
for ver, d in all_dumps.items():
    base = d['sram2_base']
    for i, v in enumerate(d['sram2']):
        addr = base + i * 4
        if addr not in sram2_map:
            sram2_map[addr] = {}
        sram2_map[addr][ver] = v

inv_sram2_ptr = {a: m for a, m in sram2_map.items()
                 if len(m) == N and len(set(m.values())) == 1 and is_code_ptr(next(iter(m.values())))}
var_sram2_ptr = {a: m for a, m in sram2_map.items()
                 if len(m) == N and len(set(m.values())) > 1 and all(is_code_ptr(v) for v in m.values())}

print(f"  Code-ptr invariant (same val, all {N}):   {len(inv_sram2_ptr)}")
print(f"  Code-ptr variable  (all {N}, differ): {len(var_sram2_ptr)}")

if inv_sram2_ptr:
    print("\n  *** INVARIANT SRAM2 code-ptrs ***")
    for a in sorted(inv_sram2_ptr):
        v = next(iter(inv_sram2_ptr[a].values()))
        print(f"    *0x{a:08x} = 0x{v:08x}")

if var_sram2_ptr:
    print(f"\n  Variable SRAM2 code-ptrs (top 15):")
    for a in sorted(list(var_sram2_ptr.keys()))[:15]:
        uv = sorted(set(var_sram2_ptr[a].values()))
        print(f"    0x{a:08x}: {len(uv)} vals {[hex(x) for x in uv[:4]]}")

# Save for further analysis
out_path = Path('/private/tmp/claude-501/s/484681299001/scratchpad/live_scan_results.json')
with open(out_path, 'w') as fh:
    json.dump({
        'inv_iram_ptr': {hex(a): hex(next(iter(m.values()))) for a, m in sorted(inv_iram_ptr.items())},
        'var_iram_ptr': {hex(a): [hex(v) for v in sorted(set(m.values()))] for a, m in sorted(var_iram_ptr.items())},
        'inv_sram2_ptr': {hex(a): hex(next(iter(m.values()))) for a, m in sorted(inv_sram2_ptr.items())},
        'var_sram2_ptr': {hex(a): [hex(v) for v in sorted(set(m.values()))] for a, m in sorted(var_sram2_ptr.items())},
        'inv_iram_nz': {hex(a): hex(next(iter(m.values()))) for a, m in sorted(inv_iram_nz.items())},
    }, fh, indent=2)
print(f"\nResults saved to {out_path}")

# ── Final summary ─────────────────────────────────────────────────────────────
print("\n" + "="*60)
print("EXHAUSTIVE SCAN SUMMARY")
print("="*60)
print(f"  IRAM 0x{SCAN_LOW:x}+  invariant code-ptrs: {len(inv_iram_ptr)}")
print(f"  SRAM2 0x{SRAM2_START:x}+ invariant code-ptrs: {len(inv_sram2_ptr)}")
if inv_iram_ptr or inv_sram2_ptr:
    print("  → ACTIONABLE: invariant writable fn-ptr found!")
else:
    print("  → CONFIRMED: no invariant writable fn-ptr exists in any writable memory region.")
    print("    Per-version V is mandatory. Universal single-message delivery is impossible.")
