#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Kevin Finisterre
"""Make the emulator-only full-flash sender from the built application and local stock codec."""
import argparse
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', type=Path, required=True)
    p.add_argument('--stock', type=Path, required=True, help='Vendor .049 firmware file')
    p.add_argument('--emulator-stock', type=Path, required=True, help='Stock .049 full emulator image')
    p.add_argument('--application', type=Path, required=True,
                   help='PromiscUwU application, codec-bearing application, vendor update, or full emulator image')
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    if not a.out.name.startswith('QEMU_ONLY_'):
        p.error('--out filename must begin QEMU_ONLY_')
    image = bytearray(a.emulator_stock.read_bytes())
    if len(image) != 0x100000:
        p.error('expected a 1 MiB full emulator image')
    supplied = a.application.read_bytes()
    if supplied.startswith(b'BFUV32-V2'):
        supplied = supplied[0x100:]
    elif len(supplied) == 0x100000:
        supplied = supplied[0xc000:]
    if not supplied.startswith(bytes.fromhex('80c02070171000c02064')):
        p.error('input does not have the PromiscUwU/RadioFoundry startup signature')
    sys.path.insert(0, str(a.source.resolve() / 'tools/rfoundry'))
    from rfoundry import boards
    board = boards.BOARDS['dm32']
    codec_off = board.codec_slot[0] - board.app_base
    if supplied[codec_off:codec_off+4] == b'DDRC':
        app = supplied
    else:
        with tempfile.TemporaryDirectory(prefix='promisc-codec-') as tmp:
            raw = Path(tmp) / 'application.bin'
            merged = Path(tmp) / 'application-codec.bin'
            raw.write_bytes(supplied)
            subprocess.run([sys.executable, str(a.source / 'tools/hrc7000_codec.py'), '--board', 'dm32',
                            '--stock', str(a.stock), '--image', str(raw), '--output', str(merged)], check=True)
            app = merged.read_bytes()
    if not app or len(app) > len(image) - 0xc000:
        p.error('merged application exceeds DM32 flash')
    image[0xc000:0xc000 + len(app)] = app
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_bytes(image)
    print(f'{a.out}: {len(image)} bytes, sha256 {hashlib.sha256(image).hexdigest()}')

if __name__ == '__main__':
    main()
