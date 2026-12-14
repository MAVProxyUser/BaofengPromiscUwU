#!/usr/bin/env python3
"""Run every payload choice and both optional sender workflows in two-radio QEMU."""
import argparse,concurrent.futures,json,subprocess,sys
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',type=Path,required=True);p.add_argument('--sender',type=Path,required=True);p.add_argument('--stock',type=Path,required=True);p.add_argument('--qemu',type=Path);p.add_argument('--out',type=Path,required=True);p.add_argument('--port',type=int,default=54000);p.add_argument('--jobs',type=int,default=1);p.add_argument('--cases',nargs='+');p.add_argument('--accept-qr-wire',action='store_true');a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
cases=[('groan','groan',[]),('uwu','uwu',['--no-screenshots']),('uwu-moan','uwu-moan',['--no-screenshots']),('moan','moan',['--no-screenshots']),('uwu-groan','uwu-groan',['--no-screenshots']),('manual-moan','moan',['--manual','--no-screenshots']),('auto-moan','moan',['--auto','--no-screenshots'])]
cases += [(name,name,['--no-screenshots']) for name in ('cps-uwu','cps-uwu-moan','cps-uwu-groan','qr-code','uwu-qr-code')]
if a.cases:
 assert set(a.cases)<={x[0] for x in cases},'unknown menu case'
 cases=[x for x in cases if x[0] in a.cases]
def run(item):
 i,(name,mode,extra)=item;dst=a.out/name;harness='test_qr_pair.py' if 'qr-code' in mode else 'test_cps_uwu_pair.py' if mode.startswith('cps-') else 'test_moan_header_first_pair.py';cmd=[sys.executable,str(Path(__file__).with_name(harness)),'--source',str(a.source),'--sender',str(a.sender),'--stock',str(a.stock),'--ptt','--mode',mode,'--out',str(dst),'--port',str(a.port+i*10)]+extra
 if a.qemu:cmd+=['--qemu',str(a.qemu)]
 if not (dst/'result.json').exists():
  with (a.out/(name+'.log')).open('w') as f:rc=subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT,timeout=900).returncode
 else:rc=0
 result=json.loads((dst/'result.json').read_text()) if (dst/'result.json').exists() else {'passed':False,'returncode':rc};print(name,'PASS' if result.get('passed') else 'NOT PROVEN',flush=True);return {'case':name,'result':result}
with concurrent.futures.ThreadPoolExecutor(max_workers=a.jobs) as pool:rows=list(pool.map(run,enumerate(cases)))
def accepted(row):
 j=row['result'];return j.get('passed') or (a.accept_qr_wire and 'qr-code' in row['case'] and len(j.get('qr_packet_contracts',[]))==10 and all(x['passed'] for x in j['qr_packet_contracts']) and (row['case']=='qr-code' or j.get('post_data_voice')))
(a.out/'results.json').write_text(json.dumps(rows,indent=2)+'\n');raise SystemExit(0 if all(accepted(x) for x in rows) else 1)
