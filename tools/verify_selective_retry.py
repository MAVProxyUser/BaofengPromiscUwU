#!/usr/bin/env python3
"""Verify the experimental DBSN-addressed retry plus proprietary-header append."""
import hashlib,json,sys
from pathlib import Path
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R/'lib'))
import dmr_packets as P
import dmr_fec as C

def verify(path,folder):
 raw=path.read_bytes();assert len(raw)==207*36
 f=[raw[i:i+36] for i in range(0,len(raw),36)];assert all(x[:4]==b'DMR2' and x[11]==12 for x in f)
 assert [x[10] for x in f]==[3]*32+[6]*4+[7]*81+[6]*4+[7]*85+[6]
 h=f[32][12:24];dst=int.from_bytes(h[2:5],'big');src=int.from_bytes(h[5:8],'big');assert h==P.build_confirmed_header(127,dst,src,group=False,first_try=False,send_seq=7)
 assert all(f[i][12:24]==h for i in list(range(32,36))+list(range(117,121)))
 for n,x in enumerate(f[:32]):assert x[12:24][:10]==bytes.fromhex('bd0080')+bytes([206-n])+h[2:8]
 records=(folder/'dmr-records.bin').read_bytes();blocks=[records[i:i+12] for i in range(0,len(records),12)]
 assert [x[12:24] for x in f[36:117]]==blocks[65:146]
 assert [x[12:24] for x in f[121:202]]==blocks[65:146]
 assert [x[12:24] for x in f[202:206]]==[blocks[146]]*4
 q=bytes.fromhex('1f00000000')+blocks[147][2:7];q+=C.crc16_ccitt(q,init=0,mask=0x3333).to_bytes(2,'big');assert f[206][12:24]==q
 return {'mode':'selective-retry-probe','records':207,'sha256':hashlib.sha256(raw).hexdigest(),'passed':True}
