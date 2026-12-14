#!/usr/bin/env python3
"""One hash-bound, front-panel Moan test against the connected DBG2 receiver."""
import argparse, hashlib, json, struct, time
from pathlib import Path
from types import SimpleNamespace
from bench_stock_control import Sender
from test_hardware_stock_matrix import Campaign, prove_moan, write_json

R=Path(__file__).resolve().parents[1]
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--sender-port',required=True);p.add_argument('--receiver-port',required=True);p.add_argument('--source',type=Path,required=True);p.add_argument('--derived',type=Path,required=True);p.add_argument('--elf',type=Path,default=R/'build/release/baofeng-promiscuwu.elf');p.add_argument('--out',type=Path,required=True);p.add_argument('--mode',choices=['moan','groan','cps-uwu-groan'],default='moan');p.add_argument('--direct',action='store_true');p.add_argument('--allow-rf',action='store_true');a=p.parse_args()
 if not a.allow_rf or a.sender_port==a.receiver_port:p.error('Distinct ports and --allow-rf required')
 a.out.mkdir(parents=True,exist_ok=False);m=json.loads((a.derived/'manifest.json').read_text());q=json.loads((a.derived/'qemu/result.json').read_text());assert q['passed'] and q['application_sha256']==m['application_sha256']==hashlib.sha256((a.derived/'receiver-application.bin').read_bytes()).hexdigest()
 c=Campaign.__new__(Campaign);c.a=SimpleNamespace(receiver_port=a.receiver_port,sender_port=a.sender_port,source=a.source,sender_elf=a.elf,out=a.out);c.profiles={j['sha256']:j for x in (R/'build/release/standalone/profiles').glob('*.json') for j in [json.loads(x.read_text())]}
 result={'stock_version':m['stock_version'],'stock_sha256':m['stock_sha256'],'receiver_application_sha256':m['application_sha256'],'receiver_memory_writes':False,'workflow':'physical sender heard-list menu'}
 if 'groan' in a.mode:c.sender_groan_setup(m['stock_version'])
 result['reset']=c.reset(m);before=c.snapshot(m,a.out/'before.json');result['before']=before;assert before['frequency_hz'] in (144125000,145525000) and before['counter']==0
 sender=Sender(a.sender_port,a.source,a.elf)
 try:
  result['sender_version']=sender.d.version();sender.limit();sender.auto(False)
  if not a.direct:sender.scan(False)
  result['source_identity']=sender.distinct_source(before['own_id'])
  if 'groan' in a.mode:
   import re
   names=re.findall(r'"(DM32[^" ]+)"',(a.source/'core/radio/groan_records.h').read_text().splitlines()[2]);wanted=names.index(m['stock_version'])
   if sender.number('groan_profile')!=wanted:sender.groan_version(wanted)
   assert sender.number('groan_profile')==wanted
  if a.direct:result['workflow']='normal serial '+a.mode+' request';result['settings']=[before['frequency_hz'],before['cc'],1,before['own_id'],1]
  else:result['settings']=list(sender.prepare_heard(a.mode,before['own_id'],before['frequency_hz'],before['cc'],1))
  write_json(a.out/'result.json',result)
  if a.direct:sender.d.request(0x0e,bytes([0x70])+struct.pack('<BIIBBI',2 if a.mode=='moan' else 7 if a.mode=='cps-uwu-groan' else 3,before['own_id'],1,before['cc'],1,before['frequency_hz']))
  else:sender.fire_prepared()
  print(a.mode+' queued through '+result['workflow']+'.',flush=True);time.sleep(70 if a.mode=='cps-uwu-groan' else 42);result['sender_after']=sender.state()
 finally:sender.close()
 after=c.snapshot(m,a.out/'after.json');time.sleep(1);later=c.snapshot(m,a.out/'later.json')
 if 'groan' in a.mode:
  samples=[];link,dbg=c.connect()
  try:
   for _ in range(12):samples.append({'gpio':dbg.readw(0x14100000,1)[0],'led_count':dbg.readw(0x56100,1)[0]});time.sleep(.35)
  finally:link.close()
  checks={'accepted_header':after['trace']['headers']>before['trace']['headers'],'idle_hook':after['idle_hook']==0x56000,'scheduler_running':after['tick']!=later['tick'],'resident_running':later['led_count']>after['led_count'],'both_colors':{1,2}<={x['gpio']&3 for x in samples}}
  proof={'passed':all(checks.values()),'checks':checks,'led_samples':samples}
 else:proof=prove_moan(before,after,later,c.profiles[m['stock_sha256']])
 if m.get('rx_ring'):
  from read_rx_trace import read_trace,save_report
  link,dbg=c.connect()
  try:dbg.chunk=256;ring,raw_ring=read_trace(dbg,m)
  finally:link.close()
  save_report(ring,raw_ring,a.out/'rx-trace.json');result['rx_trace']={'file':'rx-trace.json','summary':ring['summary'],'raw_sha256':ring['raw_sha256']}
 if a.mode=='cps-uwu-groan':
  from cps_uwu_client import Port,FLAG,query_stock
  link,dbg=c.connect()
  try:result['cps_tx']=dbg.readw(c.profiles[m['stock_sha256']]['symbols']['cps.tx_slot']['address'],1)[0];dbg.quiet(1800)
  finally:link.close()
  port=Port(a.receiver_port);attempts=[];reply=b''
  try:
   for attempt in range(3):
    time.sleep(.8 if attempt==0 else .3)
    reply=query_stock(port);attempts.append(reply.hex())
    if reply:break
  finally:port.close()
  result['cps_attempts_hex']=attempts;result['cps_reply_hex']=reply.hex();proof['checks']['cps_reply']=reply==FLAG;proof['passed']=all(proof['checks'].values())
 result.update(mode=a.mode,after=after,later=later,proof=proof,passed=proof['passed']);write_json(a.out/'result.json',result);print(json.dumps(proof,indent=2));return 0 if proof['passed'] else 1
if __name__=='__main__':raise SystemExit(main())
