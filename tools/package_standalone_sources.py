#!/usr/bin/env python3
"""Collect the pinned build inputs and complete DM32 emulator source."""
import argparse,hashlib,json,os,shutil,subprocess,tarfile,tempfile
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--research',type=Path,required=True);a=p.parse_args()
r=Path(__file__).resolve().parents[1];research=a.research.resolve();out=r/'build/release/standalone';out.mkdir(parents=True,exist_ok=True)
for name,src in [('radiofoundry',r/'build/upstream-keys'),('freertos',r/'build/upstream-keys/third_party/FreeRTOS-Kernel')]:
 dest=out/(name+'.bundle')
 if not dest.exists():subprocess.run(['git','-C',str(src),'bundle','create',str(dest),'HEAD'],check=True)
q=research/'qemu';base=subprocess.check_output(['git','-C',str(q),'rev-parse','HEAD'],text=True).strip()
tracked=subprocess.check_output(['git','-C',str(q),'ls-files','-z']).split(b'\0');untracked=subprocess.check_output(['git','-C',str(q),'ls-files','--others','--exclude-standard','-z']).split(b'\0')
# Meson subprojects are fetched/ignored by the base QEMU checkout but are
# required when configure runs with downloads disabled.
extra=[]
for name in ('dtc','keycodemapdb','berkeley-softfloat-3','berkeley-testfloat-3'):
 sub=q/'subprojects'/name
 for f in sub.rglob('*'):
  if f.is_file() and '.git' not in f.relative_to(sub).parts:extra.append(os.fsencode(str(f.relative_to(q))))
patch=subprocess.check_output(['git','-C',str(q),'diff','--binary'])
for n in untracked:
 if n:
  z=subprocess.run(['git','diff','--no-index','--binary','--','/dev/null',os.fsdecode(n)],cwd=q,stdout=subprocess.PIPE)
  if z.returncode not in (0,1):raise RuntimeError(n)
  patch+=z.stdout
patch += (r/'tools/qemu-promiscuwu-voice.patch').read_bytes()
patch += (r/'tools/qemu-promiscuwu-audio.patch').read_bytes()
patch += (r/'tools/qemu-promiscuwu-voice-link.patch').read_bytes()
patch += (r/'tools/qemu-promiscuwu-flash-id.patch').read_bytes()
patch += (r/'tools/qemu-promiscuwu-dmo-sync.patch').read_bytes()
patch += (r/'tools/qemu-promiscuwu-control-crc.patch').read_bytes()
patch += (r/'tools/qemu-promiscuwu-sync-optin.patch').read_bytes()
(r/'tools/qemu-dm32-complete.patch').write_bytes(patch)
with tarfile.open(out/'qemu-dm32-source.tar.gz','w:gz',compresslevel=6) as t:
 for n in sorted(set(tracked+untracked+extra)):
  if n and (q/os.fsdecode(n)).is_file():
   source=r/'build/emulator/qemu'/os.fsdecode(n) if os.fsdecode(n) in ('hw/misc/dm32_sysreg.c','hw/misc/dm32_ssi.c','hw/csky/dm32.c') else q/os.fsdecode(n)
   t.add(source,arcname='qemu/'+os.fsdecode(n),recursive=False)
for src in [research/'local_evidence/binutils-2.43.1.tar.xz',research/'local_evidence/gcc-14.2.0.tar.xz',r/'build/newlib-4.5.0.20241231.tar.gz']:
 shutil.copy2(src,out/src.name)
fixtures=out/'fixtures';fixtures.mkdir(exist_ok=True)
for src,dst in [(research/'local_evidence/firmware-049/DM32.01.01.049.bin','DM32.01.01.049.bin'),(research/'local_evidence/releases/BaoFengMemoryCorruption-stock/firmware/dm32-01.01.049-emulator.bin','QEMU_ONLY_stock-049.bin'),(research/'local_evidence/persistent/private-codeplug-01/QEMU_ONLY_private_datachip.bin','QEMU_ONLY_bench-codeplug.bin')]:shutil.copy2(src,fixtures/dst)
shutil.copy2(research/'dm32uv-re/data/firmware/patching/progmem_stock_DP570UV_20260926_FULL.bin',fixtures/'DM32.00.01.048-full-stock.bin')
shutil.copy2(research/'local_evidence/releases/BaoFengMemoryCorruption-stock/lib/gdb_rsp.py',r/'tools/gdb_rsp.py')
manifest={'qemu_base_commit':base,'stock_corpus_commit':'d6ace9b07e14249c8543bd95f27941017070292f','stock_048_full_source':'https://github.com/awkaplan/dm32uv-re/blob/024a0a9ad269f725d24534d355b0f5c975ddb292/data/firmware/patching/progmem_stock_DP570UV_20260926_FULL.bin','files':{str(f.relative_to(out)):hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(out.rglob('*')) if f.is_file() and f.name!='SHA256.json'}}
(out/'SHA256.json').write_text(json.dumps(manifest,indent=2)+'\n')
print(out)
