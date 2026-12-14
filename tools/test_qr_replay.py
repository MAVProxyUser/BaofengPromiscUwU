#!/usr/bin/env python3
"""Read-only per-message diagnosis of a real sender's QR modem capture."""
import argparse,json,hashlib,os,socket,struct,time
from pathlib import Path
from qemu_runtime import machine,word,read_mem,read_pc
from prepare_matrix_image import prepare
R=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--stock',type=Path,required=True);p.add_argument('--derived',type=Path);p.add_argument('--records',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--qemu',type=Path,default=R/'build/emulator/qemu/build-voice/qemu-system-cskyv2');p.add_argument('--port',type=int,default=42600);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=False);receipt=prepare(a.stock,a.out/'QEMU_ONLY_receiver.bin');sy={k:v['address'] for k,v in receipt['profile']['symbols'].items() if 'address' in v};stem=receipt['stock_version']+'-'+receipt['stock_sha256'][:12];bundle=R/'payloads/qr-code'/stem;m=json.loads((bundle/'manifest.json').read_text());raw=a.records.read_bytes();frames=[raw[i:i+36] for i in range(0,len(raw),36)];frames=[f for f in frames if f[10] in (3,6,7)];assert len(frames)==390*len(m['messages']);os.environ.update(QEMU_BINARY=str(a.qemu.resolve()),QEMU_BIOS=str(R/'build/emulator/qemu/pc-bios'));rows=[]
def pause(c,seconds):c.send_packet('c');time.sleep(seconds);c.sock.sendall(b'\x03');c.read_packet()
with machine(a.derived/'qemu/QEMU_ONLY_receiver.bin' if a.derived else a.out/'QEMU_ONLY_receiver.bin',a.out/'receiver.log',{'DM32_SPINOR':R/'build/release/standalone/fixtures/QEMU_ONLY_bench-codeplug.bin','DM32_DMR_LINK_BIND':a.port,'DM32_DMR_LINK_PEER':a.port+1,'DM32_GRAMDUMP':a.out.resolve()/'receiver.rgb565','DM32_MODEM_LOG':a.out.resolve()/'receiver-modem.log'}) as (c,_),socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
 pause(c,7)
 for index,name in enumerate(m['messages']):
  plan=json.loads((bundle/name/'plan.json').read_text());c.send_packet('c')
  for f in frames[index*390:(index+1)*390]:sock.sendto(f,('127.0.0.1',a.port));time.sleep(.06)
  time.sleep(1);c.sock.sendall(b'\x03');c.read_packet();row={'message':name,'pc':read_pc(c)[0],'counter':word(c,sy['dmr.counter']),'idle':word(c,sy['os.idle_hook'])}
  if 'screen_load' in plan:
   q=plan['screen_load'];got=read_mem(c,q['address'],q['length']);row.update(sha256=hashlib.sha256(got).hexdigest(),expected=q['sha256']);row['passed']=row['sha256']==row['expected'];(a.out/(name+'-received.bin')).write_bytes(got)
  elif 'qr_cps_marker' in plan:
   q=plan['qr_cps_marker'];row['passed']=word(c,q['tx_slot'])==q['resident']
  else:
   q=plan['qr_payload'];pause(c,12);row.update(idle=word(c,sy['os.idle_hook']),draws=word(c,q['draw_count']),image_hash=word(c,q['observed_hash']));row['passed']=row['idle']==q['poll'] and row['draws']>0 and row['image_hash']==q['image_fnv']
  row['stage_hex']=read_mem(c,plan['staged_address'],len(bytes.fromhex(plan['staged_hex']))).hex();row['stage_matches']=row['stage_hex']==plan['staged_hex']
  if a.derived and 'screen_load' in plan:
   from read_rx_trace import read_trace
   class Observer:
    def peek(self,address,size):return read_mem(c,address,size)
    def readw(self,address,count):return struct.unpack('<'+'I'*count,self.peek(address,count*4))
   trace,trace_raw=read_trace(Observer(),json.loads((a.derived/'manifest.json').read_text()));(a.out/(name+'-trace.json')).write_text(json.dumps(trace,indent=2)+'\n')
  rows.append(row);(a.out/'result.json').write_text(json.dumps({'records_sha256':hashlib.sha256(raw).hexdigest(),'rows':rows,'passed':len(rows)==len(m['messages']) and all(x['passed'] for x in rows)},indent=2)+'\n');print(row,flush=True)
  if not row['passed']:break
  pause(c,1)
