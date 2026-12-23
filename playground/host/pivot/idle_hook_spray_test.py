#!/usr/bin/env python3
"""
Idle-hook 6-frame spray safety test.

For each of the 16 firmware builds, simulates a 6-frame broadcast spray:
  - There are 6 unique V values that together cover all 16 versions via idle_hook overwrite.
  - For a given radio running firmware X, 5 of the 6 frames are "wrong" (designed for other groups).
  - This test verifies:
      a) The correct frame successfully installs the hook (idle_hook fires to sentinel).
      b) The wrong frames do NOT crash the firmware (all 5 wrong writes survive).

Technique:
  idle_hook is at a fixed relative offset from dmr.buffer in each firmware.
  V = (idle_hook - dmr.buffer - 10).  Writing 10 bytes at (dmr.buffer + V + 10) = idle_hook.
  Six distinct relative offsets cover all 16 builds, requiring 6 unique V values.
  Unlike the tick-at-0x10084 approach (which needs wrap arithmetic and targets below dmr.buffer),
  all 6 V values are small positive numbers (~0x63c4–0x640c).
  Wrong-frame writes land at (dmr.buffer_X + V_wrong + 10) — always within IRAM range.

Usage:
    python3 idle_hook_spray_test.py [--logdir /tmp/spray-logs]
"""
import argparse
import json
import os
import struct
import sys
import time
from pathlib import Path

ROOT = Path("/Users/kfinisterre/Desktop/PromiscRadioFoundary")

sys.path.insert(0, str(ROOT / 'tools'))

from gdb_rsp import read_pc
from qemu_runtime import machine, word

DEBUG_RECEIVERS = Path('/Users/kfinisterre/Desktop/PromiscRadioFoundary/build/release/debug-receivers')
VPA_PATH        = Path('/Users/kfinisterre/Downloads/BaofengPromiscUwU/firmware/verified-payload-addresses.json')

# Sentinel address for the hook-fires test: a known RWX SRAM address used as GDB breakpoint target.
# We write little-endian(SENTINEL) as bytes 0-3 of the 10-byte payload to idle_hook.
SENTINEL = 0x00020000

# The 10 bytes written by the write-what-where primitive at the target address.
# Real frames would write these payload bytes; we use sentinel_ptr + padding.
PAYLOAD_10 = struct.pack('<I', SENTINEL) + bytes(6)   # 4-byte ptr + 6 zero padding


def _ok(c, cmd):
    r = c.command(cmd)
    if r != 'OK':
        raise RuntimeError(f'{cmd[:40]!r} -> {r!r}')


def _write10(c, addr, data: bytes):
    assert len(data) == 10
    _ok(c, f'M{addr:x},a:' + data.hex())


def _read4(c, addr) -> int:
    return word(c, addr)


def _is_alive(c) -> bool:
    """Check firmware is still responding to GDB RSP."""
    try:
        saved = c.sock.gettimeout()
        c.sock.settimeout(2)
        r = c.command('g')
        c.sock.settimeout(saved)
        return bool(r) and not r.startswith('E')
    except Exception:
        return False


def _resolve_qemu_env():
    if 'QEMU_BINARY' not in os.environ:
        for p in [
            ROOT / 'build/emulator/qemu/build/qemu-system-cskyv2',
            Path('/Users/kfinisterre/Documents/dm32_mi_research/dm32uv-qemu-work/qemu/build/qemu-system-cskyv2'),
            Path('/Users/kfinisterre/Documents/dm32_mi_research/emu/qemu/build/qemu-system-cskyv2'),
        ]:
            if p.exists():
                os.environ['QEMU_BINARY'] = str(p)
                break
        else:
            sys.exit('QEMU_BINARY not set and no default binary found')
    if 'QEMU_BIOS' not in os.environ:
        for p in [
            ROOT / 'build/emulator/qemu/pc-bios',
            Path('/Users/kfinisterre/Documents/dm32_mi_research/dm32uv-qemu-work/qemu/pc-bios'),
            Path('/Users/kfinisterre/Documents/dm32_mi_research/emu/qemu/pc-bios'),
        ]:
            if p.is_dir():
                os.environ['QEMU_BIOS'] = str(p)
                break
        else:
            sys.exit('QEMU_BIOS not set and no default bios found')


