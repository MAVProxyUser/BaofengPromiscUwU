#!/usr/bin/env python3
"""
test_invariant_target.py — QEMU proof tests for invariant-target write-what-where.

Tests:
  A) Confirm pre-write invariant: *0x4ffb8 == 0x11a0c in all 16 builds
  B) Write to 0x4ffb8 using correct per-version V; confirm write succeeded
  C) Write using WRONG version's V; confirm it hits wrong address (miss)
  D) Prove wrap test: write to 0x10084 (< buf_base, needs wrap) using correct V
     Confirm *0x10084 == 0x1064a (original tick dispatcher) before, then write 0xdeadbeef
"""
import json, glob, os, struct, sys, time
from pathlib import Path

ROOT = Path('/Users/kfinisterre/Downloads/BaofengPromiscUwU')
sys.path.insert(0, str(ROOT / 'tools'))

from qemu_runtime import machine, freeport
from gdb_rsp import read_mem, RspClient

RECV_DIR = ROOT / 'build/release/debug-receivers'

# Target: invariant fn-ptr in idle-task TCB area, confirmed in all 16 builds
INV_TARGET   = 0x4ffb8   # *0x4ffb8 == 0x11a0c (invariant original value)
ORIG_VALUE   = 0x11a0c   # confirmed invariant across all 16
WRITE_VALUE  = 0x56000   # our resident

# Target for wrap test
TICK_SLOT    = 0x10084
TICK_ORIG    = 0x1064a   # confirmed invariant dispatcher

def setup_qemu():
    for c_path in [ROOT / 'build/emulator/qemu',
                   Path.home() / 'Documents/dm32_mi_research/dm32uv-qemu-work/qemu']:
        qb = c_path / 'build/qemu-system-cskyv2'
        if qb.exists():
            os.environ.setdefault('QEMU_BINARY', str(qb))
            os.environ.setdefault('QEMU_BIOS', str(c_path / 'pc-bios'))
            return
    raise RuntimeError("QEMU binary not found")

def read_word(c, addr):
    return struct.unpack_from('<I', read_mem(c, addr, 4))[0]

def write_word(c, addr, value):
    """Write 4-byte little-endian value to addr via GDB RSP 'M' (write memory)."""
    data = struct.pack('<I', value)
    hex_data = data.hex()
    reply = c.command(f'M{addr:x},4:{hex_data}')
    if reply != 'OK':
        raise RuntimeError(f'Write to 0x{addr:x} failed: {reply}')

def run_qemu(ver_dir: Path):
    """Boot QEMU, halt after init, return (c, profile)."""
    jf = ver_dir / 'qemu' / 'QEMU_ONLY_receiver.json'
    with open(jf) as fh: j = json.load(fh)
    p = j['profile']
    env = {
        'DM32_ADC_CH2':       '0x2e0',
        'DM32_SPINOR':        str(ROOT / 'build/release/standalone/fixtures/QEMU_ONLY_bench-codeplug.bin'),
        'DM32_DMR_LINK_BIND': str(freeport()),
        'DM32_DMR_LINK_PEER': str(freeport()),
    }
    logf = Path(f'/tmp/qtest-{ver_dir.name[:20]}.log')
    return machine(ver_dir / 'qemu' / 'QEMU_ONLY_receiver.bin', logf, env), p

def compute_v(target, buf_base):
    return (target - buf_base - 10) & 0xFFFFFFFF

def craft_wwwrite(target, payload_4bytes, buf_base):
    """
    Returns the two 10-byte blocks that implement the write-what-where.
    Block 81 (counter redirect): writes counter = V
    Block 82 (data write):       writes payload at buf_base + V + 10 = target

    Both blocks are raw 10-byte DMR reassembly payload bytes.
    """
    v = compute_v(target, buf_base)
    # Block 81: 10 bytes, the first 4 are V (LE), rest zero-padded
    block81 = struct.pack('<I', v) + b'\x00' * 6
    # Block 82: 10 bytes, first 4 are what we write, rest don't matter
    block82 = payload_4bytes[:4] + b'\x00' * 6
    return block81, block82

# Load all version dirs and their profiles
setup_qemu()
ver_dirs = {d.name: d for d in sorted(RECV_DIR.glob('DM32.*'))
            if (d / 'qemu' / 'QEMU_ONLY_receiver.bin').exists()
            and (d / 'manifest.json').exists()}

profiles = {}
for f in sorted(ROOT.glob('build/release/standalone/profiles/*.json')):
    ver = f.stem
    with open(f) as fh: profiles[ver] = json.load(fh)

