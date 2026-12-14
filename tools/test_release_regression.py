#!/usr/bin/env python3
"""Fresh all-version PTT/heard-menu and automatic-mode QEMU regression."""
import argparse,concurrent.futures,datetime,hashlib,json,shutil,subprocess,sys
from pathlib import Path
from fetch_stock_images import CATALOG,ROOT,verify

CASES={'moan':('moan',[]),'groan':('groan',[]),
       'uwu-moan':('uwu-moan',[]),'uwu-groan':('uwu-groan',[]),
       'auto-moan':('moan',['--auto'])}

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('--source',type=Path,required=True);p.add_argument('--sender',type=Path,required=True)
 p.add_argument('--qemu',type=Path,default=ROOT/'build/emulator/qemu/build/qemu-system-cskyv2')
 p.add_argument('--harness',type=Path,default=ROOT/'tools/test_moan_header_first_pair.py')
 p.add_argument('--stock-dir',type=Path,default=ROOT/'build/release/standalone/stock-images')
 p.add_argument('--versions',nargs='+',default=['all']);p.add_argument('--cases',nargs='+',choices=CASES,default=list(CASES))
 p.add_argument('--out',type=Path,required=True);p.add_argument('--jobs',type=int,default=2);p.add_argument('--port',type=int,default=48000)
 p.add_argument('--retry-incomplete',action='store_true',help='Preserve failed/interrupted case files in diagnostics, then retry; exact passing receipts are reused')
 a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
 rows=json.loads(CATALOG.read_text())['images'];rows=rows if a.versions==['all'] else [r for r in rows if r['version'] in a.versions]
 if not rows or (a.versions!=['all'] and {r['version'] for r in rows}!=set(a.versions)):p.error('unknown stock version')
 if not 1<=a.jobs<=4:p.error('--jobs must be 1..4')
 cases=[(r,c) for r in rows for c in a.cases]
 if a.port<1024 or a.port+10*len(cases)>=65535:p.error('port range does not fit')
 identity={'sender_sha256':sha(a.sender),'harness_sha256':sha(a.harness),
           'qemu_sha256':sha(a.qemu)}
 def run(item):
  index,(r,case)=item;stock=a.stock_dir/r['file'];assert verify(stock.read_bytes(),r)
  dest=a.out/r['file'][:-4]/case;dest.parent.mkdir(parents=True,exist_ok=True)
  receipt=dest.parent/(case+'-receipt.json');expected={**identity,'stock_sha256':r['sha256'],'case':case}
  if receipt.exists():
   old=json.loads(receipt.read_text())
   if all(old.get(k)==v for k,v in expected.items()) and old.get('passed'):return old
   if not a.retry_incomplete or any(old.get(k)!=v for k,v in expected.items()):raise RuntimeError('Existing incomplete/different case; select a fresh output directory: '+str(dest))
  if dest.exists() or receipt.exists():
   if not a.retry_incomplete:raise RuntimeError('Existing interrupted case: '+str(dest))
   stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')
   archive=a.out.parent/(a.out.name+'-diagnostics')/dest.parent.name/(case+'-'+stamp)
   archive.mkdir(parents=True,exist_ok=False)
   for previous in (dest,receipt,dest.parent/(case+'.log')):
    if previous.exists():shutil.move(str(previous),str(archive/previous.name))
  mode,extra=CASES[case]
  cmd=[sys.executable,str(a.harness),'--source',str(a.source),'--sender',str(a.sender),'--qemu',str(a.qemu),'--stock',str(stock),'--ptt','--no-screenshots','--mode',mode,'--out',str(dest),'--port',str(a.port+10*index)]+extra
  with (dest.parent/(case+'.log')).open('w') as log:
   try:rc=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=900).returncode
   except subprocess.TimeoutExpired:rc=124
  result=json.loads((dest/'result.json').read_text()) if (dest/'result.json').exists() else {}
  ok=rc==0 and result.get('passed') and result.get('sender_sha256')==identity['sender_sha256'] and result.get('qemu_sha256')==identity['qemu_sha256'] and result.get('stock_receipt',{}).get('stock_sha256')==r['sha256'] and result.get('announcement')=='stock GPIO PTT' and bool(result.get('stock_voice_lc'))
  if case=='auto-moan':ok=ok and result.get('workflow')=='auto'
  row={**expected,'version':r['version'],'returncode':rc,'passed':bool(ok),'result':result}
  receipt.write_text(json.dumps(row,indent=2)+'\n');print(r['version'],case,'PASS' if ok else 'NOT PROVEN',flush=True);return row
 results=[]
 with concurrent.futures.ThreadPoolExecutor(max_workers=a.jobs) as pool:
  futures=[pool.submit(run,x) for x in enumerate(cases)]
  for f in concurrent.futures.as_completed(futures):
   results.append(f.result());(a.out/'matrix.json').write_text(json.dumps(sorted(results,key=lambda x:(x['version'],x['case'])),indent=2)+'\n')
 print(sum(x['passed'] for x in results),'/',len(results),'passed',flush=True)
 return 0 if results and all(x['passed'] for x in results) else 1
if __name__=='__main__':raise SystemExit(main())
