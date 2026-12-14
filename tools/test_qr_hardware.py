#!/usr/bin/env python3
"""Finite repository-artwork QR trial; confirm through gated ordinary CPS."""
import argparse,hashlib,json,struct,time
from pathlib import Path
from types import SimpleNamespace
from bench_stock_control import Sender
from test_hardware_stock_matrix import Campaign,write_json
from cps_uwu_client import Port,FLAG,STOCK,reset_stock,query_stock

R=Path(__file__).resolve().parents[1]
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--sender-port',required=True);p.add_argument('--receiver-port',required=True);p.add_argument('--source',type=Path,required=True);p.add_argument('--elf',type=Path,required=True);p.add_argument('--derived',type=Path);p.add_argument('--mode',choices=['qr-code','uwu-qr-code'],default='qr-code');p.add_argument('--version',default='DM32.01.01.049');p.add_argument('--id',type=int,default=123);p.add_argument('--frequency',type=int,choices=[144125000,145525000],default=145525000);p.add_argument('--cc',type=int,default=1);p.add_argument('--slot',type=int,choices=[1,2],default=1);p.add_argument('--power',type=int,choices=range(5),default=4,help='Sender power index; H=4 on the conducted attenuated bench');p.add_argument('--out',type=Path,required=True);p.add_argument('--allow-rf',action='store_true');a=p.parse_args()
 if not a.allow_rf or a.sender_port==a.receiver_port:p.error('distinct ports and --allow-rf required')
 a.out.mkdir(parents=True,exist_ok=False);result={'mode':a.mode,'receiver_memory_writes':False,'stock_version':a.version,'expected_reply_hex':FLAG.hex()}
 c=None;m=None
 if a.derived:
  m=json.loads((a.derived/'manifest.json').read_text());assert m['stock_version']==a.version
  assert hashlib.sha256((a.derived/'receiver-application.bin').read_bytes()).hexdigest()==m['application_sha256']
  for name in ('qemu','qemu-crash','qemu-groan'):assert json.loads((a.derived/name/'result.json').read_text())['passed']
  c=Campaign.__new__(Campaign);c.a=SimpleNamespace(receiver_port=a.receiver_port,sender_port=a.sender_port,source=a.source,sender_elf=a.elf,out=a.out);c.profiles={j['sha256']:j for p in (R/'build/release/standalone/profiles').glob('*.json') for j in [json.loads(p.read_text())]}
  result.update(stock_sha256=m['stock_sha256'],receiver_application_sha256=m['application_sha256'])
 setup=Campaign.__new__(Campaign);setup.a=SimpleNamespace(receiver_port=a.receiver_port,sender_port=a.sender_port,source=a.source,sender_elf=a.elf,out=a.out);setup.sender_groan_setup(a.version)
 sender=Sender(a.sender_port,a.source,a.elf)
 try:
  result['sender_version']=sender.d.version();sender.limit();sender.auto(False);sender.scan(False);result['power']=sender.tune_bench(a.frequency,a.cc,a.slot,a.power);result['source_identity']=sender.distinct_source(a.id)
  import re
  names=re.findall(r'"(DM32[^" ]+)"',(a.source/'core/radio/groan_records.h').read_text().splitlines()[2]);sender.groan_version(names.index(a.version))
  if c:
   result['reset']=c.reset(m);result['before']=c.snapshot(m,a.out/'before.json');assert result['before']['frequency_hz']==a.frequency and result['before']['own_id']==a.id and result['before']['counter']==0
  else:
   port=Port(a.receiver_port)
   try:result['stock_reset']=reset_stock(port,boot_wait=6);result['reset_reply_hex']=result['stock_reset']['response_hex']
   finally:port.close()
   assert result['stock_reset']['ack'],'Stock PROGRAM handshake did not complete; no payload sent'
  write_json(a.out/'result.json',result)
  sender.d.request(0x0e,bytes([0x70])+struct.pack('<BIIBBI',8 if a.mode=='qr-code' else 9,a.id,1,a.cc,a.slot,a.frequency));print('Finite '+a.mode+' artwork batch queued.',flush=True);time.sleep(360)
  result['sender_after']=sender.state()
 finally:sender.close()
 if c:
  result['after']=c.snapshot(m,a.out/'after.json');write_json(a.out/'result.json',result)
  link,dbg=c.connect()
  try:
   profile=c.profiles[m['stock_sha256']];result['cps_tx']=dbg.readw(profile['symbols']['cps.tx_slot']['address'],1)[0]
   bundle=R/'payloads/qr-code'/(m['stock_version']+'-'+m['stock_sha256'][:12]);qr=json.loads((bundle/'manifest.json').read_text())['layout'];result['qr_draws']=dbg.readw(qr['draw_count'],1)[0];result['qr_image_hash']=dbg.readw(qr['observed_hash'],1)[0];received=bytearray()
   for offset in range(0,qr['compressed_bytes'],128):received+=dbg.peek(qr['compressed_address']+offset,min(128,qr['compressed_bytes']-offset))
   (a.out/'received-artwork-lzss.bin').write_bytes(received);result['compressed_sha256']=hashlib.sha256(received).hexdigest();result['artwork_source_sha256']=qr['source_sha256'];result['memory_checks_passed']=result['qr_draws']>0 and result['qr_image_hash']==qr['image_fnv'] and result['compressed_sha256']==qr['compressed_sha256']
   if m.get('rx_ring'):
    from read_rx_trace import read_trace,save_report
    dbg.chunk=256;ring,raw=read_trace(dbg,m);save_report(ring,raw,a.out/'rx-trace.json');result['rx_trace']=ring['summary']
   from dbg2_client import DbgError
   try:dbg.quiet(1800);result['dbg2_quiet_ticks']=1800
   except DbgError as e:result['dbg2_quiet_error']=str(e)
  finally:link.close()
 port=Port(a.receiver_port)
 try:
  attempts=[];reply=b'';time.sleep(.8)
  for _ in range(2):
   reply=query_stock(port);attempts.append(reply.hex())
   if reply:break
   time.sleep(.3)
  result['query_attempts_hex']=attempts
 finally:port.close()
 result['reply_hex']=reply.hex();result['passed']=reply==FLAG and result.get('memory_checks_passed',True);write_json(a.out/'result.json',result);print(json.dumps(result,indent=2));return 0 if result['passed'] else 1
if __name__=='__main__':raise SystemExit(main())
