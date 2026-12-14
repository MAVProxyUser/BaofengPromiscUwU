#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Kevin Finisterre
"""Read the existing .049 DBG2 receiver instrumentation; never modify target memory."""
import argparse,datetime,json,struct,sys
from pathlib import Path

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--research',type=Path,required=True);p.add_argument('--port',required=True)
    p.add_argument('--out',type=Path,required=True);p.add_argument('--full',action='store_true')
    a=p.parse_args();sys.path.insert(0,str(a.research.resolve()/'Firmware/modded_stock_debuglink/dbg2/host'))
    from dbg2 import Link,Dbg,DbgError
    l=Link(a.port,timeout=3,retries=5);d=Dbg(l,chunk=32)
    try:
        assert d.ping()==b'UCOS-DBG1'
        names=['magic','headers','blocks','copies','max_counter','events','header_r0','header_r1','header_r2','header_r3','block_r0','block_r1','block_r2','block_r3']
        words=d.readw(0x18007400,14)
        result={'time_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'trace':dict(zip(names,words))}
        def save():
            a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(result,indent=2)+'\n')
        save();print(json.dumps(result['trace']),flush=True)
        points={'own_id':0x33cd0,'rx_frequency_10hz':0x3e1dc,'tx_frequency_10hz':0x3e1e0,'counter':0x3c5e0,'tick':0x426d0,'reassembly_flags':0x3c604,'slot':0x3be8c,'l2_config':0x11000384,'l2_rx_status':0x11000390,'l2_control':0x11000400,'l2_sloton':0x11000404,'l2_txrx':0x11000408}
        result['registers']={}
        for k,v in points.items():
            try:result['registers'][k]=d.readw(v,1)[0]
            except DbgError as e:result['registers'][k]={'error':str(e)}
            save()
        events=[]
        if a.full:
            for n in range(max(0,words[5]-48),words[5]):
                raw=d.peek(0x18007438+(n%48)*40,40)
                ev=dict(zip(['kind','tick','before','after','flags','slot','cc'],struct.unpack_from('<7I',raw)))
                ev['wire']=raw[28:40].hex();events.append(ev)
            result['events']=events
            result['reassembly_head']=d.peek(0x3c25c,128).hex()
            result['payload_head']=d.peek(0x3c2b6,32).hex()
            f=d.fault_get();result['fault_record_hex']=f.hex() if f else None
        save()
        print(json.dumps(result,indent=2))
    finally:l.close()

if __name__=='__main__':main()
