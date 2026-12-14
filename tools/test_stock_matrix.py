#!/usr/bin/env python3
"""Run a hash-bound stock PTT -> sender UI -> stock receive matrix."""
import argparse,concurrent.futures,hashlib,json,subprocess,sys
from pathlib import Path

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',type=Path,required=True);p.add_argument('--sender',type=Path,required=True);p.add_argument('--stock-dir',type=Path,default=Path('build/release/standalone/stock-images'));p.add_argument('--out',type=Path,required=True);p.add_argument('--mode',choices=['moan','groan'],default='moan');p.add_argument('--jobs',type=int,default=1);p.add_argument('--injected-announcement',action='store_true');p.add_argument('--port',type=int,default=44000);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
 def run(item):
  i,stock=item;name=stock.stem;dest=a.out/name;cmd=[sys.executable,str(Path(__file__).with_name('test_moan_header_first_pair.py')),'--source',str(a.source),'--sender',str(a.sender),'--stock',str(stock),'--no-screenshots','--mode',a.mode,'--out',str(dest),'--port',str(a.port+i*10)]
  if not a.injected_announcement:cmd.append('--ptt')
  if not (dest/'result.json').exists():
   with (a.out/(name+'.log')).open('w') as log:
    try:rc=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=300).returncode
    except subprocess.TimeoutExpired:rc=124
  else:rc=0
  result=json.loads((dest/'result.json').read_text()) if (dest/'result.json').exists() else {'passed':False,'error':'test did not complete','returncode':rc}
  row={'file':stock.name,'sha256':hashlib.sha256(stock.read_bytes()).hexdigest(),'result':result};print(name,'PASS' if result.get('passed') else 'NOT PROVEN',flush=True);return row
 stocks=sorted(a.stock_dir.glob('*.bin'))
 with concurrent.futures.ThreadPoolExecutor(max_workers=a.jobs) as pool:rows=list(pool.map(run,enumerate(stocks)))
 (a.out/'matrix.json').write_text(json.dumps(rows,indent=2)+'\n');print(sum(bool(x['result'].get('passed')) for x in rows),'/',len(rows),'passed',flush=True)
 return 0 if rows and all(x['result'].get('passed') for x in rows) else 1
if __name__=='__main__':raise SystemExit(main())
