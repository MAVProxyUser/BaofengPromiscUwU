#!/usr/bin/env python3
"""Resolve stock DM32 payload dependencies without guessing across versions."""
import argparse,collections,json,struct,sys,re
from pathlib import Path
from firmware_scan_core import image,at,disassemble,Matcher,sha
ROOT=Path(__file__).resolve().parents[1];REL=ROOT
DEFAULT_DB=ROOT/'build/release/standalone/signatures.json'
def matched(im,ins,db):
 m=Matcher(ins);out={}
 for key,spec in db['symbols'].items():
  choices=collections.defaultdict(list)
  for w in spec['patterns']:
   hits=m.matches(w['tokens'],w['anchor'])
   if len(hits)!=1:continue
   q=ins[hits[0]];value=q['a'] if spec['kind']=='code' else q['v']
   if value is not None and (spec['kind']!='literal' or not 0x10000<=spec['reference_address']<0x58000 or 0x10000<=value<0x58000):choices[value].append((len(w['tokens']),q['a'],q['slot'],w.get('reference',spec['reference']),w.get('reference_address',spec['reference_address'])))
  if choices:
   best=max(max(v)[0] for v in choices.values());strong={k:v for k,v in choices.items() if max(v)[0]==best}
  else:strong={}
  if len(strong)==1:
   value,ev=next(iter(strong.items()));out[key]={'status':'matched','address':value,'method':'normalized instruction context','reference':max(ev)[3],'reference_address':max(ev)[4],'supporting_contexts':len(ev),'matched_instructions':best,'anchor':max(ev)[1]}
  else:out[key]={'status':'ambiguous' if strong else 'unmatched','candidates':[hex(x) for x in sorted(strong)],'reference_address':spec['reference_address']}
 return out

