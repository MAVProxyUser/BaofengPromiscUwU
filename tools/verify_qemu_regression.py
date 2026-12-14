#!/usr/bin/env python3
"""Audit complete pair-test receipts, packet hashes and sender crash records."""
import argparse,hashlib,json
from pathlib import Path
from fetch_stock_images import CATALOG
from test_release_regression import CASES
p=argparse.ArgumentParser(description=__doc__);p.add_argument('matrix',type=Path);a=p.parse_args()
rows=json.loads(a.matrix.read_text());stocks=json.loads(CATALOG.read_text())['images']
assert len(rows)==len(stocks)*len(CASES)
assert len({(r['sender_sha256'],r['harness_sha256'],r['qemu_sha256']) for r in rows})==1
for stock in stocks:
 for case in CASES:
  match=[r for r in rows if r['stock_sha256']==stock['sha256'] and r['case']==case]
  assert len(match)==1 and match[0]['passed'],(stock['version'],case)
  row=match[0];d=a.matrix.parent/stock['file'][:-4]/case
  result=json.loads((d/'result.json').read_text())
  assert result==row['result'] and result['passed']
  assert hashlib.sha256((d/'sender-records.bin').read_bytes()).hexdigest()==result['records_sha256']
  assert result['announcement']=='stock GPIO PTT' and result['stock_voice_lc']
  if case=='auto-moan':assert result['workflow']=='auto' and result['stock_voice_bursts']>0
  cpu=json.loads((d/'sender-cpu.json').read_text())
  assert cpu['crash_store_address']=='0x18007f00'
  record=bytes.fromhex(cpu['crash_store_hex']);assert len(record)==256
  assert record[:4]!=b'CRSH',('sender crash',stock['version'],case,record.hex())
print('PASS: 80 complete stock-PTT cases, matching packet hashes, no sender crash records')
