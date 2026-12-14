#!/usr/bin/env python3
"""Audit the CPS UART, freeze, and LED receipts for the complete stock corpus."""
import argparse,hashlib,json
from pathlib import Path
from fetch_stock_images import CATALOG
p=argparse.ArgumentParser(description=__doc__);p.add_argument('matrix',type=Path);p.add_argument('--stock-version');a=p.parse_args()
rows=json.loads(a.matrix.read_text());stocks=json.loads(CATALOG.read_text())['images'];stocks=[x for x in stocks if x['version']==a.stock_version] if a.stock_version else stocks;assert stocks;cases=('cps-uwu','cps-uwu-moan','cps-uwu-groan')
assert len(rows)==len(stocks)*len(cases)
assert len({(r['sender_sha256'],r['harness_sha256'],r['qemu_sha256']) for r in rows})==1
for stock in stocks:
 for case in cases:
  found=[r for r in rows if r['stock_sha256']==stock['sha256'] and r['case']==case];assert len(found)==1 and found[0]['passed'],(stock['version'],case)
  row=found[0];d=a.matrix.parent/Path(stock['file']).stem/case;j=json.loads((d/'result.json').read_text())
  assert j==row['result'] and j['passed'] and j['cps_packet_contract']['passed']
  assert hashlib.sha256((d/'sender-records.bin').read_bytes()).hexdigest()==j['records_sha256']
  assert j['announcement']=='stock GPIO PTT' and j['stock_voice_lc']
  if case!='cps-uwu-moan':assert j['cps_reply_hex']=='0655775521557755'
  if case=='cps-uwu-moan':
   assert j['cps_packet_contract']['records']==387 and j['after']['counter']==0x5555775f
   assert j['after']['pc']==0x0300c080 and j['after']['tick']==j['later']['tick']
  if case=='cps-uwu-groan':
   assert j['cps_packet_contract']['records']==387 and j['after']['idle_hook']==0x56000
   assert j['later']['led_count']>j['after']['led_count'] and {1,2}<={s['gpio']&3 for s in j['led_samples']}
  cpu=json.loads((d/'sender-cpu.json').read_text());assert bytes.fromhex(cpu['crash_store_hex'])[:4]!=b'CRSH'
print('PASS:',len(rows),'CPS UwU stock-PTT cases with matching packet hashes and no sender crash')