def test_one(label: str, image_path: Path, buf: int, idle_hook: int,
             all_v_groups: list, logdir: Path) -> dict:
    """
    Boot firmware, apply all 6 wrong writes then the correct write, verify hook fires.

    Returns a dict with:
      'hook_pass':   True/False — did the correct frame install the hook?
      'wrong_alive': list of (V, dst, alive) — per wrong-frame liveness after write
      'hook_dst':    the target address for the correct frame
      'detail':      human-readable summary
    """
    logfile = logdir / f'{label}.log'
    correct_V = idle_hook - buf - 10

    result = {
        'hook_pass': False,
        'wrong_alive': [],
        'hook_dst': idle_hook,
        'correct_V': correct_V,
        'detail': '',
    }

    with machine(image_path, logfile) as (c, _serial):
        # --- Wrong-frame writes (spray simulation) ---
        for (V, group_versions) in all_v_groups:
            if V == correct_V:
                continue  # skip the matching frame; it goes last
            wrong_dst = (buf + V + 10) & 0xFFFFFFFF
            # Write the same 10-byte payload to the wrong destination.
            _write10(c, wrong_dst, PAYLOAD_10)
            alive = _is_alive(c)
            result['wrong_alive'].append((V, wrong_dst, alive))

        # --- Correct-frame write ---
        _write10(c, idle_hook, PAYLOAD_10)

        # Verify the pointer was written correctly (first 4 bytes = SENTINEL).
        hook_val = _read4(c, idle_hook)
        if hook_val != SENTINEL:
            result['detail'] = f'hook write failed: {idle_hook:#010x} = {hook_val:#010x}, want {SENTINEL:#010x}'
            return result

        # Arm a software breakpoint at SENTINEL and resume.
        # The RTOS idle task calls os.idle_hook periodically; we expect a hit within 5 s.
        _ok(c, f'Z0,{SENTINEL:x},2')
        saved_to = c.sock.gettimeout()
        c.sock.settimeout(5)
        try:
            c.command('c')
        except TimeoutError:
            result['detail'] = 'timeout: idle_hook did not fire within 5 s after spray install'
            return result
        finally:
            c.sock.settimeout(saved_to)
            _ok(c, f'z0,{SENTINEL:x},2')

        pc, _ = read_pc(c)
        if pc != SENTINEL:
            result['detail'] = f'expected PC {SENTINEL:#010x} at idle_hook fire, got {pc:#010x}'
            return result

        result['hook_pass'] = True
        n_dead = sum(1 for _, _, a in result['wrong_alive'] if not a)
        result['detail'] = (
            f'hook_dst={idle_hook:#010x}  correct_V={correct_V:#06x}  '
            f'wrong_writes={len(result["wrong_alive"])}  crashes={n_dead}'
        )
        return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--logdir', type=Path, default=Path('/private/tmp/spray-logs'))
    ap.add_argument('--only', help='only test versions matching this substring')
    args = ap.parse_args()

    _resolve_qemu_env()
    args.logdir.mkdir(parents=True, exist_ok=True)

    vpa = json.loads(VPA_PATH.read_text())

    # Build the 6 V-group table from VPA.
    v_to_versions: dict[int, list[str]] = {}
    ver_to_info: dict[str, dict] = {}
    for e in vpa:
        ver   = e['version']
        buf   = int(e['symbols']['dmr.buffer'], 16)
        idle  = int(e['symbols']['os.idle_hook'], 16)
        V     = idle - buf - 10
        v_to_versions.setdefault(V, []).append(ver)
        ver_to_info[ver] = {'buf': buf, 'idle_hook': idle, 'V': V}

    all_v_groups = sorted(v_to_versions.items())   # list of (V, [versions])

    print(f'=== Idle-hook spray: {len(all_v_groups)} V groups, {len(vpa)} firmware versions ===')
    for V, vers in all_v_groups:
        print(f'  V={V:#06x}  ({len(vers)} versions: {" ".join(vers)})')
    print()

    # Enumerate debug-receiver images.
    image_dirs = sorted(DEBUG_RECEIVERS.glob('*/qemu/QEMU_ONLY_receiver.bin'))

    rows = []
    for img_path in image_dirs:
        label = img_path.parts[-3]  # e.g. DM32.01.01.049-03107b6f600e
        ver   = label.rsplit('-', 1)[0]  # DM32.01.01.049

        if args.only and args.only not in ver:
            continue

        info = ver_to_info.get(ver)
        if info is None:
            print(f'[SKIP] {ver}: not in VPA', flush=True)
            rows.append({'ver': ver, 'hook_pass': None, 'wrong_alive': [], 'detail': 'no VPA entry'})
            continue

        t0 = time.monotonic()
        try:
            r = test_one(label, img_path, info['buf'], info['idle_hook'],
                         all_v_groups, args.logdir)
        except Exception as ex:
            r = {'hook_pass': False, 'wrong_alive': [], 'detail': f'EXCEPTION: {ex}',
                 'correct_V': info['V'], 'hook_dst': info['idle_hook']}
        elapsed = time.monotonic() - t0

        r['ver'] = ver
        rows.append(r)

        status = 'PASS' if r['hook_pass'] else 'FAIL'
        n_crashes = sum(1 for _, _, a in r['wrong_alive'] if not a)
        spray_ok = 'SPRAY_SAFE' if (r['hook_pass'] and n_crashes == 0) else \
                   ('HOOK_OK/WRONG_CRASH' if (r['hook_pass'] and n_crashes > 0) else 'FAIL')
        print(f'[{status}/{spray_ok}] {ver:30s}  ({elapsed:.1f}s)  {r["detail"]}', flush=True)

        # Per-wrong-write breakdown
        for V, dst, alive in r.get('wrong_alive', []):
            status_w = 'alive' if alive else 'CRASH'
            print(f'    wrong V={V:#06x}  dst={dst:#010x}  -> {status_w}')

    # Summary
    n_hook_pass   = sum(1 for r in rows if r.get('hook_pass') is True)
    n_hook_fail   = sum(1 for r in rows if r.get('hook_pass') is False)
    n_skip        = sum(1 for r in rows if r.get('hook_pass') is None)
    n_spray_safe  = sum(1 for r in rows if r.get('hook_pass') and
                        all(a for _, _, a in r.get('wrong_alive', [])))
    n_wrong_crash = sum(1 for r in rows if r.get('hook_pass') and
                        any(not a for _, _, a in r.get('wrong_alive', [])))

    print(f'\n=== Summary ===')
    print(f'  Hook install PASS:  {n_hook_pass}/{len(rows)}')
    print(f'  Hook install FAIL:  {n_hook_fail}')
    print(f'  Skipped:            {n_skip}')
    print(f'  Spray-safe (hook+no-crash): {n_spray_safe}/{len(rows)}')
    print(f'  Wrong-write crashes:        {n_wrong_crash} firmwares affected')

    if n_spray_safe == n_hook_pass == len(rows):
        print('\n  VERDICT: 6-frame idle_hook spray is SAFE — all 16 builds survive wrong writes')
    elif n_hook_pass == len(rows) and n_wrong_crash > 0:
        print('\n  VERDICT: hook install works on all, but spray UNSAFE — wrong writes crash some builds')
    else:
        print('\n  VERDICT: PARTIAL — see per-version details above')

    sys.exit(0 if n_hook_pass == len(rows) else 1)


if __name__ == '__main__':
    main()
