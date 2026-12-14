#!/usr/bin/env python3
"""Exercise the physical-walk control client against an actual QEMU sender."""
import argparse,json,os,shutil,subprocess,time
from pathlib import Path
from qemu_runtime import freeport
from bench_stock_control import Sender
from fetch_stock_images import ROOT

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',type=Path,required=True);p.add_argument('--sender',type=Path,required=True);p.add_argument('--qemu',type=Path,required=True);p.add_argument('--elf',type=Path,default=ROOT/'build/release/baofeng-promiscuwu.elf');p.add_argument('--out',type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=False)
 fixture=a.out/'QEMU_ONLY_codeplug.bin';shutil.copy2(ROOT/'build/release/standalone/fixtures/QEMU_ONLY_bench-codeplug.bin',fixture)
 # The current WDT model keeps OT_LOAD_L read-only. Its documented clock
 # override makes the guest's normal watchdog reboot finish within this test.
 port=freeport();url='socket://127.0.0.1:'+str(port);env=dict(os.environ,DM32_ADC_CH2='0x2e0',DM32_WDT_HZ='4294967295',DM32_SPINOR=str(fixture.resolve()))
 with (a.out/'qemu.log').open('w') as log:
  proc=subprocess.Popen([str(a.qemu.resolve()),'-M','dm32','-cpu','ck803','-L',str(ROOT/'build/emulator/qemu/pc-bios'),'-display','none','-monitor','none','-serial',f'tcp:127.0.0.1:{port},server,nowait','-kernel',str(a.sender.resolve())],env=env,stdout=log,stderr=log)
  try:
   time.sleep(9);d=Sender(url,a.source,a.elf)
   try:
    before=d.state();d.limit();d.scan(False);identity=d.distinct_source(int(before['dmr']['dmr.own_id']));assert identity['changed'];d.auto(True);d.scan(True);assert d.number('auto_moan')==1;d.groan_version(7);assert d.number('groan_profile')==7;d.auto(False);d.scan(False);d.screenshot(a.out/'settings.png');after=d.state();reply=d.reboot()
   finally:d.close()
   time.sleep(6);d=Sender(url,a.source,a.elf)
   try:rebooted=d.state();assert not rebooted['state']['auto_moan'];assert rebooted['state']['groan_profile']==7;assert int(rebooted['version']['uptime_ms'])<int(after['version']['uptime_ms'])
   finally:d.close()
   (a.out/'result.json').write_text(json.dumps({'passed':True,'before':before,'source_identity':identity,'after':after,'reboot_reply':reply,'rebooted':rebooted},indent=2)+'\n');print('Bench control client: PASS',flush=True)
  finally:proc.terminate();proc.wait(10)
if __name__=='__main__':main()
