#!/usr/bin/env python3
"""Decode an independent HackRF recording and compare a complete Groan message."""
import argparse,hashlib,json,re,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'lib'))
import dmr_packets as P

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('capture',type=Path);p.add_argument('--start',type=float,required=True);p.add_argument('--end',type=float,required=True);p.add_argument('--plan',type=Path,required=True);p.add_argument('--source-id',type=int,required=True);p.add_argument('--destination-id',type=int,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--image',default='baofeng-dsd-fme:cb579258');a=p.parse_args()
 plan=json.loads(a.plan.read_text());raw=(a.plan.parent/'dmr-records.bin').read_bytes();records=[raw[i:i+12] for i in range(0,len(raw),12)][-84:];assert len(records)==84
 records[0]=P.build_confirmed_header(83,a.destination_id,a.source_id,group=False,send_seq=plan.get('send_seq',0))
 subprocess.run([sys.executable,str(ROOT/'tools/iq_to_discriminator.py'),str(a.capture),'--start',str(a.start),'--end',str(a.end),'--out',str(a.out)],check=True)
 out=a.out.resolve();cmd=['docker','run','--rm','-v',str(out)+':/work','-w','/work',a.image,'-fs','-Z','-i','discriminator.wav','-o','null']
 with (out/'dsd.log').open('w') as f:subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT,check=True)
 observed=[bytes.fromhex(''.join(re.findall(r'\[([0-9A-F]{2})\]',line))) for line in (out/'dsd.log').read_text().splitlines() if 'DMR PDU Payload' in line]
 start=observed.index(records[0]) if records[0] in observed else -1;got=observed[start+1:start+84] if start>=0 else [];want=[x[2:] for x in records[1:]]
 report={'capture_sha256':json.loads((a.capture/'result.json').read_text())['capture_sha256'],'decoder_command':cmd,'plan_sha256':hashlib.sha256(a.plan.read_bytes()).hexdigest(),'source_id':a.source_id,'destination_id':a.destination_id,'exact_header_seen':start>=0,'decoded_pdus':len(observed),'confirmed_blocks':len(got),'all_83_data_payloads_equal':got==want,'decoded_payload_sha256':hashlib.sha256(b''.join(got)).hexdigest(),'expected_payload_sha256':hashlib.sha256(b''.join(want)).hexdigest(),'scope':'DSD-FME removes DBSN/CRC9; all ten data bytes of each confirmed block are compared'}
 (out/'packet-comparison.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2));return 0 if report['all_83_data_payloads_equal'] else 1
if __name__=='__main__':raise SystemExit(main())
