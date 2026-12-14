#!/usr/bin/env python3
"""Run a stock PTT -> heard station -> moan test from two firmware files."""
import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', type=Path, default=ROOT/'build/upstream-fixed')
    p.add_argument('--stock', type=Path, required=True, help='Stock receiver vendor/application/full-flash .bin')
    p.add_argument('--uwu', type=Path, default=ROOT/'build/release/baofeng-promiscuwu-moan-dm32-049.bin')
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--port', type=int, default=41580)
    p.add_argument('--qemu', type=Path, default=ROOT/'build/emulator/qemu/build/qemu-system-cskyv2')
    p.add_argument('--auto', action='store_true', help='Unlock Auto moan before the stock PTT call')
    p.add_argument('--screenshots', action='store_true', help='Save color UI screenshots')
    p.add_argument('--mode', choices=['uwu','uwu-moan','moan','groan','uwu-groan','cps-uwu','cps-uwu-moan','cps-uwu-groan'], default='moan')
    a = p.parse_args()
    if a.auto and a.mode != 'moan':
        p.error('--auto requires --mode moan')
    a.out.mkdir(parents=True, exist_ok=False)
    fixture = ROOT/'build/release/standalone/fixtures'
    sender = a.out/'QEMU_ONLY_sender.bin'
    subprocess.run([sys.executable, str(ROOT/'tools/make_qemu_sender.py'),
        '--source', str(a.source), '--stock', str(fixture/'DM32.01.01.049.bin'),
        '--emulator-stock', str(fixture/'QEMU_ONLY_stock-049.bin'),
        '--application', str(a.uwu), '--out', str(sender)], check=True)
    return subprocess.run([sys.executable, str(ROOT/('tools/test_cps_uwu_pair.py' if a.mode.startswith('cps-') else 'tools/test_moan_header_first_pair.py')),
        '--source', str(a.source), '--sender', str(sender), '--stock', str(a.stock), '--qemu', str(a.qemu),
        '--ptt', '--mode',a.mode,'--port', str(a.port),
        '--out', str(a.out/'proof')]+([] if a.screenshots else ['--no-screenshots'])+(['--auto'] if a.auto else []), check=False).returncode

if __name__ == '__main__':
    raise SystemExit(main())
