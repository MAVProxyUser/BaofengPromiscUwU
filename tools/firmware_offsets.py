#!/usr/bin/env python3
"""Calculate image offsets and verify that a DBG2 derivative preserves stock layout."""
import argparse, hashlib, json, struct, re
from pathlib import Path
from firmware_scan_core import image, at

def file_offset(im, address):
    s=im['startup']; flash=address
    for kind in ('iram','sram'):
        if s[kind+'_start'] <= address < s[kind+'_end']:
            flash=s[kind+'_flash']+address-s[kind+'_start'];break
    offset=flash-im['base']+(256 if im['format']=='vendor-update' else 0)
    if not 0<=offset<im['raw_length']:raise ValueError('Address has no initialized image bytes: '+hex(address))
    return offset

def proprietary_copy_return(stock, profile):
    """Resolve the five-byte SAP=1 memcpy call from exact stock instructions."""
    from export_packet_details import disasm
    im=image(stock);assert im['sha256']==profile['sha256']
    header=profile['symbols']['dmr.header']['address']
    memcpy=profile['symbols']['os.memcpy']['address']
    text=disasm(at(im,header,0x200),header)
    hits=re.findall(r'movi\s+r2, 5\n\s*([0-9a-f]+):[^\n]*\bbsr\s+0x'+format(memcpy,'x')+r'\b',text)
    assert len(hits)==1,(profile['version'],hits)
    return int(hits[0],16)+4

def inspect(stock, profile, derived=None):
    im=image(stock);p=json.loads(profile.read_text())
    assert im['sha256']==p['sha256'],'stock/profile hash mismatch'
    sy=lambda n:p['symbols'][n]['address']
    out={'stock_sha256':im['sha256'],'version':p['version'],'format':im['format'],'startup':im['startup'],
         'symbols':{k:hex(sy(k)) for k in ('dmr.buffer','dmr.counter','dmr.stage','os.idle_hook','os.tick','os.memcpy')},
         'groan':{'counter_byte_offset':sy('dmr.counter')-sy('dmr.buffer'),'counter_dbsn':(sy('dmr.counter')-sy('dmr.buffer'))//10,
                  'redirect_value':hex((sy('os.idle_hook')-sy('dmr.buffer')-10)&0xffffffff),
                  'proprietary_copy_return':hex(proprietary_copy_return(stock,p))}}
    if derived:
        m=json.loads((derived/'manifest.json').read_text());raw=(derived/'receiver-application.bin').read_bytes()
        assert m['stock_sha256']==im['sha256'] and hashlib.sha256(raw).hexdigest()==m['application_sha256']
        di=image(derived/'receiver-application.bin');assert di['startup']==im['startup'],'DBG2 relocated the stock copy/zero table'
        checks=[]
        for s in m['splices']:
            a=int(s['runtime'],0);before=bytes.fromhex(s['before']);after=bytes.fromhex(s['after'])
            assert at(im,a,len(before))==before and at(di,a,len(after))==after,s
            checks.append({'runtime':hex(a),'stock_file_offset':hex(file_offset(im,a)),'dbg_file_offset':hex(file_offset(di,a)),'symbol':s['symbol']})
        out['dbg2']={'application_sha256':m['application_sha256'],'runtime_address_delta':0,'verified_splices':checks,'blob_base':hex(m['blob_base'])}
    return out

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--stock',type=Path,required=True);p.add_argument('--profile',type=Path,required=True);p.add_argument('--derived',type=Path);p.add_argument('--address',type=lambda x:int(x,0));a=p.parse_args()
    result=inspect(a.stock,a.profile,a.derived)
    if a.address is not None:result['requested_file_offset']=hex(file_offset(image(a.stock),a.address))
    print(json.dumps(result,indent=2))
