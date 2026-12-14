#!/usr/bin/env python3
"""Build a DBSN-addressed repair pass for an existing confirmed-data payload."""
import argparse,hashlib,json,struct,sys
from pathlib import Path
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R/'lib'))
import dmr_packets as P
import dmr_fec as C

def make_records(message,header,dst=123,src=7035107):
 assert len(message)>=825
 h=P.build_confirmed_header(127,dst,src,group=False,first_try=False,send_seq=(header[9]>>4)&7)
 data=[P.make_confirmed_block(message[k*10:k*10+10],k) for k in range(82)]
 q=bytes.fromhex('1f00000000')+message[820:825];q+=C.crc16_ccitt(q,init=0,mask=0x3333).to_bytes(2,'big')
 body=[(6,h)]*4+[(7,x) for x in data[:81]]+[(6,h)]*4+[(7,x) for x in data[:81]]+[(7,data[81])]*4+[(6,q)]
 assert len(body)==175
 pre=[]
 for n in range(32):
  c=bytes.fromhex('bd0080')+bytes([206-n])+dst.to_bytes(3,'big')+src.to_bytes(3,'big');c+=C.crc16_ccitt(c,init=0,mask=0x5a5a).to_bytes(2,'big');pre.append((3,c))
 return pre+body

def dmr2(records,frequency=145525000,cc=1,slot=1):
 return b''.join(b'DMR2'+struct.pack('>I',frequency)+bytes([cc,slot-1,k,12])+x+bytes(12) for k,x in records)

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--payload',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--id',type=int,default=123);p.add_argument('--source-id',type=int,default=7035107);a=p.parse_args();old=(a.payload/'dmr-records.bin').read_bytes();message=(a.payload/'dmr-message.bin').read_bytes();records=make_records(message,old[64*12:65*12],a.id,a.source_id);raw=dmr2(records);a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_bytes(raw);print(json.dumps({'records':len(records),'sha256':hashlib.sha256(raw).hexdigest()}))
