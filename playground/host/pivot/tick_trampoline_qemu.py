#!/usr/bin/env python3
"""Single-image tick-trampoline proof: HW slot 0x10084 universal write.

One firmware image, one write, one tick.  Used for interactive debugging or
to confirm the technique on a single image before running the full matrix.

Usage:
    QEMU_BINARY=... QEMU_BIOS=... python3 tick_trampoline_qemu.py <image.bin>
    python3 tick_trampoline_qemu.py /path/to/DM32.01.01.049-03107b6f600e.bin
"""
import os
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'tools'))

from gdb_rsp import read_pc, parse_g_reply
from qemu_runtime import machine, word

TICK_HW_SLOT = 0x00010084
STUB_ADDR    = 0x00020000


def _ok(c, cmd):
    r = c.command(cmd)
    if r != 'OK':
        raise RuntimeError(f'{cmd[:40]!r} -> {r!r}')


def _putword(c, addr, val):
    _ok(c, f'M{addr:x},4:' + struct.pack('<I', val & 0xFFFFFFFF).hex())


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
    if 'QEMU_BIOS' not in os.environ:
        for p in [
            ROOT / 'build/emulator/qemu/pc-bios',
            Path('/Users/kfinisterre/Documents/dm32_mi_research/dm32uv-qemu-work/qemu/pc-bios'),
            Path('/Users/kfinisterre/Documents/dm32_mi_research/emu/qemu/pc-bios'),
        ]:
            if p.is_dir():
                os.environ['QEMU_BIOS'] = str(p)
                break


def run(image_path: Path) -> bool:
    logfile = image_path.parent / (image_path.stem + '-trampoline.log')
    print(f'image:   {image_path.name}')
    print(f'log:     {logfile}')
    with machine(image_path, logfile) as (c, _serial):
        orig = word(c, TICK_HW_SLOT)
        print(f'0x{TICK_HW_SLOT:08x} before: {orig:#010x}  (original dispatcher)')

        _ok(c, f'Z0,{STUB_ADDR:x},2')
        _putword(c, TICK_HW_SLOT, STUB_ADDR)
        print(f'0x{TICK_HW_SLOT:08x} after:  {STUB_ADDR:#010x}  (sentinel)')

        saved = c.sock.gettimeout()
        c.sock.settimeout(5)
        try:
            stop = c.command('c')
        except TimeoutError:
            print('FAIL: timeout — tick did not divert within 5 s')
            return False
        finally:
            c.sock.settimeout(saved)

        pc, method = read_pc(c)
        regs = parse_g_reply(c.command('g'))
        psr_vec = (regs.get('psr') or 0) >> 16 & 0xFF

        _putword(c, TICK_HW_SLOT, orig)
        _ok(c, f'z0,{STUB_ADDR:x},2')

        print(f'stop:    {stop!r}')
        print(f'PC:      {pc:#010x}  (via {method})')
        print(f'PSR_VEC: {psr_vec}  (expect 33 = 0x21)')

        if pc != STUB_ADDR:
            print(f'FAIL: expected {STUB_ADDR:#010x}, got {pc!r}')
            return False

        print('PASS: tick diverted to sentinel')
        return True


def main():
    _resolve_qemu_env()
    if len(sys.argv) != 2:
        sys.exit(f'usage: {sys.argv[0]} <image.bin>')
    image_path = Path(sys.argv[1])
    if not image_path.exists():
        sys.exit(f'not found: {image_path}')
    sys.exit(0 if run(image_path) else 1)


if __name__ == '__main__':
    main()
