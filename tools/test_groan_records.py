#!/usr/bin/env python3
"""Replay an exact captured Groan pass through a stock receiver's real RX handler."""
import argparse,hashlib,json,os,socket,time
from pathlib import Path
from prepare_matrix_image import prepare
from qemu_runtime import machine,word,read_pc,read_mem,freeport
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--stock',type=Path,required=True);p.add_argument('--records',type=Path,required=True);p.add_argument('--passes',type=int,default=1);p.add_argument('--out',type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=False);r=Path(__file__).resolve().parents[1];q=r/'build/emulator/qemu';os.environ.update(QEMU_BINARY=str(q/'build/qemu-system-cskyv2'),QEMU_BIOS=str(q/'pc-bios'));im=a.out/'QEMU_ONLY_receiver.bin';receipt=prepare(a.stock,im);sym=receipt['profile']['symbols'];port=freeport();raw=a.records.read_bytes();frames=[raw[i:i+36] for i in range(0,len(raw),36)];headers=[i for i,f in enumerate(frames) if f[10]==6];assert len(headers)>=a.passes;frames=frames[:headers[a.passes-1]+1+(frames[headers[a.passes-1]][20]&0x7f)]
def state(c):return dict(pc=read_pc(c)[0],tick=word(c,sym['os.tick']['address']),counter=word(c,sym['dmr.counter']['address']),idle=word(c,sym['os.idle_hook']['address']),led_count=word(c,0x56100),gpio=word(c,0x14100000))
env={'DM32_ADC_CH2':'0x2e0','DM32_SPINOR':r/'build/release/standalone/fixtures/QEMU_ONLY_bench-codeplug.bin','DM32_DMR_LINK_BIND':port,'DM32_DMR_LINK_PEER':port+1}
with machine(im,a.out/'qemu.log',env) as (c,_):
 c.send_packet('c');time.sleep(7);c.sock.sendall(b'\x03');c.read_packet();before=state(c);c.send_packet('c')
 with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
  for f in frames:sock.sendto(f,('127.0.0.1',port));time.sleep(.06)
 time.sleep(2);c.sock.sendall(b'\x03');c.read_packet();samples=[]
 for _ in range(12):
  samples.append(state(c));c.send_packet('c');time.sleep(.35);c.sock.sendall(b'\x03');c.read_packet()
 result={'stock':a.stock.name,'record_sha256':hashlib.sha256(raw).hexdigest(),'frames':len(frames),'before':before,'samples':samples};result['passed']=samples[-1]['tick']!=samples[0]['tick'] and samples[-1]['led_count']>samples[0]['led_count'] and {1,2}<={x['gpio']&3 for x in samples};(a.out/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
raise SystemExit(0 if result['passed'] else 1)
