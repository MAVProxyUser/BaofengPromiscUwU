#!/usr/bin/env python3
"""Exercise cancellable first-use authorization in the real QEMU sender UI."""
import argparse,hashlib,json,os,shutil,struct,subprocess,time
from pathlib import Path
from bench_stock_control import Sender
from qemu_runtime import freeport
R=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',type=Path,required=True);p.add_argument('--sender',type=Path,required=True);p.add_argument('--elf',type=Path,required=True);p.add_argument('--qemu',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=False)
codeplug=a.out/'QEMU_ONLY_codeplug.bin';shutil.copy2(R/'build/release/standalone/fixtures/QEMU_ONLY_bench-codeplug.bin',codeplug)
port=freeport();capture=a.out/'sender-bursts.jsonl';env=dict(os.environ,DM32_ADC_CH2='0x2e0',DM32_SPINOR=str(codeplug.resolve()),DM32_PCM_CLOCK='1',DM32_BURST_CAPTURE=str(capture.resolve()),DM32_DMR_LINK_BIND=str(freeport()),DM32_DMR_LINK_PEER=str(freeport()))
def emitted():return capture.exists() and bool(capture.read_text().strip())
with (a.out/'qemu.log').open('w') as log:
 proc=subprocess.Popen([str(a.qemu.resolve()),'-M','dm32','-cpu','ck803','-L',str(R/'build/emulator/qemu/pc-bios'),'-display','none','-monitor','none','-serial',f'tcp:127.0.0.1:{port},server,nowait','-kernel',str(a.sender.resolve())],env=env,stdout=log,stderr=log)
 try:
  time.sleep(9);d=Sender('socket://127.0.0.1:'+str(port),a.source,a.elf);checks={}
  try:
   d.limit();d.scan(False);d.menu(5);d.key(5);assert d.view(6)['ui.screen']=='sender-unlock';d.key(6);assert d.number('auto_moan')==0 and not emitted();checks['auto_cancel']=True
   d.auto(True);assert d.number('auto_moan')==1;d.auto(False);checks['auto_unlock']=True
   def request():d.d.request(0x0e,b'\x70'+struct.pack('<BIIBBI',3,123,1,1,1,145525000));time.sleep(.3)
   request();assert d.view(6)['ui.screen']=='sender-unlock';d.screenshot(a.out/'password-prompt.png');assert not emitted();d.key(6);assert not emitted();checks['send_cancel']=True
   request();d.key(10);d.key(5);assert d.view(6)['ui.screen']=='sender-unlock' and not emitted();checks['wrong_password']=True
   for digit in str(d.password['radio_groan_request']['decimal']):d.key(9+int(digit))
   d.screenshot(a.out/'password-entered.png');d.key(5);assert d.view(6)['ui.screen']!='sender-unlock'
   deadline=time.monotonic()+35
   while not emitted() and time.monotonic()<deadline:time.sleep(.2)
   assert emitted();checks['send_resume']=True
   result={'passed':all(checks.values()),'checks':checks,'sender_sha256':hashlib.sha256(a.sender.read_bytes()).hexdigest(),'version':d.d.version()};(a.out/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
  finally:d.close()
 finally:proc.terminate();proc.wait(10)
