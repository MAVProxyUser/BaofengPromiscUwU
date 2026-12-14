#!/usr/bin/env python3
"""Reject changes to the proven Moan/Groan modem framing and packet checksums."""
import argparse, hashlib, json, sys
from pathlib import Path
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R/'lib'))
import dmr_packets as P

def verify_legacy_raw(raw,mode,groan_plan=None):
    assert len(raw)%36==0,'partial DMR2 record'
    frames=[raw[i:i+36] for i in range(0,len(raw),36)]
    assert all(f[:4]==b'DMR2' for f in frames),'not a modem capture'
    data=[f for f in frames if f[10] in (3,6,7)]
    warmup=0 if mode=='moan' else 64;blocks=87 if mode=='moan' else 83;passes=2 if mode=='moan' else 1
    headers=4 if mode=='qr' else 1
    one=32+warmup+headers+blocks
    assert len(data)==one*passes,(len(data),one*passes)
    bodies=[]
    for start in range(0,len(data),one):
        batch=data[start:start+one];assert [x[10] for x in batch]==[3]*32+[7]*warmup+[6]*headers+[7]*blocks,'header placement changed'
        assert all(f[11]==12 for f in batch)
        h=batch[32+warmup][12:24];dst=int.from_bytes(h[2:5],'big');src=int.from_bytes(h[5:8],'big')
        assert src and dst and src!=dst
        assert all(f[12:24]==h for f in batch[32+warmup:32+warmup+headers]),'header copies differ'
        expected_seq=json.loads(groan_plan.read_text()).get('send_seq',0) if mode!='moan' and groan_plan else 0
        assert h==P.build_confirmed_header(blocks,dst,src,group=False,send_seq=expected_seq),'header fields/CRC changed'
        for n,f in enumerate(batch[:32]):
            cs=f[12:24];assert cs[:3]==b'\xbd\x00\x80' and cs[3]==one-1-n and cs[4:7]==h[2:5] and cs[7:10]==h[5:8],'addressed preamble changed'
        payload=[]
        for n,f in enumerate(batch[32+warmup+headers:]):
            b=f[12:24];assert b==P.make_confirmed_block(b[2:],n),(n,'DBSN/CRC9');payload.append(b[2:])
        body=b''.join(payload);assert P.payload_crc32(body[:-4])==int.from_bytes(body[-4:],'little'),'message CRC32'
        bodies.append(body)
    if mode=='moan':
        assert len(set(bodies))==1 and bodies[0][:-4]==(b'UwU'*289)[:866],'Moan data changed'
    else:
        assert groan_plan,'--groan-plan required'
        plan=json.loads(groan_plan.read_text());b=bodies[0]
        assert b[810:820].hex()==plan['counter_block_hex'] and b[820:].hex()==plan['actual_redirected_hex']
        off=plan['staged_address']-plan['prefix_write_start'];stage=bytes.fromhex(plan['staged_hex'])
        assert b[off:off+len(stage)]==stage,'installer changed'
    return {'mode':mode,'records':len(data),'sha256':hashlib.sha256(raw).hexdigest(),'passed':True}

def verify_repair_raw(raw,mode,plan=None):
    from build_retry_records import make_records
    assert len(raw)%36==0
    frames=[raw[i:i+36] for i in range(0,len(raw),36)]
    data=[f for f in frames if f[10] in (3,6,7)]
    assert len(data)==207 and all(f[:4]==b'DMR2' and f[11]==12 for f in data)
    h=data[32][12:24];dst=int.from_bytes(h[2:5],'big');src=int.from_bytes(h[5:8],'big')
    assert src and dst and src!=dst
    if mode=='moan':
        message=(b'UwU'*289)[:866];message+=P.payload_crc32(message).to_bytes(4,'little')
        header=P.build_confirmed_header(87,dst,src,group=False)
    else:
        assert plan
        j=json.loads(plan.read_text());message=(plan.parent/'dmr-message.bin').read_bytes()
        header=P.build_confirmed_header(83,dst,src,group=False,send_seq=j.get('send_seq',0))
    expected=make_records(message,header,dst,src)
    for n,(f,(kind,payload)) in enumerate(zip(data,expected)):
        assert f[10]==kind and (f[12:22]==payload[:10] if n<32 else f[12:24]==payload),'selective-retry framing or payload changed at '+str(n)
    return {'mode':mode+'-repair','records':207,'sha256':hashlib.sha256(raw).hexdigest(),'passed':True}

def verify(path,mode,groan_plan=None,require_repair=False):
    raw=path.read_bytes();assert len(raw)%36==0
    data=[raw[i:i+36] for i in range(0,len(raw),36) if raw[i+10] in (3,6,7)]
    legacy=240 if mode=='moan' else 183 if mode=='qr' else 180
    if len(data)==legacy and not require_repair:return verify_legacy_raw(raw,mode,groan_plan)
    assert len(data)==legacy+207,(len(data),legacy+207)
    first=verify_legacy_raw(b''.join(data[:legacy]),mode,groan_plan)
    repair=verify_repair_raw(b''.join(data[legacy:]),mode,groan_plan)
    return {'mode':mode,'records':len(data),'sha256':hashlib.sha256(raw).hexdigest(),'legacy':first,'repair':repair,'passed':True}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--records',type=Path,required=True);p.add_argument('--mode',choices=['moan','groan','qr'],required=True);p.add_argument('--groan-plan',type=Path);a=p.parse_args();print(json.dumps(verify(a.records,a.mode,a.groan_plan),indent=2))
