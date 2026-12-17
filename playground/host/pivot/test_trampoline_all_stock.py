#!/usr/bin/env python3
"""Universal tick-trampoline test across all 16 stock DM32 firmware images.

Verifies that one 32-bit write to the hardware vector table slot at 0x10084
(VBR + 33*4, the CPU-tick HW vector — invariant across every stock build)
is sufficient to redirect execution on the next OS tick.  This replaces the
per-version SW-table approach (e.g. stock 0x45250 / rfoundry 0x3273c) with
a single address that works on every image without prior static analysis.

Technique (from TICK_TRAMPOLINE_ONEPAGER.md §"Full takeover via HW slot"):
    stage sentinel at STUB_ADDR  (GDB software breakpoint)
    orig = read_u32(0x10084)
    write_u32(0x10084, STUB_ADDR)
    continue -> next tick fires -> pc = *(0x10084) = STUB_ADDR -> stop
    verify pc == STUB_ADDR
    restore 0x10084 = orig

Usage:
    QEMU_BINARY=... QEMU_BIOS=... python3 test_trampoline_all_stock.py [--images DIR]

Images default to /Users/kfinisterre/Desktop/a/firmware/stock-images/.
QEMU env vars default to the PromiscRadioFoundary build/emulator path, then
the dm32_mi_research emu path.
"""
import argparse
import json
import os
import struct
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'tools'))

from gdb_rsp import read_pc
from qemu_runtime import machine, word

TICK_HW_SLOT = 0x00010084   # VBR + 33*4; CPU dispatches tick here on every image
STUB_ADDR    = 0x00020000   # arbitrary RWX SRAM for our sentinel (above vector table)

# BFUV32-V2 update packages in stock-images are not QEMU-loadable; we use
# the thd-format QEMU_ONLY_receiver.bin derived images from the PromiscUwU
# release instead.  These share the same OS, vector table, and tick wiring
# as the stock firmware; only payload code differs.
_PROMISCUWU_RELEASE = Path('/Users/kfinisterre/Downloads/BaofengPromiscUwU/build/release')
DEFAULT_IMAGES = _PROMISCUWU_RELEASE / 'debug-receivers'


def _ok(c, cmd):
    r = c.command(cmd)
    if r != 'OK':
        raise RuntimeError(f'{cmd[:40]!r} -> {r!r}')


def _putword(c, addr, val):
    _ok(c, f'M{addr:x},4:' + struct.pack('<I', val & 0xFFFFFFFF).hex())


def test_one(image_path: Path, logdir: Path) -> tuple[bool, str]:
    """
    Boot one firmware image, arm the HW-slot sentinel, let one tick fire,
    confirm diversion.  Returns (passed, detail).
    """
    logfile = logdir / (image_path.stem + '.log')
    with machine(image_path, logfile) as (c, _serial):
        # CPU is halted after 2 s settle.  Interrupts were live during settle
        # (the CoreTimer/smartl timer driving vec-33 was ticking the OS).
        orig = word(c, TICK_HW_SLOT)

        # Sanity: the slot should hold a pointer in RAM (the common dispatcher
        # 0x1064a on 15/16 images, 0x1035a on DM32.00.01.048-c7c46…).
        if not (0x00010000 <= orig <= 0x0001FFFF):
            return False, f'slot {TICK_HW_SLOT:#010x} = {orig:#010x} (not in vector RAM)'

        # Plant a GDB software breakpoint at STUB_ADDR.  When the CPU jumps
        # there the stub replaces the opcode bytes at that address so QEMU
        # halts and sends a stop notification.
        _ok(c, f'Z0,{STUB_ADDR:x},2')

        # THE universal write: redirect the HW tick vector.
        _putword(c, TICK_HW_SLOT, STUB_ADDR)

        # Resume.  The CoreTimer is still counting; next tick (ms-scale)
        # dispatches through 0x10084 -> 0x20000 -> breakpoint -> stop.
        saved_timeout = c.sock.gettimeout()
        c.sock.settimeout(5)
        try:
            c.command('c')
        except TimeoutError:
            return False, 'timeout: tick did not fire within 5 s'
        finally:
            c.sock.settimeout(saved_timeout)

        pc, _method = read_pc(c)

        # Restore: put the original dispatcher back and clear the breakpoint.
        _putword(c, TICK_HW_SLOT, orig)
        _ok(c, f'z0,{STUB_ADDR:x},2')

        if pc != STUB_ADDR:
            return False, f'expected PC {STUB_ADDR:#010x}, got {pc!r:#010x}'

        return True, f'orig_dispatcher={orig:#010x}  diverted_to={STUB_ADDR:#010x}'