def scan(path,db,cache=None):
 im=image(path);ins=disassemble(im,REL,cache);sym=matched(im,ins,db);s=im['startup'];by={x['a']:x for x in ins}
 def get(k):return sym.get(k,{}).get('address')
 def set_(k,v,method):sym[k]={'status':'derived','address':v,'method':method}
 for k,parent,off in [('dmr.buffer','dmr.base',0x5a),('dmr.counter','dmr.base',0x384),('dmr.stage','dmr.base',0x6c),('dmr.own_id','dmr.config_base',0x24),('dmr.configured_cc','dmr.config_base',5),('dmr.received_cc','dmr.rx_state',6),('dmr.tx_queue_head','dmr.tx_queue_state',0xa4),('dmr.tx_queue_tail','dmr.tx_queue_state',0xa8),('aprs.store_input','aprs.record_length',2)]:
  if get(parent)!=None:set_(k,get(parent)+off,parent+' + '+hex(off))
 # Validate the actual unchecked-copy instruction sequence before deriving its ABI.
 core=get('dmr.unchecked_copy');seq=[x for x in ins if core is not None and core<=x['a']<core+32]
 expected=['ld.w r3, (r5, 0x384)','addi r0, r5, 90','addu r0, r0, r3','addi r1, r14, 34','bsr @','ld.b r2, (r5, 0x3b)','ld.w r3, (r5, 0x384)','addu r3, r2, r3','st.w r3, (r5, 0x384)']
 core_ok=[x['t'] for x in seq]==expected
 if core_ok:
  target=int(seq[4]['o'],16);set_('os.memcpy',target,'call target in the validated unchecked reassembly copy');sym['os.memcpy']['body_present']=len(at(im,target,16))==16
 for name in ['flash.erase','flash.program']:
  callsite=get(name+'_callsite');q=by.get(callsite,{})
  if q.get('m')=='bsr':
   target=int(q['o'],16)
   if get(name) in (None,target):set_(name,target,'call target in uniquely matched stock flash-operation caller');sym[name]['body_present']=len(at(im,target,16))==16
 context=get('flash.context');erase=get('flash.erase')
 slots={x['slot'] for x in ins if erase is not None and erase<=x['a']<erase+132 and x['m']=='lrw' and x['v']==context and x['slot'] is not None}
 if len(slots)==1:set_('flash.context_pointer',slots.pop(),'literal slot used by the stock sector erase driver')
 # Resolve the CPS transmitter through the actual initialized callback table.
 # This disambiguates the two identical UART send routines in NRFB .050.
 data=at(im,s['sram_start'],s['sram_end']-s['sram_start']);magic=bytes.fromhex('0d05df07804020100804020101000000');tables=[]
 for i in range(0,len(data)-32,4):
  if data[i:i+16]!=magic or int.from_bytes(data[i+28:i+32],'little')!=2:continue
  tx=int.from_bytes(data[i+20:i+24],'little');q=[x['t'] for x in ins if tx<=x['a']<tx+10]
  if q==['subi r1, 1','zexth r1, r1','addu r1, r0, r1','movih r2, 5123']:tables.append((s['sram_start']+i+20,tx))
 if len(tables)==1:
  slot,tx=tables[0];set_('cps.transmit',tx,'UART send routine referenced by the unique initialized CPS table');set_('cps.tx_slot',slot,'initialized CPS callback table')
 else:
  tx=get('cps.transmit');hits=[] if tx is None else [s['sram_start']+i for i in range(0,len(data)-3,4) if data[i:i+4]==struct.pack('<I',tx)]
  sym['cps.tx_slot']={'status':'derived' if len(hits)==1 else 'ambiguous','method':'initialized SRAM pointer to matched CPS transmitter','candidates':[hex(x) for x in hits]}
  if len(hits)==1:sym['cps.tx_slot']['address']=hits[0]
 idle=get('os.idle_caller')
 if idle and s['iram_start']<=idle<s['iram_end']:
  flash=s['iram_flash']+idle-s['iram_start'];set_('persistence.idle_caller_flash',flash,'startup IRAM copy mapping');set_('persistence.hook_patch_site',flash+2,'idle caller literal-load instruction');sector=(flash+2)&~4095;b=at(im,sector,4096);set_('persistence.hook_sector',sector,'4 KiB boot-hook sector');sym['persistence.hook_sector'].update(stock_sha256=sha(b) if len(b)==4096 else None,patch_offset=flash+2-sector,original_bytes=at(im,flash+2,4).hex())
 # Menu is a resource, so identify its surrounding string bytes, not an arbitrary word match.
 ref=Path(REL/'firmware/dm32-01.01.032-stock.bin').read_bytes();a=0xbcd70;matches=[]
 for before,after in [(32,64),(16,32),(1,16)]:
  needle=ref[a-before:a+after];pos=0;hits=[]
  while (pos:=im['body'].find(needle,pos))>=0:hits.append(im['base']+pos+before);pos+=1
  if len(hits)==1:matches=hits;break
 if len(matches)==1:
  addr=matches[0];set_('flash.menu_text',addr,'unique stock string-resource context');sector=addr&~4095;b=at(im,sector,4096)
  if len(b)==4096:
   def fnv(x):
    h=0x811c9dc5
    for v in x:h=((h^v)*0x1000193)&0xffffffff
    return h
   changed=bytearray(b);changed[addr-sector:addr-sector+4]=b'PWNT';set_('flash.menu_sector',sector,'4 KiB resource sector');sym['flash.menu_sector'].update(stock_sha256=sha(b),stock_fnv1a=hex(fnv(b)),pwnt_fnv1a=hex(fnv(changed)),offset=addr-sector,expected_bytes=at(im,addr,4).hex())
 else:sym['flash.menu_text']={'status':'ambiguous' if matches else 'unmatched'}
 required={'reassembly':['dmr.header','dmr.block','dmr.unchecked_copy','dmr.base','dmr.counter'],'led':['dmr.stage','os.idle_hook','os.tick','os.memcpy'],'cps':['cps.transmit','cps.tx_slot'],'screen':['ui.deferred_callback','ui.post_event','ui.draw_string'],'qr-screen':['ui.fill_rect','ui.deferred_callback','ui.post_event','ui.draw_string'],'ptt':['ptt.flag_group','ptt.flag_post'],'hotmic':['ptt.timeout_counter'],'flash-label':['flash.menu_text','flash.menu_sector','flash.erase','flash.program','flash.context','flash.context_pointer','os.irq_save','os.irq_restore','os.sched_lock','os.sched_unlock'],'radio-to-radio':['dmr.tx_alloc','dmr.tx_enqueue','dmr.select_channel','dmr.data_call_setup','dmr.start_data_call','dmr.post_tx_event','dmr.tx_queue_head','dmr.tx_queue_tail','radio.frequency_pair'],'persistent-installer':['persistence.hook_patch_site','persistence.hook_sector','dmr.select_channel','dmr.tx_alloc','dmr.tx_enqueue','dmr.tx_queue_head','dmr.tx_queue_tail','flash.erase','flash.program'],'aprs':['aprs.decode_position','aprs.store','aprs.store_copy','aprs.popup','aprs.popup_copy','aprs.nth_comma','aprs.menu_notify','aprs.menu_continue','aprs.position_buffer','aprs.record_length']}
 def tokens(a,n):return [x['t'] for x in ins if a is not None and a<=x['a']<a+n]
 store_ok=tokens(get('aprs.store'),4)==['push r4-r11, r15','subi r14, r14, 100'] and tokens((get('aprs.store_copy') or 0)-8,12)==['addi r4, r14, 16','mov r0, r4','ld.w r1, (r14, 0x8)','ld.w r2, (r14, 0xc)','bsr @']
 popup_ok=tokens(get('aprs.popup'),4)==['push r4-r11, r15','subi r14, r14, 100'] and tokens((get('aprs.popup_copy') or 0)-10,14)==['addi r8, r14, 80','mov r0, r8','addu r1, r4, r5','subu r2, r2, r5','bsr @']
 # Code windows matching the unsafe copy preserve the field offsets and missing bound.
 geometry={'reassembly_core_verified':core_ok,'reassembly_buffer_offset':0x5a if core_ok else None,'reassembly_counter_offset':0x384 if core_ok else None,'reassembly_block_bytes':10 if core_ok else None,'redirect_counter_block':81 if core_ok else None,'redirected_block':82 if core_ok else None,'max_complete_stage_bytes':742 if core_ok else None,'aprs_store_layout_verified':store_ok,'aprs_popup_layout_verified':popup_ok,'aprs_store_record_bytes':80 if store_ok else None,'aprs_store_saved_pc_offset':116 if store_ok else None,'aprs_popup_latitude_saved_pc_offset':52 if popup_ok else None}
 features={k:{'resolved':all(get(x)!=None for x in v) and (core_ok if k in ('reassembly','led') else store_ok and popup_ok if k=='aprs' else True),'missing':[x for x in v if get(x)==None],'required_symbols':v} for k,v in required.items()}
 return {'schema':'dm32-firmware-addresses/1','file':Path(path).name,'sha256':im['sha256'],'format':im['format'],'version':im['version'],'startup':s,'geometry':geometry,'symbols':sym,'payload_dependencies':features,'placement':{'bss_end':s['bss_end'],'iram_limit':0x58000,'sram_initialized_end':s['sram_end'],'sram_limit':0x18008000,'reference_flash_agent_window':{'start':0x30e4000,'end':0x30e8000,'complete_image_bytes_present':len(at(im,0x30e4000,0x4000))==0x4000,'all_bytes_erased':at(im,0x30e4000,0x4000)==bytes([255])*0x4000},'warning':'Uninitialized ranges and erased bytes are candidates, not proof of runtime availability. Existing .032 and .049 payload allocations are version-specific.'}}
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('images',type=Path,nargs='+');p.add_argument('--signatures',type=Path,default=DEFAULT_DB);p.add_argument('--out',type=Path,required=True);p.add_argument('--cache',type=Path);a=p.parse_args();db=json.loads(a.signatures.read_text());a.out.mkdir(parents=True,exist_ok=True)
 for path in a.images:
  try:r=scan(path,db,a.cache)
  except Exception as e:r={'file':path.name,'status':'unsupported','error':str(e)}
  out=a.out/(path.stem+'.json');out.write_text(json.dumps(r,indent=2)+'\n');print(path.name,r.get('version',r.get('status')),sum('address' in v for v in r.get('symbols',{}).values()),'symbols',flush=True)
if __name__=='__main__':main()
