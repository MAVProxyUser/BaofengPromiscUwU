#!/usr/bin/env python3
"""Boot a derived read-only receiver in QEMU and verify DBG2 and recovery."""
import argparse,hashlib,json,os,struct,time
from pathlib import Path
from prepare_matrix_image import prepare
from qemu_runtime import machine,read_pc
from dbg2_client import Link,Dbg
R=Path(__file__).resolve().parents[1]
def test(stock,derived):
 m=json.loads((derived/'manifest.json').read_text());out=derived/'qemu';out.mkdir(exist_ok=True);path=out/'QEMU_ONLY_receiver.bin';receipt=prepare(stock,path);raw=bytearray(path.read_bytes());app=(derived/'receiver-application.bin').read_bytes();raw[0xc000:0xe8000]=app
 for change in receipt['compatibility_changes']:
  i=int(change['offset'],16);before=bytes.fromhex(change['before']);after=bytes.fromhex(change['after']);assert raw[i:i+len(before)]==before;raw[i:i+len(after)]=after
 path.write_bytes(raw);os.environ.update(QEMU_BINARY=str(R/'build/emulator/qemu/build/qemu-system-cskyv2'),QEMU_BIOS=str(R/'build/emulator/qemu/pc-bios'))
 # The strict QEMU watchdog treats LOAD_L as read-only; accelerate its
 # documented counter clock so the real reset routine completes promptly.
 env={'DM32_WDT_HZ':'4294967295','DM32_SPINOR':R/'build/emulator/local_evidence/persistent/private-codeplug-01/QEMU_ONLY_private_datachip.bin'}
 with machine(path,out/'receiver.log',env) as (c,uart):
  c.send_packet('c');time.sleep(3);link=Link('socket://127.0.0.1:'+str(uart),timeout=3,retries=2);d=Dbg(link,chunk=32)
  try:
   assert d.ping()==b'UCOS-DBG1';info=d.info();assert info['build_id']==m['build_id'];regs=d.regs();trace=d.readw(m['trace_address'],8);assert trace[0]==0x32585254;first=d.readw(m['layout']['T_OSTICKCTR'],1)[0];time.sleep(.2);second=d.readw(m['layout']['T_OSTICKCTR'],1)[0];assert first!=second;d.reset();time.sleep(3);assert d.ping()==b'UCOS-DBG1';reset_info=d.info();assert reset_info['reset_count']>info['reset_count'];status,payload=link.xfer(0x5f,struct.pack('<I',0x544f4f42),retry=False);assert status==0
   time.sleep(.2);c.sock.sendall(b'\x03');c.read_packet();pc=read_pc(c)[0]
   result={'stock':m['stock_version'],'stock_sha256':m['stock_sha256'],'application_sha256':m['application_sha256'],'info':info,'regs':regs,'trace':trace,'ticks':[first,second],'reset_watchdog_clock_hz':4294967295,'reset_info':reset_info,'loader_status':status,'loader_pc':pc,'passed':True}
  finally:link.close()
 (out/'result.json').write_text(json.dumps(result,indent=2)+'\n');return result
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--stock',type=Path,required=True);p.add_argument('--derived',type=Path,required=True);a=p.parse_args();print(json.dumps(test(a.stock,a.derived),indent=2))
