#!/usr/bin/env python3
"""Build a hash-bound stock receiver with read-only DBG2 and loader recovery."""
import argparse,hashlib,json,os,re,struct,subprocess,sys,zlib
from pathlib import Path
from firmware_scan_core import image,at,disassemble
R=Path(__file__).resolve().parents[1];XIP=0x3000000;END=0x30e8000

def sha(b):return hashlib.sha256(b).hexdigest()
def target(pc,b):
 h,l=struct.unpack('<HH',b);v=h<<16|l
 if v&0xfc000000!=0xe0000000:raise ValueError('not bsr at '+hex(pc))
 n=v&0x3ffffff;return (pc+2*(n-(0x4000000 if n&0x2000000 else 0)))&0xffffffff
def branch(pc,to):
 n=(to-pc)//2
 if (to-pc)%2 or not -(1<<25)<=n<(1<<25):raise ValueError('branch range')
 v=0xe0000000|(n&0x3ffffff);return struct.pack('<HH',v>>16,v&65535)
def build(stock,out,cross,rx_ring=False,voice_pcm=False,rx_gate=False):
 assert not rx_gate or rx_ring,'--rx-gate requires --rx-ring'
 out=out.resolve();out.mkdir(parents=True,exist_ok=False);original=image(stock);im=original;root=R/'build/release/standalone'
 if original['version']=='DM32.00.01.048':
  im=image(root/'fixtures/DM32.00.01.048-full-stock.bin');assert im['body'][:len(original['body'])]==original['body']
 profiles=[json.loads(p.read_text()) for p in (root/'profiles').glob('*.json')];prof=next(p for p in profiles if p['sha256']==original['sha256']);sy=lambda n:prof['symbols'][n]['address'];assert prof['placement']['bss_end']<=0x50000
 os.environ['CSKY_CROSS']=cross;ins=disassemble(im,R,R/'build/firmware-scan-cache')
 if voice_pcm:
  assert not rx_ring,'PCM capture and packet ring share RAM'
  assert original['sha256']=='03107b6f600e7fa95105af8324cff349c0f17fe30db249c14d11e79baa8da97a','PCM trace is verified for ordinary .049 only'
  assert [x['a'] for x in ins if x['m']=='bsr' and x['o']==hex(0x16cdc)]==[0x1639e,0x2ecde,0x2ee62,0x2ef2c]
 header_sites=[x['a'] for x in ins if x['m']=='bsr' and x['o']==hex(sy('dmr.header'))];assert len(header_sites)==1
 dispatcher=[x['a'] for x in ins if x['a']<header_sites[0] and x['m']=='push' and 'r15' in x['o']][-1];dispatch_sites=[x['a'] for x in ins if x['m']=='bsr' and x['o']==hex(dispatcher)];assert len(dispatch_sites)==1 and header_sites[0]-dispatcher<4096
 status_ins=next(x for x in ins if x['a']==dispatcher+2);assert status_ins['m']=='lrw' and status_ins['o'].startswith('r3,');status_address=status_ins['v'];assert next(x for x in ins if x['a']==dispatcher+4)['t']=='ld.w r3, (r3, 0x0)'
 app=im['body'][0x300c000-im['base']:END-im['base']];app+=b'\xff'*(END-0x300c000-len(app));assert len(app)==0xdc000
 base=(0x300c000+len(app.rstrip(b'\xff'))+127)&~127;assert base<END
 loader_full=image(root/'fixtures/DM32.00.01.048-full-stock.bin');loader=at(loader_full,0x3001000,0x39a8);assert at(loader_full,0x30010c4,32)==struct.pack('<8I',0x18000800,0x18000844,0x3001d00,0x10000,0x12a60,0x3001f48,0x12a60,0x17090)
 main=target(0x300c074,at(im,0x300c074,4));timeget=target(0x1024e,at(im,0x1024e,4));assert struct.pack('<I',sy('os.tick')) in at(im,timeget,80);assert at(im,0x1064c,12)==bytes.fromhex('31140ed42d1ceedd0e2002c0')
 def run(args):subprocess.run(list(map(str,args)),cwd=out,check=True,stdout=subprocess.DEVNULL)
 def asm(src,name,addr):
  run([cross+'as','-mcpu=ck803','-EL',src,'-o',name+'.o']);run([cross+'ld','-Ttext='+hex(addr),'-e',hex(addr),'-o',name+'.elf',name+'.o']);run([cross+'objcopy','-O','binary','-j','.text',name+'.elf',name+'.bin']);return (out/(name+'.bin')).read_bytes()
 src=R/'tools/dbg2_source';asm(src/'vendor_loader_task.S','loader-task',0x17100);transition=asm(src/'vendor_loader_entry.S','loader-transition',0x54000)
 (out/'loader_generated.h').write_text('#define LOADER_CRC '+hex(zlib.crc32(loader))+'u\nstatic const unsigned char loader_transition[]={'+','.join(hex(x) for x in transition)+'};\n')
 values={'DBG_RAM_END':0x54000,'DBG_EVENTS_N':16,'DBG_STATE_ADDR':0x51000,'DBG_SHADOW_ADDR':0x51800,'DBG_SHADOW_SIZE':0x1000,'DBG_TXBUF_ADDR':0x52800,'DBG_RXBUF_ADDR':0x52a20,'DBG_RESETCODE_ADDR':0x52c40,'DBG_CANARY_ADDR':0x52e00,'DBG_CANARY_END':0x53000,'DBG_SVCSTK_BASE':0x53000,'DBG_SVCSTK_TOP':0x53800,'DBG_FLTSTK_BASE':0x53800,'DBG_FLTSTK_TOP':0x54000,'T_OSTIMEGET':timeget,'T_MAIN':main,'T_OSTCBCURPTR':sy('os.current_tcb'),'T_OSTICKCTR':sy('os.tick'),'T_OSINTNESTING':sy('os.tick')+8,'T_OSIDLECTR':sy('os.current_tcb')+20,'T_TICKHOOK_PTR':sy('os.tick_hook'),'T_IRAM_TEXT_END':im['startup']['iram_end']}
 layout=(src/'dbg2_layout.h').read_text()
 for k,v in values.items():layout,n=re.subn(r'(#define\s+'+k+r'\s+)\S+',lambda m:m[1]+hex(v),layout,count=1);assert n==1,k
 (out/'dbg2_layout.h').write_text(layout)
 c=(src/'dbg2.c').read_text().replace('#include "dbg2_layout.h"','#include "dbg2_layout.h"\n#include "loader_generated.h"\nextern void trace_init(void);').replace('S->magic = STATE_MAGIC;             /* last:', 'trace_init();\n    S->magic = STATE_MAGIC;             /* last:')
 # Keep observations and reset; remove arbitrary writes/calls and watch programming.
 c=c.replace('    uart_guard();\n    prev = S->tick_hook_prev;', '    uart_guard();\n    if ((UART_LSR & LSR_DR) && !(UART_LCR & LCR_DLAB) && !quiet_now()) { u32 ctx=S->svc_ctx; S->svc_ctx=CTX_NONE; dbg_frame(); S->svc_ctx=ctx; }\n    prev = S->tick_hook_prev;')
 c=c.replace('S->cfg[CFG_CLAIM_IDLE] = 6000u;', 'S->cfg[CFG_CLAIM_IDLE] = 0u;')
 c=c.replace('if (!S->uart_claimed) { return; }\n    if (S->cfg[CFG_CLAIM_IDLE]', 'if (!S->uart_claimed) { if (S->cfg[CFG_UART_CLAIM] && (!S->quiet_until || (s32)(os_tick()-S->quiet_until)>=0)) { uart_claim(); } else { return; } }\n    if (S->cfg[CFG_CLAIM_IDLE]')
 c=re.sub(r'^    case CMD_(?:POKE|WRITEW|MODIFY|CALL|WATCH_[A-Z_]+):[^\n]*\n','',c,flags=re.M)
 extra='static void cmd_vendor_loader(const u8*p,u32 len){u32 c=0xffffffffu;if(len!=4||rd32(p)!=0x544f4f42u){reply(0x5f,ST_BAD_ARGS,0,0);return;}for(u32 i=0;i<0x39a8;i++)c=crc_byte(c,*(const volatile u8*)(0x03001000u+i));if(~c!=LOADER_CRC){reply(0x5f,ST_BAD_STATE,0,0);return;}reply(0x5f,ST_OK,0,0);tx_drain();set_psr(get_psr()&~0x40u);memcpy((void*)0x54000,loader_transition,sizeof(loader_transition));((void(*)(void))0x54000)();for(;;){}}\n'
 c=c.replace('static void dispatch(u32 cmd,',extra+'static void dispatch(u32 cmd,').replace('case CMD_PING:         cmd_ping(); break;','case CMD_PING:         cmd_ping(); break;\n    case 0x5f:             cmd_vendor_loader(p,len); break;');(out/'dbg2.c').write_text(c);(out/'dbg2_entry.S').write_text((src/'dbg2_entry.S').read_text());(out/'link.ld').write_text((src/'link.ld').read_text().replace('0x030e1080',hex(base)))
 # 0x50c00..0x50fff follows the reduced 16-entry event ring and precedes DBG_STATE.
 trace='''typedef unsigned u32;\n#define W(a) (*(volatile u32*)(a))\n#define T ((volatile u32*)0x50c00)\ntypedef u32(*handler)(u32,u32,u32,u32);\nvoid trace_init(void){for(u32 i=0;i<90;i++)T[i]=0;T[0]=0x32585254;}\nu32 trace_header(u32 a,u32 b,u32 c,u32 d){T[1]++;return ((handler)HEADER)(a,b,c,d);}\nu32 trace_block(u32 a,u32 b,u32 c,u32 d){T[2]++;T[3]=W(COUNTER);T[4]=W(TICK);u32 r=((handler)BLOCK)(a,b,c,d);T[5]=W(COUNTER);if(T[3]!=T[5])T[6]++;return r;}\n'''
 trace+='u32 trace_dispatch(u32 a,u32 b,u32 c,u32 d){u32 raw=W(STATUS),type=(raw>>8)&15,kind=raw&3;T[7]++;T[8+type*4+kind]++;T[72]=type;T[73]=kind;T[74]=raw;T[75]=W(TICK);for(u32 i=0;i<12;i++)((volatile unsigned char*)&T[76])[i]=*((volatile unsigned char*)(0x160004b0+i));if(type==6){T[79]++;for(u32 i=0;i<3;i++)T[80+i]=T[76+i];T[83]=type;T[84]=kind;T[85]=raw;T[86]=T[75];}T[87]=W(0x11000390);T[88]=W(0x11000384);T[89]=W(FREQ)*10;return ((handler)DISPATCH)(a,b,c,d);}'
 if rx_ring:
  # DBG2 occupies 0x50000..0x54000. The LED resident starts at 0x56000.
  # The loader transition may reuse the ring only after IRQs are disabled.
  trace=trace.replace('i<90','i<96').replace('T[0]=0x32585254;','T[0]=0x32585254;T[91]=0x32475252;T[92]=256;T[93]=0x54000;T[94]=32;')
  trace=trace.replace('T[1]++;return','T[1]++;if(T[95])W(T[95]+28)|=1;return')
  trace=trace.replace('T[2]++;T[3]','T[2]++;if(T[95])W(T[95]+28)|=2;T[3]')
  trace=trace.replace('return ((handler)DISPATCH)(a,b,c,d);',
   'volatile u32*p=0;if(type==3||type==6||type==7){p=(volatile u32*)(0x54000+((T[90]++)&255)*32);p[0]=W(TICK);p[1]=raw;p[2]=W(COUNTER);p[3]=0xffffffffu;p[4]=T[76];p[5]=T[77];p[6]=T[78];p[7]=((u32)*(volatile unsigned char*)(BASE+0xb)<<8)|((u32)*(volatile unsigned char*)(BASE+1)<<16);T[95]=(u32)p;}u32 r=((handler)DISPATCH)(a,b,c,d);if(p){p[3]=W(COUNTER);if(p[2]!=p[3])p[7]|=4;}T[95]=0;return r;')
  if rx_gate:
   assert original['sha256']=='03107b6f600e7fa95105af8324cff349c0f17fe30db249c14d11e79baa8da97a','dispatcher gate addresses are verified for ordinary .049 only'
   trace=trace.replace('T[95]=(u32)p;', 'p[7]|=(W(0x3be8c)&1u)<<24;for(u32 z=0;z<4;z++)p[7]|=((u32)(*(volatile unsigned char*)(0x3c604+z)==1u))<<(25+z);p[7]|=((u32)*(volatile unsigned char*)0x33cad&7u)<<29;T[95]=(u32)p;')
 for k,v in [('STATUS',status_address),('FREQ',sy('radio.frequency_pair')),('DISPATCH',dispatcher),('HEADER',sy('dmr.header')),('BLOCK',sy('dmr.block')),('COUNTER',sy('dmr.counter')),('TICK',sy('os.tick')),('BASE',sy('dmr.base'))]:trace=trace.replace(k,hex(v)+'u')
 if voice_pcm:
  trace=trace.replace('i<90','i<96').replace('T[0]=0x32585254;','T[0]=0x32585254;T[90]=0x324d4350;T[91]=0;T[92]=16000;T[93]=0x54000;T[94]=0;T[95]=0;')
  trace+='\ntypedef u32(*decoder)(u32,u32,u32,u32,u32,u32,u32);\nstatic unsigned char ulaw(int v){u32 sign=0,ex=7,mask=0x4000;if(v<0){sign=0x80;v=-v;}if(v>32635)v=32635;v+=132;while(ex&&!(v&mask)){ex--;mask>>=1;}return ~(sign|(ex<<4)|((v>>(ex+3))&15));}\nu32 trace_pcm(u32 wave,u32 count,u32 bits,u32 d,u32 e,u32 f,u32 g){u32 r=((decoder)0x16cdc)(wave,count,bits,d,e,f,g);T[94]++;if(count==80&&T[91]+20<=T[92]){volatile unsigned char*out=(volatile unsigned char*)(T[93]+T[91]);const short*in=(const short*)wave;for(u32 i=0;i<20;i++){int v=(int)in[i*4]+in[i*4+1]+in[i*4+2]+in[i*4+3];out[i]=ulaw(v/4);}T[91]+=20;}else T[95]++;return r;}\n'
 (out/'trace.c').write_text(trace)
 flags=['-mcpu=ck803s','-mlittle-endian','-msoft-float','-Os','-ffreestanding','-fno-builtin','-fno-tree-loop-distribute-patterns','-fno-stack-protector','-fno-common','-fno-pic','-ffunction-sections','-fdata-sections','-fno-asynchronous-unwind-tables','-I',str(out)]
 for n in ['dbg2','trace']:run([cross+'gcc',*flags,'-c',out/(n+'.c'),'-o',n+'.o'])
 run([cross+'gcc',*flags,'-c',out/'dbg2_entry.S','-o','entry.o']);run([cross+'ld','--gc-sections','-T','link.ld','-Map','dbg2.map','-u','trace_header','-u','trace_block','-u','trace_dispatch',*(['-u','trace_pcm'] if voice_pcm else []),'-o','dbg2.elf','dbg2.o','trace.o','entry.o']);run([cross+'objcopy','-O','binary','-j','.blob','dbg2.elf','dbg2-blob.bin'])
 symbols={x.split()[-1]:int(x.split()[0],16) for x in subprocess.check_output([cross+'nm','-n',str(out/'dbg2.elf')],text=True).splitlines() if len(x.split())==3};blob=bytearray((out/'dbg2-blob.bin').read_bytes());assert base+len(blob)<=END;off=symbols['dbg_build_id']-base;blob[off:off+4]=bytes(4);bid=zlib.crc32(blob);struct.pack_into('<I',blob,off,bid);(out/'dbg2-blob.bin').write_bytes(blob)
 os.environ['CSKY_CROSS']=cross;ins=disassemble(im,R,R/'build/firmware-scan-cache');sites=[(0x300c074,'_dbg_boot'),(0x1024e,'_dbg_tramp')]+[(pc,'trace_dispatch') for pc in dispatch_sites]
 if voice_pcm:sites += [(pc,'trace_pcm') for pc in [0x2ecde,0x2ee62,0x2ef2c]]
 for address,name in [(sy('dmr.header'),'trace_header'),(sy('dmr.block'),'trace_block')]:
  found=[x['a'] for x in ins if x['m']=='bsr' and x['o'].split('//')[0].strip()==hex(address)];assert found,(name,hex(address));sites += [(pc,name) for pc in found]
 patched=bytearray(app);changes=[]
 for pc,name in sites:
  flash=im['startup']['iram_flash']+pc-im['startup']['iram_start'] if im['startup']['iram_start']<=pc<im['startup']['iram_end'] else pc;off=flash-0x300c000;old=bytes(patched[off:off+4]);assert old==at(im,pc,4);new=branch(pc,symbols[name]);patched[off:off+4]=new;changes.append({'runtime':hex(pc),'flash':hex(flash),'before':old.hex(),'after':new.hex(),'symbol':name})
 off=base-0x300c000;assert patched[off:off+len(blob)]==b'\xff'*len(blob);patched[off:off+len(blob)]=blob;(out/'receiver-application.bin').write_bytes(patched)
 # Wrapper takes only the application region; never writes the device loader or per-unit sector.
 subprocess.run([sys.executable,str(R/'build/release/serial-flasher/serial_loader.py'),'--model','dm32',str(out/'receiver-application.bin'),'--wrap',str(out/'receiver-vendor-update.bin')],check=True,stdout=subprocess.DEVNULL)
 report={'stock':stock.name,'stock_version':original['version'],'stock_sha256':original['sha256'],'application_sha256':sha(patched),'vendor_sha256':sha((out/'receiver-vendor-update.bin').read_bytes()),'blob_base':base,'blob_bytes':len(blob),'build_id':bid,'loader_crc32':zlib.crc32(loader),'trace_address':0x50c00,'trace_words':96 if rx_ring else 90,'rx_ring':{'address':0x54000,'capacity':256,'record_bytes':32,'metadata':0x50d68} if rx_ring else None,'dispatch_original':dispatcher,'dispatch_status_address':status_address,'layout':values,'splices':changes,'symbols':symbols,'read_only_monitor':True,'rx_gate':bool(rx_gate)};(out/'manifest.json').write_text(json.dumps(report,indent=2)+'\n');print(original['version'],len(blob),'bytes at',hex(base),flush=True)
 if voice_pcm:
  report.update(trace_words=96,voice_pcm={'address':0x54000,'capacity_samples':16000,'metadata':0x50d68,'rate':2000,'sample_bytes':1,'encoding':'mulaw','decoder':0x16cdc,'callsites':[0x2ecde,0x2ee62,0x2ef2c]});(out/'manifest.json').write_text(json.dumps(report,indent=2)+'\n')
 return report
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--stock',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--cross',default=str(R/'build/toolchain/bin/csky-elf-'));p.add_argument('--rx-ring',action='store_true',help='Record the last 256 CSBK/header/data dispatches for byte-exact receive diagnosis');p.add_argument('--voice-pcm',action='store_true',help='Passively save .049 native AMBE decoder PCM in otherwise unused RAM');p.add_argument('--rx-gate',action='store_true',help='Include verified .049 dispatcher slot/active-state gates in ring flags');a=p.parse_args();build(a.stock,a.out,a.cross,a.rx_ring,a.voice_pcm,a.rx_gate)