def _resolve_qemu_env():
    """Set QEMU_BINARY / QEMU_BIOS from known fallback paths if not in env."""
    if 'QEMU_BINARY' not in os.environ:
        candidates = [
            ROOT / 'build/emulator/qemu/build/qemu-system-cskyv2',
            Path('/Users/kfinisterre/Documents/dm32_mi_research/dm32uv-qemu-work/qemu/build/qemu-system-cskyv2'),
            Path('/Users/kfinisterre/Documents/dm32_mi_research/emu/qemu/build/qemu-system-cskyv2'),
        ]
        for p in candidates:
            if p.exists():
                os.environ['QEMU_BINARY'] = str(p)
                break
        else:
            sys.exit('QEMU_BINARY not set and no default binary found')

    if 'QEMU_BIOS' not in os.environ:
        candidates = [
            ROOT / 'build/emulator/qemu/pc-bios',
            Path('/Users/kfinisterre/Documents/dm32_mi_research/dm32uv-qemu-work/qemu/pc-bios'),
            Path('/Users/kfinisterre/Documents/dm32_mi_research/emu/qemu/pc-bios'),
        ]
        for p in candidates:
            if p.is_dir():
                os.environ['QEMU_BIOS'] = str(p)
                break
        else:
            sys.exit('QEMU_BIOS not set and no default bios found')


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--images', type=Path, default=DEFAULT_IMAGES,
                    help='directory containing the 16 stock *.bin images')
    ap.add_argument('--logdir', type=Path,
                    default=Path('/private/tmp/trampoline-logs'),
                    help='directory for per-image QEMU logs')
    args = ap.parse_args()

    _resolve_qemu_env()

    provenance = json.loads((ROOT / 'firmware/stock-provenance.json').read_text())
    images = provenance.get('images', [])

    args.logdir.mkdir(parents=True, exist_ok=True)

    results = []
    for img_info in images:
        fname = img_info['file']
        label = fname.removesuffix('.bin') if fname.endswith('.bin') else fname

        # Prefer the per-version QEMU_ONLY_receiver.bin under debug-receivers/<label>/qemu/
        image_path = args.images / label / 'qemu' / 'QEMU_ONLY_receiver.bin'
        if not image_path.exists():
            # Fall back: image directly in the images directory (thd-format stock dumps)
            image_path = args.images / fname
        if not image_path.exists():
            results.append((label, None, f'image not found under {args.images}'))
            print(f'[SKIP] {label}: not found', flush=True)
            continue

        t0 = time.monotonic()
        try:
            passed, detail = test_one(image_path, args.logdir)
        except Exception as exc:
            passed, detail = False, f'EXCEPTION: {exc}'

        elapsed = time.monotonic() - t0
        status = 'PASS' if passed else 'FAIL'
        results.append((label, passed, detail))
        print(f'[{status}] {label}  ({elapsed:.1f}s)  {detail}', flush=True)

    n_pass = sum(1 for _, ok, _ in results if ok is True)
    n_fail = sum(1 for _, ok, _ in results if ok is False)
    n_skip = sum(1 for _, ok, _ in results if ok is None)
    total  = len(results)

    print(f'\n{n_pass}/{total} PASS  {n_fail} FAIL  {n_skip} SKIP')
    sys.exit(0 if n_fail == 0 and n_skip == 0 else 1)


if __name__ == '__main__':
    main()
