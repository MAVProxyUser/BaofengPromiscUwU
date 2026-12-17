#!/usr/bin/env python3 -I
"""
scan_fw_static.py — scan firmware binaries for universal function-pointer targets.

Covers two regions that ARE present in the binary (not BSS):
  1. IRAM loaded range  (0x10000..iram_end) — .ramfunc + .data
  2. SRAM2 loaded range (sram_start..sram_end) — typically 0x18000800+

Finds all 4-byte-aligned words that look like function pointers (pointing at
valid code regions) and reports those that are:
  a. Present at the SAME absolute address in all 16 builds (invariant target)
  b. Hold the same value across all 16 builds (invariant content — overwrite has
     the same effect in every version)
"""
import json, glob, os, struct

RECV_DIR = '/Users/kfinisterre/Downloads/BaofengPromiscUwU/build/release/debug-receivers'
XIP_BASE = 0x03000000  # CK803S XIP base
IRAM_BASE = 0x10000
SRAM2_BASE = 0x18000000

def is_code_ptr(v):
    """Return True if v looks like a valid code pointer."""
    if v == 0 or v == 0xFFFFFFFF:
        return False
    # IRAM range (all RWX)
    if 0x10000 <= v < 0x58000:
        return True
    # XIP flash code range
    if 0x03000000 <= v < 0x04000000:
        return True
    return False

def load_regions(ver_dir):
    """Return (iram_data, iram_start, sram2_data, sram2_start) for one build."""
    jf = os.path.join(ver_dir, 'qemu', 'QEMU_ONLY_receiver.json')
    with open(jf) as fh:
        j = json.load(fh)
    p  = j['profile']
    st = p['startup']

    binf = os.path.join(ver_dir, 'qemu', 'QEMU_ONLY_receiver.bin')
    with open(binf, 'rb') as fh:
        raw = fh.read()

    iram_start = st['iram_start']
    iram_end   = st['iram_end']
    iram_off   = st['iram_flash'] - XIP_BASE
    iram_sz    = iram_end - iram_start
    iram_data  = raw[iram_off : iram_off + iram_sz]

    sram_start = st['sram_start']
    sram_end   = st['sram_end']
    sram_off   = st['sram_flash'] - XIP_BASE
    sram_sz    = sram_end - sram_start
    sram2_data = raw[sram_off : sram_off + sram_sz]

    return (iram_data, iram_start, iram_end, sram2_data, sram_start, sram_end, j['profile'])

# Load all 16 builds
builds = {}
for ver_dir in sorted(glob.glob(f'{RECV_DIR}/DM32.*')):
    ver = os.path.basename(ver_dir)
    if not os.path.isdir(ver_dir):
        continue
    jf = os.path.join(ver_dir, 'qemu', 'QEMU_ONLY_receiver.json')
    if not os.path.exists(jf):
        continue
    builds[ver] = load_regions(ver_dir)

N = len(builds)
print(f"Loaded {N} builds\n")

# ── 1. Gather per-build IRAM dmr.buffer addresses ────────────────────────────
buf_bases = {}
for ver, (iram_data, iram_start, iram_end, sram2_data, sram_start, sram_end, profile) in builds.items():
    syms = profile.get('symbols', {})
    buf = syms.get('dmr.buffer', {}).get('address')
    if buf:
        buf_bases[ver] = buf

max_buf = max(buf_bases.values())
min_buf = min(buf_bases.values())
print(f"dmr.buffer range: 0x{min_buf:x}–0x{max_buf:x}\n")

# ── 2. IRAM static scan ───────────────────────────────────────────────────────
print("=== IRAM loaded-range function pointer scan ===")
# For each build, scan iram_data for 4-byte code pointers
# Record: addr_in_iram -> {ver: value}
iram_ptrs = {}
for ver, (iram_data, iram_start, iram_end, *_rest) in builds.items():
    for off in range(0, len(iram_data) - 3, 4):
        v = struct.unpack_from('<I', iram_data, off)[0]
        if is_code_ptr(v):
            abs_addr = iram_start + off
            if abs_addr not in iram_ptrs:
                iram_ptrs[abs_addr] = {}
            iram_ptrs[abs_addr][ver] = v

# Invariant: same address AND same value in all 16
iram_inv = {a: d for a, d in iram_ptrs.items()
            if len(d) == N and len(set(d.values())) == 1}
# Present in all 16 but varying (all versions have a code ptr there)
iram_all_var = {a: d for a, d in iram_ptrs.items()
                if len(d) == N and len(set(d.values())) > 1}
# Above max_buf
iram_inv_hi  = {a: d for a, d in iram_inv.items()     if a > max_buf}
iram_var_hi  = {a: d for a, d in iram_all_var.items() if a > max_buf}

