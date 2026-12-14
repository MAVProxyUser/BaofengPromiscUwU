#!/usr/bin/env python3
"""Build OTA packets that display the actual repository QR artwork."""
import argparse,hashlib,json,struct,subprocess,shutil
from pathlib import Path
from PIL import Image
import dmr_packet_builder as L
from qr_art_codec import compress,decompress
from build_groan_profiles import ROOT,imm,store,call
RESIDENT=0x56000;STATE=0x56f00;IMAGE=0x50000;COMPRESSED=0x18005000;CHUNK=640

def sha(b):return hashlib.sha256(b).hexdigest()
def fnv(b):
 h=0x811c9dc5
 for x in b:h=((h^x)*0x01000193)&0xffffffff
 return h

def artwork(source):
 im=Image.open(source).convert('RGB').resize((216,216),Image.Resampling.NEAREST).quantize(colors=8,method=Image.Quantize.MEDIANCUT,dither=Image.Dither.NONE);pal=im.getpalette()+[0]*48;pixels=im.tobytes();colors=[((pal[i*3]>>3)<<11)|((pal[i*3+1]>>2)<<5)|(pal[i*3+2]>>3) for i in range(16)];raw=struct.pack('<16H',*colors)+bytes(pixels[i]|pixels[i+1]<<4 for i in range(0,len(pixels),2));packed=compress(raw);assert decompress(packed,len(raw))==raw and COMPRESSED+len(packed)<=0x18008000 and IMAGE+len(raw)<=RESIDENT
 preview=Image.new('RGB',(240,320));rgb=bytearray()
 for index in pixels:
  v=colors[index];rgb.extend(((v>>11)*255//31,((v>>5)&63)*255//63,(v&31)*255//31))
 preview.paste(Image.frombytes('RGB',(216,216),bytes(rgb)),(12,40));return raw,packed,preview

def build(stock,profile,out,cross,raw,packed,source_hash):
 assert sha(stock.read_bytes())==profile['sha256'];a=lambda k:profile['symbols'][k]['address'];assert profile['placement']['bss_end']<=IMAGE and profile['placement']['sram_initialized_end']<=COMPRESSED
 out.mkdir(parents=True,exist_ok=True)
 defs={'RECT_ADDR':hex(a('ui.fill_rect')),'CPS_ORIGINAL':hex(a('cps.transmit')),'POST_ADDR':hex(a('ui.post_event')),'STATE_ADDR':hex(STATE),'TICK_ADDR':hex(a('os.tick')),'DEFCB_ADDR':hex(a('ui.deferred_callback')),'IMAGE_ADDR':hex(IMAGE),'COMPRESSED_ADDR':hex(COMPRESSED),'IMAGE_BYTES':len(raw),'IMAGE_HASH':hex(fnv(raw))+'u','COMPRESSED_BYTES':len(packed),'COMPRESSED_HASH':hex(fnv(packed))+'u'}
 (out/'qr-config.h').write_text(''.join('#define '+k+' '+str(v)+'\n' for k,v in defs.items()));(out/'qr-screen.ld').write_text('ENTRY(poll)\nSECTIONS { . = 0x56000; .text : { *(.text*) __code_end = .; *(.rodata*) } /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) } }\n')
 subprocess.run([cross+'gcc','-mcpu=ck803s','-mlittle-endian','-mno-high-registers','-msoft-float','-Os','-ffreestanding','-fno-builtin','-fno-stack-protector','-I',str(out),'-c',str(ROOT/'tools/qr_resident.c'),'-o',str(out/'qr-screen.o')],check=True)
 subprocess.run([cross+'ld','-T',str(out/'qr-screen.ld'),'-o',str(out/'qr-screen.elf'),str(out/'qr-screen.o')],check=True)
 subprocess.run([cross+'objcopy','-O','binary','-j','.text',str(out/'qr-screen.elf'),str(out/'resident-code.bin')],check=True)
 sy={x.split()[-1]:int(x.split()[0],16) for x in subprocess.check_output([cross+'nm','-n',str(out/'qr-screen.elf')],text=True).splitlines() if len(x.split())==3};body=(out/'resident-code.bin').read_bytes();assert RESIDENT+len(body)<STATE
 idle,stage=a('os.idle_hook'),a('dmr.stage');cleanup=store(a('dmr.counter'),0)+imm(2,a('dmr.rx_state')+14)+imm(3,0)+bytes.fromhex('60aa')
 L.BASE=a('dmr.base');L.BUFFER=a('dmr.buffer');L.COUNTER=a('dmr.counter');plans=[];messages=[];stages=[]
 def save(name,code,extra):
  index=len(messages);plan,content,frames=L.make_plan(idle,struct.pack('<I',stage),mode='complete_exact',tail=bytes(6),stage=code,dst=123,src=1234567,cc=1,seq=index%8);frames=[frames[1]]*64+[frames[0]]*4+frames[1:];plan.update(firmware=profile['version'],firmware_sha256=profile['sha256'],frame_bytes_sha256=L.sha(b''.join(frames)),header_copies=4,**extra);d=out/name;d.mkdir(exist_ok=True)
  for n,b in [('rx-installer.bin',code),('dmr-message.bin',content),('dmr-records.bin',b''.join(frames))]:(d/n).write_bytes(b)
  (d/'plan.json').write_text(json.dumps(plan,indent=2)+'\n');plans.append(plan);messages.append(name);stages.append(code)
 for i,off in enumerate(range(0,len(packed),CHUNK)):
  chunk=packed[off:off+CHUNK]
  def loader(src):return bytes.fromhex('d014')+store(idle,0)+imm(0,COMPRESSED+off)+imm(1,src)+imm(2,len(chunk))+call(a('os.memcpy'))+cleanup+bytes.fromhex('9014')
  first=loader(0);code=loader(stage+len(first))+chunk;assert len(code)<=742
  save('load-%02d'%i,code,{'screen_load':{'address':COMPRESSED+off,'length':len(chunk),'sha256':sha(chunk),'installer_length':len(first),'image_offset':off}})
 # Compile a separate gated CPS callback. It remains a stock response until
 # the renderer has produced the expected decompressed hash and a complete draw.
 (out/'qr-cps.ld').write_text('ENTRY(cps_tx)\nSECTIONS { . = 0x56800; .text : { *(.text*) *(.rodata*) } /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) } }\n')
 subprocess.run([cross+'gcc','-mcpu=ck803s','-mlittle-endian','-mno-high-registers','-msoft-float','-Os','-ffreestanding','-fno-builtin','-fno-stack-protector','-I',str(out),'-c',str(ROOT/'tools/qr_cps_marker.c'),'-o',str(out/'qr-cps.o')],check=True)
 subprocess.run([cross+'ld','-T',str(out/'qr-cps.ld'),'-o',str(out/'qr-cps.elf'),str(out/'qr-cps.o')],check=True)
 subprocess.run([cross+'objcopy','-O','binary','-j','.text',str(out/'qr-cps.elf'),str(out/'qr-cps-code.bin')],check=True)
 cps_code=(out/'qr-cps-code.bin').read_bytes();assert len(cps_code)<=256
 cps_body=cps_code.ljust(256,b'\0')+b'\x06UwU!UwU'+bytes(4);(out/'qr-cps-resident.bin').write_bytes(cps_body)
 def cps_installer(src):return bytes.fromhex('d014')+store(idle,0)+imm(0,0x56800)+imm(1,src)+imm(2,len(cps_body))+call(a('os.memcpy'))+store(STATE+4,0)+store(STATE+8,0)+store(a('cps.tx_slot'),0x56800)+cleanup+bytes.fromhex('9014')
 first=cps_installer(0);cps_stage=cps_installer(stage+len(first))+cps_body;assert len(cps_stage)<=742
 save('prepare-cps',cps_stage,{'qr_cps_marker':{'installer_length':len(first),'resident':0x56800,'resident_length':len(cps_body),'code_length':len(cps_code),'tx_slot':a('cps.tx_slot'),'original_tx':a('cps.transmit'),'reply_hex':'0655775521557755','replies':0x56908,'required_hash':fnv(raw)}})
 def installer(src):return bytes.fromhex('d014')+store(idle,0)+imm(0,RESIDENT)+imm(1,src)+imm(2,len(body))+call(a('os.memcpy'))+store(STATE,0xffffffff)+store(STATE+4,0)+cleanup+store(idle,sy['poll'])+bytes.fromhex('9014')
 first=installer(0);code=installer(stage+len(first))+body;assert len(code)<=742,(profile['version'],len(code))
 layout=dict(source='RepoQRCode.png',source_sha256=source_hash,stage=stage,resident=RESIDENT,resident_length=len(body),code_length=sy['__code_end']-RESIDENT,installer_length=len(first),poll=sy['poll'],draw=sy['draw'],state=STATE,draw_count=STATE+4,observed_hash=STATE+8,idle_hook=idle,deferred_callback=a('ui.deferred_callback'),fill_rect=a('ui.fill_rect'),post_ui=a('ui.post_event'),cps_tx_slot=a('cps.tx_slot'),cps_resident=0x56800,cps_replies=0x56908,stream_window=0x57000,stream_window_bytes=4096,image_bytes=len(raw),image_sha256=sha(raw),image_fnv=fnv(raw),compressed_address=COMPRESSED,compressed_bytes=len(packed),compressed_sha256=sha(packed),width=216,height=216,left=12,top=40,format='16-entry RGB565 palette then low-nibble-first 4bpp pixels; LZSS compressed')
 save('activate',code,{'qr_payload':layout});(out/'manifest.json').write_text(json.dumps({'firmware':profile['version'],'firmware_sha256':profile['sha256'],'messages':messages,'layout':layout},indent=2)+'\n');return plans,stages

def arr(b):return '{'+','.join('0x%02x'%x for x in b)+'}'
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--cross',default=str(ROOT/'build/toolchain/bin/csky-elf-'));p.add_argument('--image',type=Path,default=ROOT/'RepoQRCode.png');p.add_argument('--out',type=Path,default=ROOT/'payloads/qr-code');p.add_argument('--header',type=Path,default=ROOT/'overlay/core/radio/qr_records.h');args=p.parse_args();raw,packed,preview=artwork(args.image);args.out.mkdir(parents=True,exist_ok=True);(args.out/'artwork-palette4.bin').write_bytes(raw);(args.out/'artwork-lzss.bin').write_bytes(packed);preview.save(args.out/'expected.png');items=[];base=ROOT/'build/release/standalone'
 for stock in sorted((base/'stock-images').glob('*.bin')):
  out=args.out/stock.stem
  if out.exists():shutil.rmtree(out)
  profile=json.loads((base/'profiles'/(stock.stem+'.json')).read_text());items.append(build(stock,profile,out,args.cross,raw,packed,sha(args.image.read_bytes())))
 n=len(items[0][0]);loadlen=items[0][0][0]['screen_load']['installer_length'];actmax=max(len(s[-1]) for _,s in items)
 text='// Generated from RepoQRCode.png by tools/build_qr_profiles.py.\n#define QR_MESSAGE_COUNT %du\n#define QR_LOAD_COUNT %du\n#define QR_LOAD_CODE_BYTES %du\n#define QR_ARTWORK_CHUNK %du\n'%(n,n-2,loadlen,CHUNK)
 text+='static const uint8_t qr_artwork[%d] = %s;\n'%(len(packed),arr(packed))
 text+='static const uint8_t qr_load_code[GROAN_PROFILE_COUNT][QR_LOAD_COUNT][QR_LOAD_CODE_BYTES] = {\n'+',\n'.join('{'+','.join(arr(s[i][:loadlen]) for i in range(n-2))+'}' for _,s in items)+'};\n'
 text+='static const uint8_t qr_activate_code[GROAN_PROFILE_COUNT][%d] = {\n'%actmax+',\n'.join(arr(s[-1]) for _,s in items)+'};\n'
 text+='static const uint8_t qr_prepare_code[GROAN_PROFILE_COUNT][%d] = {\n'%max(len(v[-2]) for _,v in items)+',\n'.join(arr(v[-2]) for _,v in items)+'};\n'
 text+='static const uint16_t qr_prepare_length[GROAN_PROFILE_COUNT] = {'+','.join(str(len(v[-2])) for _,v in items)+'};\n'
 text+='static const uint16_t qr_activate_length[GROAN_PROFILE_COUNT] = {'+','.join(str(len(s[-1])) for _,s in items)+'};\n'
 text+='static const uint8_t qr_fixup[GROAN_PROFILE_COUNT][QR_MESSAGE_COUNT][4] = {\n'+',\n'.join('{'+','.join(arr(bytes.fromhex(p['crc_fixup_hex'])) for p in plans)+'}' for plans,_ in items)+'};\n'
 for key,name in [('counter_block_hex','qr_counter'),('actual_redirected_hex','qr_redirect')]:text+='static const uint8_t '+name+'[GROAN_PROFILE_COUNT][10] = {'+','.join(arr(bytes.fromhex(plans[0][key])) for plans,_ in items)+'};\n'
 text+='''static void qr_build_message(uint8_t profile,uint8_t message,uint8_t *out){
 static const uint8_t head[9]={0,0,0,0,0x12,0x27,0x7e,0x27,0x7e};memset(out,0,830);memcpy(out,head,9);
 if(message<QR_LOAD_COUNT){unsigned off=message*QR_ARTWORK_CHUNK,n=sizeof(qr_artwork)-off;if(n>QR_ARTWORK_CHUNK)n=QR_ARTWORK_CHUNK;memcpy(out+18,qr_load_code[profile][message],QR_LOAD_CODE_BYTES);memcpy(out+18+QR_LOAD_CODE_BYTES,qr_artwork+off,n);}
 else if(message==QR_LOAD_COUNT)memcpy(out+18,qr_prepare_code[profile],qr_prepare_length[profile]);
 else memcpy(out+18,qr_activate_code[profile],qr_activate_length[profile]);
 memcpy(out+760,qr_fixup[profile][message],4);memcpy(out+810,qr_counter[profile],10);memcpy(out+820,qr_redirect[profile],10);
}
''';args.header.write_text(text);print('Generated',n,'artwork messages per stock;',len(packed),'compressed bytes; activation',actmax,'bytes')
if __name__=='__main__':main()
