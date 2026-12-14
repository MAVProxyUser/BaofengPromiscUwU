#!/usr/bin/env python3
"""Replay genuine captured modem records and recover the crash over DBG2."""
import argparse,hashlib,json,os,socket,time
from pathlib import Path
from qemu_runtime import machine,freeport
from dbg2_client import Link,Dbg,decode_record
R=Path(__file__).resolve().parents[1]
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--derived',type=Path,required=True);p.add_argument('--records',type=Path,required=True);a=p.parse_args();m=json.loads((a.derived/'manifest.json').read_text());out=a.derived/'qemu-crash';out.mkdir(exist_ok=True);raw=a.records.read_bytes();assert raw and len(raw)%36==0;b=freeport();os.environ.update(QEMU_BINARY=str(R/'build/emulator/qemu/build/qemu-system-cskyv2'),QEMU_BIOS=str(R/'build/emulator/qemu/pc-bios'));env={'DM32_SPINOR':R/'build/emulator/local_evidence/persistent/private-codeplug-01/QEMU_ONLY_private_datachip.bin','DM32_DMR_LINK_BIND':b,'DM32_DMR_LINK_PEER':freeport()}
 with machine(a.derived/'qemu/QEMU_ONLY_receiver.bin',out/'receiver.log',env) as (c,uart):
  c.send_packet('c');time.sleep(3);l=Link('socket://127.0.0.1:'+str(uart),timeout=3,retries=3);d=Dbg(l,chunk=32)
  try:
   assert d.info()['build_id']==m['build_id'];before=d.readw(m['layout']['T_OSTICKCTR'],1)[0]
   with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:
    for i in range(0,len(raw),36):s.sendto(raw[i:i+36],('127.0.0.1',b));time.sleep(.06)
   time.sleep(1);trace=d.readw(m['trace_address'],m.get('trace_words',8));tick=d.readw(m['layout']['T_OSTICKCTR'],1)[0];regs=d.regs();f=d.fault_get();fault=decode_record(f) if f else None;time.sleep(.3);later=d.readw(m['layout']['T_OSTICKCTR'],1)[0];r={'stock_version':m['stock_version'],'stock_sha256':m['stock_sha256'],'application_sha256':m['application_sha256'],'records_sha256':hashlib.sha256(raw).hexdigest(),'trace':trace,'ticks':[before,tick,later],'regs':regs,'fault':fault,'passed':bool(fault and fault['crc_ok'] and tick==later and trace[2]>=82 and (len(trace)<90 or (trace[34]>=1 and trace[38]>=82 and trace[79]>=1)))}
   if m.get('rx_ring'):
    from read_rx_trace import read_trace,save_report
    d.chunk=256;ring,ring_raw=read_trace(d,m);save_report(ring,ring_raw,out/'rx-trace.json')
    assert any(x['type']==6 and x['header_called'] and x['header_crc_ok'] for x in ring['records'])
    assert any(x['block_called'] and not x['returned'] for x in ring['records'])
  finally:l.close()
 (out/'result.json').write_text(json.dumps(r,indent=2)+'\n');print(m['stock_version'],r['passed'],trace,flush=True);return 0 if r['passed'] else 1
if __name__=='__main__':raise SystemExit(main())
