#!/usr/bin/env python3
"""Unpack the archived inputs without downloading project source."""
import argparse,hashlib,json,shutil,subprocess,tarfile
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--build-qemu',action='store_true');a=p.parse_args()
r=Path(__file__).resolve().parents[1];s=r/'build/release/standalone';e=r/'build/emulator'
manifest=json.loads((s/'SHA256.json').read_text())
for name,h in manifest['files'].items():
 if hashlib.sha256((s/name).read_bytes()).hexdigest()!=h:raise SystemExit('hash mismatch: '+name)
e.mkdir(parents=True,exist_ok=True)
if not (e/'qemu/configure').exists():
 with tarfile.open(s/'qemu-dm32-source.tar.gz') as t:t.extractall(e,filter='data')
for origin,target in [('QEMU_ONLY_stock-049.bin','local_evidence/releases/BaoFengMemoryCorruption-stock/firmware/dm32-01.01.049-emulator.bin'),('QEMU_ONLY_bench-codeplug.bin','local_evidence/persistent/private-codeplug-01/QEMU_ONLY_private_datachip.bin')]:
 d=e/target;d.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(s/'fixtures'/origin,d)
if a.build_qemu:
 b=e/'qemu/build';b.mkdir(exist_ok=True)
 subprocess.run(['../configure','--target-list=cskyv2-softmmu','--disable-docs','--disable-download','--enable-fdt=internal','--extra-cflags=-Wno-unused-function -Wno-parentheses-equality'],cwd=b,check=True)
 subprocess.run(['make','-j4'],cwd=b,check=True)
print('Prepared',e)
