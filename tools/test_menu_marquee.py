#!/usr/bin/env python3
"""Exercise and capture the real sender's selected-row marquee in QEMU."""
import argparse,json,os,socket,struct,subprocess,sys,time
from pathlib import Path
from PIL import Image,ImageChops
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',type=Path,required=True);p.add_argument('--sender',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=False);r=Path(__file__).resolve().parents[1];sys.path.insert(0,str(a.source.resolve()/'tools/rfoundry'));from rfoundry.debuglink import Link
import serial
with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
q=r/'build/emulator/qemu';env=dict(os.environ,DM32_ADC_CH2='0x2e0')
with (a.out/'qemu.log').open('w') as log:
 proc=subprocess.Popen([str(q/'build/qemu-system-cskyv2'),'-M','dm32','-cpu','ck803','-L',str(q/'pc-bios'),'-display','none','-monitor','none','-serial',f'tcp:127.0.0.1:{port},server,nowait','-kernel',str(a.sender.resolve())],env=env,stdout=log,stderr=log)
 try:
  time.sleep(9);d=Link.__new__(Link);d.s=serial.serial_for_url(f'socket://127.0.0.1:{port}',timeout=.05);d.timeout=3;d.seq=0x40
  try:
   def key(n):d.request(6,bytes([0,n,0,0]));time.sleep(.20)
   def status():return d.request(9,b'\x06')[5:].decode()
   def shot(name):
    info=d.request(5);w,h=struct.unpack_from('<HH',info);total=struct.unpack_from('<I',info,10)[0];raw=bytearray()
    while len(raw)<total:
     part=d.request(5,struct.pack('<IH',len(raw),1000));assert struct.unpack_from('<I',part,14)[0]==len(raw);raw+=part[18:]
    rgb=bytearray()
    for v, in struct.iter_unpack('<H',raw):rgb.extend(((v>>11)*255//31,((v>>5)&63)*255//63,(v&31)*255//31))
    im=Image.frombytes('RGB',(w,h),bytes(rgb));im.save(a.out/(name+'.png'));return im
   key(24)
   for _ in range(6):key(2)
   key(5);key(5)
   for _ in range(15):key(2)
   key(5);key(6);key(6);key(24)
   for _ in range(3):key(2)
   key(5)
   for _ in range(8):key(2)
   assert 'ui.screen=send-settings\n' in status() and 'ui.focus=8\n' in status()
   frames=[]
   for i in range(8):
    frames.append(shot('scroll-%02d'%i));time.sleep(.55)
   first=frames[0];ys=[y for y in range(first.height) if sum(1 for x in range(first.width) if (lambda c:c[0]>235 and 45<c[1]<115 and 95<c[2]<170)(first.getpixel((x,y))))>first.width//2];assert ys,'highlight not visible';box=(10,min(ys),230,max(ys)+1);changed=sum(ImageChops.difference(first.crop(box),im.crop(box)).getbbox() is not None for im in frames[1:]);assert changed>=2,changed
   key(1);key(2);reset=shot('scroll-reset');assert 'ui.focus=8\n' in status()
   frames[0].save(a.out/'selected-row-scroll.gif',save_all=True,append_images=frames[1:],duration=650,loop=0)
   result={'passed':True,'sender_version':d.version(),'selected_row_box':box,'different_selected_row_frames':changed,'selection_reset':True};(a.out/'result.json').write_text(json.dumps(result,indent=2)+'\n');print('Selected-row motion and navigation reset: PASS')
  finally:d.close()
 finally:proc.terminate();proc.wait(10)