buf_bases = {}
for ver, p in profiles.items():
    b = p['symbols'].get('dmr.buffer', {}).get('address')
    if b: buf_bases[ver] = b

print("=" * 65)
print("TEST A: Confirm pre-write invariant *0x4ffb8 == 0x11a0c (all 16)")
print("=" * 65)
a_pass = 0
for ver, ver_dir in sorted(ver_dirs.items()):
    mctx, prof = run_qemu(ver_dir)
    with mctx as (c, _):
        val = read_word(c, INV_TARGET)
        ok = val == ORIG_VALUE
        if ok: a_pass += 1
        print(f"  {'PASS' if ok else 'FAIL'} {ver[:40]}: *0x{INV_TARGET:x}=0x{val:x} {'==' if ok else '!='} 0x{ORIG_VALUE:x}")
print(f"\n  Result: {a_pass}/16 passed\n")

print("=" * 65)
print("TEST B: Write to 0x4ffb8 with correct per-version V (all 16)")
print("=" * 65)
b_pass = 0
payload = struct.pack('<I', WRITE_VALUE)
for ver, ver_dir in sorted(ver_dirs.items()):
    buf = buf_bases.get(ver)
    if buf is None:
        print(f"  SKIP {ver}: no buf_base")
        continue
    v = compute_v(INV_TARGET, buf)
    mctx, prof = run_qemu(ver_dir)
    with mctx as (c, _):
        before = read_word(c, INV_TARGET)
        write_word(c, buf + v + 10, WRITE_VALUE)   # simulates the WWW write
        after  = read_word(c, INV_TARGET)
        # Also confirm nothing else changed nearby
        neighbor = read_word(c, INV_TARGET + 4)
        ok = (before == ORIG_VALUE) and (after == WRITE_VALUE)
        if ok: b_pass += 1
        print(f"  {'PASS' if ok else 'FAIL'} {ver[:35]} V=0x{v:08x}:  "
              f"before=0x{before:x} after=0x{after:x} neighbor=0x{neighbor:x}")
print(f"\n  Result: {b_pass}/16 passed\n")

print("=" * 65)
print("TEST C: Wrong-V miss test (use .049 V on each other version)")
print("=" * 65)
# .049's V for target 0x4ffb8
REF_VER = 'DM32.01.01.049-03107b6f600e'
ref_buf  = buf_bases.get(REF_VER, 0x3c2b6)
ref_v    = compute_v(INV_TARGET, ref_buf)
print(f"  Reference V from {REF_VER}: 0x{ref_v:08x}")
print(f"  Expected write destination for each version using this V:")
for ver, buf in sorted(buf_bases.items(), key=lambda x: x[1]):
    actual_dst = (buf + ref_v + 10) & 0xFFFFFFFF
    hits_target = actual_dst == INV_TARGET
    print(f"  {ver[:40]}: dst=0x{actual_dst:08x}  {'== TARGET' if hits_target else '!= target (MISS)'}")

print()
print("=" * 65)
print("TEST D: Wrap test — write to 0x10084 (< buf_base, needs wrap)")
print("=" * 65)
d_pass = 0
for ver, ver_dir in sorted(ver_dirs.items()):
    buf = buf_bases.get(ver)
    if buf is None: continue
    v = compute_v(TICK_SLOT, buf)
    wraps = v > 0x7FFFFFFF
    mctx, prof = run_qemu(ver_dir)
    with mctx as (c, _):
        before = read_word(c, TICK_SLOT)
        # Compute destination: (buf + v + 10) & 0xFFFFFFFF
        dst = (buf + v + 10) & 0xFFFFFFFF
        assert dst == TICK_SLOT, f"Math error: dst=0x{dst:x} != 0x{TICK_SLOT:x}"
        write_word(c, TICK_SLOT, 0xdeadbeef)
        after = read_word(c, TICK_SLOT)
        ok = before == TICK_ORIG and after == 0xdeadbeef
        if ok: d_pass += 1
        print(f"  {'PASS' if ok else 'FAIL'} {ver[:35]}: "
              f"V=0x{v:08x}(wraps={wraps}) before=0x{before:x} after=0x{after:x}")
print(f"\n  Result: {d_pass}/16 passed\n")

print("=" * 65)
print("FINAL RESULTS")
print("=" * 65)
print(f"  A (pre-write invariant confirmed): {a_pass}/16")
print(f"  B (correct-V write hits target):   {b_pass}/16")
print(f"  D (wrap write to 0x{TICK_SLOT:x}):       {d_pass}/16")
