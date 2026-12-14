#!/usr/bin/env python3
"""Read and decode the optional DBG2 dispatch ring without changing receiver RAM."""
import argparse,collections,hashlib,json,struct,sys
from pathlib import Path
from test_hardware_stock_matrix import ReliableLink
from dbg2_client import Dbg
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R/'lib'))
import dmr_packets as P
import dmr_fec as F

def summarize(records):
 """Separate wire observations from entry into the stock block handler."""
 messages=[];current=None
 for r in records:
  if r['type']==6:
   current={'header_seq':r['seq'],'header_called':r['header_called'],
            'header_crc_ok':r['header_crc_ok'],'source':r['source'],
            'destination':r['destination'],'declared_blocks':r['blocks'],
            'observed_dbsn':[],'called_dbsn':[],'changed_dbsn':[],
            'bad_crc9_dbsn':[],'nonreturning_dbsn':[]}
   messages.append(current)
  elif r['type']==7 and current is not None:
   n=r['dbsn'];current['observed_dbsn'].append(n)
   if r['block_called']:current['called_dbsn'].append(n)
   if r['counter_changed']:current['changed_dbsn'].append(n)
   if not r['crc9_ok']:current['bad_crc9_dbsn'].append(n)
   if not r['returned']:current['nonreturning_dbsn'].append(n)
 for m in messages:
  expected=set(range(m['declared_blocks']))
  m['not_observed_dbsn']=sorted(expected-set(m['observed_dbsn']))
  m['not_called_dbsn']=sorted(expected-set(m['called_dbsn']))
 return {'dispatch_type_kind_counts':dict(collections.Counter('%d/%d'%(r['type'],r['kind']) for r in records)),
         'messages':messages,
         'interpretation':'Missing DBSNs mean absent from this dispatcher trace, not proof of an RF loss. An overwritten ring may omit earlier receptions.'}

def read_trace(d,m):
 spec=m['rx_ring'];assert spec
 total,magic,capacity,base,size,current=d.readw(spec['metadata'],6)
 assert (magic,capacity,base,size)==(0x32475252,spec['capacity'],spec['address'],spec['record_bytes'])
 raw=d.peek(base,capacity*size);records=[]
 for seq in range(max(0,total-capacity),total):
  q=raw[(seq%capacity)*size:(seq%capacity+1)*size];tick,status,before,after=struct.unpack_from('<4I',q);wire=q[16:28];flags=struct.unpack_from('<I',q,28)[0];typ=(status>>8)&15
  row={'seq':seq,'tick':tick,'raw_status':status,'type':typ,'kind':status&3,'before':before,'after':after,'wire':wire.hex(),'flags':flags,'header_called':bool(flags&1),'block_called':bool(flags&2),'counter_changed':bool(flags&4),'first_try_before':(flags>>8)&255,'confirmed_before':(flags>>16)&255,'returned':after!=0xffffffff}
  if m.get('rx_gate'):row['dispatcher_gate']={'current_slot':(flags>>24)&1,'active_12_15':[(flags>>(25+i))&1 for i in range(4)],'radio_mode':(flags>>29)&7}
  if typ==6:row.update(header_crc_ok=F.crc16_ccitt(wire[:10],init=0,mask=0x3333)==int.from_bytes(wire[10:],'big'),destination=int.from_bytes(wire[2:5],'big'),source=int.from_bytes(wire[5:8],'big'),first_try=wire[8]>>7,blocks=wire[8]&127)
  if typ==7:row.update(dbsn=wire[0]>>1,crc9_ok=(((wire[0]&1)<<8)|wire[1])==P.block_crc9(wire[2:],wire[0]>>1))
  records.append(row)
 return {'stock_version':m['stock_version'],'stock_sha256':m['stock_sha256'],'application_sha256':m['application_sha256'],'build_id':m['build_id'],'total':total,'capacity':capacity,'overwritten':max(0,total-capacity),'active_record_address':current,'raw_sha256':hashlib.sha256(raw).hexdigest(),'summary':summarize(records),'records':records},raw

def save_report(result,raw,out):
 out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(result,indent=2)+'\n');out.with_suffix('.bin').write_bytes(raw)
 lines=['TOTAL=%d RETAINED=%d OVERWRITTEN=%d'%(result['total'],len(result['records']),result['overwritten']),
        json.dumps(result.get('summary',summarize(result['records'])),indent=2),
        'SEQ TICK TYPE/KIND BEFORE->AFTER H/B/C CRC WIRE / NOTES']
 for x in result['records']:
  note=''
  if x['type']==6:note='headerCRC=%s dst=%d src=%d first=%d blocks=%d'%(x['header_crc_ok'],x['destination'],x['source'],x['first_try'],x['blocks'])
  elif x['type']==7:note='DBSN=%d CRC9=%s'%(x['dbsn'],x['crc9_ok'])
  lines.append('%03d %6d %d/%d %08x->%08x %d%d%d %s %s'%(x['seq'],x['tick'],x['type'],x['kind'],x['before'],x['after'],x['header_called'],x['block_called'],x['counter_changed'],x['wire'],note))
 out.with_suffix('.txt').write_text('\n'.join(lines)+'\n')

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--port',required=True);p.add_argument('--derived',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();m=json.loads((a.derived/'manifest.json').read_text());l=ReliableLink(a.port,timeout=3,retries=2)
 try:
  d=Dbg(l,chunk=256);assert d.info()['build_id']==m['build_id'];result,raw=read_trace(d,m)
 finally:l.close()
 save_report(result,raw,a.out);print('Saved',len(result['records']),'of',result['total'],'dispatches')
if __name__=='__main__':main()