print(f"  Total IRAM code-ptr candidates across all versions: {len(iram_ptrs)}")
print(f"  Invariant (same addr+val, all {N} builds): {len(iram_inv)}")
print(f"  Variable  (all {N} builds have ptr, values differ): {len(iram_all_var)}")
print(f"  Invariant AND above max_buf (0x{max_buf:x}): {len(iram_inv_hi)}")
print(f"  Variable  AND above max_buf: {len(iram_var_hi)}")

if iram_inv_hi:
    print(f"\n  *** INVARIANT IRAM ptrs above 0x{max_buf:x} ***")
    for a in sorted(iram_inv_hi):
        v = next(iter(iram_inv_hi[a].values()))
        print(f"    *0x{a:08x} = 0x{v:08x}")

if iram_var_hi:
    print(f"\n  Variable IRAM ptrs above 0x{max_buf:x} (top 10):")
    for a in sorted(list(iram_var_hi.keys()))[:10]:
        vals = iram_var_hi[a]
        uv = sorted(set(vals.values()))
        print(f"    0x{a:08x}: {len(uv)} values {[hex(x) for x in uv[:4]]}")

# ── 3. SRAM2 static scan ─────────────────────────────────────────────────────
print("\n=== SRAM2 loaded-range function pointer scan ===")
sram2_starts = set()
sram2_ends   = set()
for ver, (*_, sram2_data, sram_start, sram_end, profile) in builds.items():
    sram2_starts.add(sram_start)
    sram2_ends.add(sram_end)

print(f"  sram_start values across builds: {sorted([hex(x) for x in sram2_starts])}")
print(f"  sram_end   values across builds: {sorted([hex(x) for x in sram2_ends])}")

sram2_ptrs = {}
for ver, (*_, sram2_data, sram_start, sram_end, profile) in builds.items():
    for off in range(0, len(sram2_data) - 3, 4):
        v = struct.unpack_from('<I', sram2_data, off)[0]
        if is_code_ptr(v):
            abs_addr = sram_start + off
            if abs_addr not in sram2_ptrs:
                sram2_ptrs[abs_addr] = {}
            sram2_ptrs[abs_addr][ver] = v

sram2_inv     = {a: d for a, d in sram2_ptrs.items() if len(d) == N and len(set(d.values())) == 1}
sram2_all_var = {a: d for a, d in sram2_ptrs.items() if len(d) == N and len(set(d.values())) > 1}

print(f"  Total SRAM2 code-ptr candidates: {len(sram2_ptrs)}")
print(f"  Invariant (same addr+val, all {N} builds): {len(sram2_inv)}")
print(f"  Variable  (all {N} builds have ptr, values differ): {len(sram2_all_var)}")

# V-value analysis for SRAM2 invariant targets
# V = (target - dmr.buffer - 10) mod 2^32
def compute_v(target, buf_base):
    return (target - buf_base - 10) & 0xFFFFFFFF

print("\n  SRAM2 invariant targets — V values per build:")
for a in sorted(sram2_inv)[:10]:
    orig_val = next(iter(sram2_inv[a].values()))
    print(f"  *0x{a:08x} = 0x{orig_val:08x} (original)")
    vs = {ver: compute_v(a, buf_bases[ver]) for ver in builds if ver in buf_bases}
    unique_vs = set(vs.values())
    print(f"    V values: {len(unique_vs)} distinct across {len(vs)} builds")
    for ver_short, v in sorted(vs.items(), key=lambda x: x[1]):
        print(f"      {ver_short[:25]}: V=0x{v:08x}")
    print()

print("\n  SRAM2 variable targets (all builds have a code ptr, values differ) — top 10:")
for a in sorted(list(sram2_all_var.keys()))[:10]:
    d = sram2_all_var[a]
    uv = sorted(set(d.values()))
    print(f"    0x{a:08x}: {len(uv)} distinct values {[hex(x) for x in uv[:4]]}")

# ── 4. Summary ────────────────────────────────────────────────────────────────
print("\n" + "="*60)
print("FINAL SUMMARY")
print("="*60)
print(f"\nIRAM invariant code-ptrs above max_buf: {len(iram_inv_hi)}")
print(f"SRAM2 invariant code-ptrs (all 16):     {len(sram2_inv)}")
print()
if sram2_inv or iram_inv_hi:
    print("ACTIONABLE TARGETS FOUND — further QEMU testing needed.")
else:
    print("No static-binary invariant fn-ptrs found above max_buf or in SRAM2.")
    print("→ BSS/runtime region still unexplored (needs live QEMU scan).")
