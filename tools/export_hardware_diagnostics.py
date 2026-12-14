#!/usr/bin/env python3
"""Export receiver trace comparisons, raw fault records, and bounded stack evidence."""
import argparse,json,shutil
from pathlib import Path
from firmware_scan_core import image,disassemble
R=Path(__file__).resolve().parents[1]
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--matrix',type=Path,required=True);p.add_argument('--out',type=Path,default=R/'build/release/hardware-proof/delivery-diagnostics');a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
 rows=json.loads((a.matrix/'matrix.json').read_text());summary=[]
 for row in rows:
  name=row['stock_version']+'-'+row['stock_sha256'][:12];profile=json.loads((R/'build/release/standalone/profiles'/(name+'.json')).read_text());symbols=profile['symbols'];out=a.out/name/row['mode'];out.mkdir(parents=True,exist_ok=True)
  (out/'result.json').write_text(json.dumps(row,indent=2)+'\n')
  for attempt in row['attempts']:
   before,after=attempt['before'],attempt['after'];trace=after['trace'];d=after.get('dispatch',{});counts=d.get('type_status_counts',[])
   entry={'firmware':row['stock_version'],'mode':row['mode'],'attempt':attempt['number'],'passed':attempt['passed'],'header_callbacks':trace['headers'],'block_callbacks':trace['blocks'],'counter_changes':trace['copies'],'counter':hex(after['counter']),'tick_stopped':after['tick']==attempt['later']['tick'],'data_dispatch_by_status':counts[7] if len(counts)>7 else None,'last_header_hex':d.get('last_header_hex'),'last_wire_hex':d.get('last_wire_hex')};summary.append(entry)
   fault=after.get('fault')
   if not fault:continue
   im=image(R/'build/release/standalone/stock-images'/(name+'.bin'));ins=disassemble(im,R,R/'build/firmware-scan-cache');known={v['address']:k for k,v in symbols.items() if 'address'in v and (k.startswith('os.') or k.startswith('dmr.'))}
   def context(pc):return '\n'.join(f"  {x['a']:08x}: {x['m']} {x['o']}" for x in ins if pc-12<=x['a']<=pc+8)
   lines=['CRC-valid fault record: '+str(fault['crc_ok']),f"EPC=0x{fault['epc']:08x} LR(r15)=0x{fault['r'][15]:08x} SP=0x{fault['sp']:08x} TCB=0x{fault['tcb']:08x}",'', 'Fault instruction context:',context(fault['epc']),'','Saved return-address context:',context(fault['r'][15]),'','Stack candidates (raw saved words; not a complete unwind):']
   for i,value in enumerate(fault['stack']):
    if value&1:continue
    if 0x300c000<=value<0x30e8000 or im['startup']['iram_start']<=value<im['startup']['iram_end']:
     nearby=[(value-addr,label) for addr,label in known.items() if 0<=value-addr<128]
     label=min(nearby)[1]+'+'+hex(min(nearby)[0]) if nearby else 'unresolved code address'
     lines.append(f"  [0x{fault['stack_base']+4*i:08x}] 0x{value:08x} {label}")
   (out/('attempt-%02d-backtrace.txt'%attempt['number'])).write_text('\n'.join(lines)+'\n')
 (a.out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
 (a.out/'README.txt').write_text('These diagnostics preserve complete and incomplete receptions for analysis. PASS is defined by the harness, not by queued TX or a received header. Counter changes are the existing trace_block proxy, not a direct count of every memcpy. Backtrace files show validated fault context and candidate stack return addresses; stock firmware has no source-level unwind information.\n')
 print('Exported',len(summary),'bounded hardware attempts')
if __name__=='__main__':main()
