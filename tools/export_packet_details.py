#!/usr/bin/env python3
"""Decode release modem captures and export exact C-SKY payload disassembly."""
import argparse, hashlib, json, struct, subprocess, sys, tempfile
from pathlib import Path
R=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(R/'lib'))
import dmr_packets as P
import dmr_fec as F
from firmware_scan_core import toolchain

def disasm(data,base):
    assembler,objdump=toolchain(R)
    with tempfile.TemporaryDirectory(prefix='uwu-disasm-') as tmp:
        t=Path(tmp);(t/'code.bin').write_bytes(data)
        (t/'code.S').write_text('.text\n.incbin "'+str(t/'code.bin')+'"\n')
        subprocess.run([str(assembler),'-mcpu=ck803','-EL',str(t/'code.S'),'-o',str(t/'code.o')],check=True,capture_output=True)
        text=subprocess.check_output([str(objdump),'-d','--adjust-vma='+hex(base),str(t/'code.o')],text=True)
        return '\n'.join(text.splitlines()[5:])+'\n'

def decode(path,profile):
    symbols=profile['symbols'];buffer=symbols['dmr.buffer']['address'];counter=symbols['dmr.counter']['address']
    lines=['Capture: '+path.name,'SHA256: '+hashlib.sha256(path.read_bytes()).hexdigest(),
           'IDX TIME_MS TYPE DBSN CRC9 RAM_DEST DATA_HEX ASCII / FIELDS']
    rows=[json.loads(x) for x in path.read_text().splitlines() if x.strip()]
    start=rows[0]['t_ns'];left=0;count=0;first=True;message=bytearray();messages=[]
    for i,row in enumerate(rows):
        b=bytes.fromhex(row['payload']);st=row['send_type'];typ=(st>>4)&15;prefix=f'{i:03d} {(row["t_ns"]-start)/1e6:10.3f} '
        if st&8:
            assert len(b)==27
            lc=bytes.fromhex(row['lc']);lines.append(prefix+f'VOICE[{(st>>4)%6}] AMBE72={b[:9].hex()} {b[9:18].hex()} {b[18:].hex()} LC={lc.hex()} GROUP={int((lc[0]&63)==0)} DST={int.from_bytes(lc[3:6],"big")} SRC={int.from_bytes(lc[6:9],"big")}');continue
        if typ==6:
            assert len(b)==12 and F.crc16_ccitt(b[:10],init=0,mask=0x3333)==int.from_bytes(b[10:],'big')
            dpf=b[0]&15
            if dpf==15 and b[0]>>4==1:
                data=b[5:10];addr=(buffer+count)&0xffffffff
                lines.append(prefix+f'PROPRIETARY {b.hex()} DPF=15 SAP=1 APPEND5={data.hex()} RAM_DEST={addr:08x} RETAINED_COUNTER={count:08x} COUNTER_INCREMENT=31')
                count=(count+31)&0xffffffff;left=0;continue
            left=b[8]&127;count=0;first=bool(b[8]&128);message=bytearray()
            lines.append(prefix+f'HEADER {b.hex()} DPF={dpf} GROUP={b[0]>>7} RESPONSE={(b[0]>>6)&1} SAP={b[1]>>4} DST={int.from_bytes(b[2:5],"big")} SRC={int.from_bytes(b[5:8],"big")} FIRST={int(first)} BLOCKS={left} SENDSEQ={(b[9]>>4)&7}');continue
        if typ==7 and left:
            dbsn=b[0]>>1;crc=((b[0]&1)<<8)|b[1];data=b[2:];assert crc==P.block_crc9(data,dbsn),(i,dbsn)
            addr=(buffer+(count if first else dbsn*10))&0xffffffff;ascii_=''.join(chr(x) if 32<=x<127 else '.' for x in data)
            lines.append(prefix+f'DATA {dbsn:3d} {crc:03x} {addr:08x} {data.hex()} {ascii_}'+(' SELECTIVE_RETRY' if not first else ''))
            if addr<=counter and counter+4<=addr+len(data):count=int.from_bytes(data[counter-addr:counter-addr+4],'little')
            count=(count+len(data))&0xffffffff;message.extend(data);left-=1
            if not left and first:
                assert P.payload_crc32(message[:-4])==int.from_bytes(message[-4:],'little')
                messages.append({'bytes':len(message),'sha256':hashlib.sha256(message).hexdigest(),'crc32':message[-4:].hex()})
        else:lines.append(prefix+f'TYPE{typ} {b.hex()}'+(' warmup' if typ==7 else ''))
    assert left==0 or not first,'unfinished ordinary confirmed message'
    return '\n'.join(lines)+'\n',{'modem_commands':len(rows),'messages':messages,'source_sha256':hashlib.sha256(path.read_bytes()).hexdigest()}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,default=R/'build/release/packet-analysis');p.add_argument('--stock-version');a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    from firmware_scan_core import image,at
    from firmware_offsets import proprietary_copy_return
    for pp in sorted((R/'build/release/standalone/profiles').glob('*.json')):
        prof=json.loads(pp.read_text());stock=next((R/'build/release/standalone/stock-images').glob('*-'+prof['sha256'][:12]+'.bin'))
        address=prof['symbols']['dmr.header']['address'];out=a.out/'stock-reassembler'/pp.stem;out.mkdir(parents=True,exist_ok=True)
        (out/'proprietary-header.asm').write_text(disasm(at(image(stock),address,0x200),address))
        (out/'repair-addresses.json').write_text(json.dumps({'stock_sha256':prof['sha256'],'header':hex(address),'five_byte_copy_return':hex(proprietary_copy_return(stock,prof)),'buffer':hex(prof['symbols']['dmr.buffer']['address']),'counter':hex(prof['symbols']['dmr.counter']['address']),'idle_hook':hex(prof['symbols']['os.idle_hook']['address']),'repair_records':207},indent=2)+'\n')
    profiles=R/'build/release/standalone/profiles';profile=json.loads((profiles/'DM32.01.01.049-03107b6f600e.json').read_text());manifest={}
    for name in ['uwu','uwu-moan','moan','groan','uwu-groan','cps-uwu','cps-uwu-moan','cps-uwu-groan','qr-code','uwu-qr-code']:
        text,receipt=decode(R/'build/release/qemu-proof/menu-modes'/name/'sender-bursts.jsonl',profile)
        (a.out/(name+'-decoded.txt')).write_text(text);manifest[name]=receipt
    for folder in sorted((R/'payloads/groan').iterdir()):
        if not (folder/'plan.json').exists() or (a.stock_version and not folder.name.startswith(a.stock_version+'-')):continue
        plan=json.loads((folder/'plan.json').read_text());out=a.out/folder.name;out.mkdir(exist_ok=True)
        code=(folder/'rx-installer.bin').read_bytes();resident=(folder/'resident-code.bin').read_bytes();stage=plan['led_payload']['stage']
        (out/'installer.asm').write_text(disasm(code[:-len(resident)],stage))
        (out/'resident.asm').write_text(disasm(resident,plan['led_payload']['resident']))
        prof=json.loads((profiles/(folder.name+'.json')).read_text())
        text,receipt=decode(R/'build/release/qemu-proof/groan-stock-matrix'/folder.name/'sender-bursts.jsonl',prof)
        (out/'decoded.txt').write_text(text);manifest[folder.name]=receipt
    for folder in sorted((R/'payloads/cps-uwu').iterdir()):
        if not (folder/'plan.json').exists() or (a.stock_version and not folder.name.startswith(a.stock_version+'-')):continue
        plan=json.loads((folder/'plan.json').read_text());out=a.out/'cps-uwu'/folder.name;out.mkdir(parents=True,exist_ok=True)
        code=(folder/'rx-installer.bin').read_bytes();resident=(folder/'resident-code.bin').read_bytes();layout=plan['cps_uwu']
        (out/'installer.asm').write_text(disasm(code[:-len(resident)],layout['stage']))
        (out/'resident.asm').write_text(disasm(resident[:0x100],layout['resident']))
        prof=json.loads((profiles/(folder.name+'.json')).read_text())
        text,receipt=decode(R/'build/release/qemu-proof/cps-stock-matrix'/folder.name/'sender-bursts.jsonl',prof)
        (out/'decoded.txt').write_text(text);manifest['cps-uwu/'+folder.name]=receipt
    for family in ('cps-uwu-groan','cps-uwu-moan'):
      for folder in sorted((R/'payloads'/family).iterdir()):
        if not (folder/'plan.json').exists() or (a.stock_version and not folder.name.startswith(a.stock_version+'-')):continue
        plan=json.loads((folder/'plan.json').read_text());out=a.out/family/folder.name;out.mkdir(parents=True,exist_ok=True)
        code=(folder/'rx-installer.bin').read_bytes();resident=(folder/'resident-code.bin').read_bytes();led=(folder/'led-resident-code.bin').read_bytes() if family.endswith('groan') else b'';layout=plan['cps_uwu']
        (out/'installer.asm').write_text(disasm(code[:-len(resident)-len(led)],layout['stage']))
        (out/'cps-resident.asm').write_text(disasm(resident[:0x100],layout['resident']))
        if led:(out/'led-resident.asm').write_text(disasm(led,plan['led_payload']['resident']))
        prof=json.loads((profiles/(folder.name+'.json')).read_text())
        source_family='cps-groan-stock-matrix' if family.endswith('groan') else 'cps-moan-stock-matrix'
        text,receipt=decode(R/'build/release/qemu-proof'/source_family/folder.name/'sender-bursts.jsonl',prof)
        (out/'decoded.txt').write_text(text);manifest[family+'/'+folder.name]=receipt
    for folder in sorted((R/'payloads/qr-code').iterdir()):
        if not (folder/'manifest.json').exists() or (a.stock_version and not folder.name.startswith(a.stock_version+'-')):continue
        m=json.loads((folder/'manifest.json').read_text());out=a.out/'qr-code'/folder.name;out.mkdir(parents=True,exist_ok=True);layout=m['layout'];resident=(folder/'resident-code.bin').read_bytes()
        (out/'resident.asm').write_text(disasm(resident[:layout['code_length']],layout['resident']))
        (out/'cps-marker.asm').write_text(disasm((folder/'qr-cps-code.bin').read_bytes(),layout['cps_resident']))
        (out/'artwork-data.json').write_text(json.dumps(layout,indent=2)+'\n')
        for name in m['messages']:
            plan=json.loads((folder/name/'plan.json').read_text());code=(folder/name/'rx-installer.bin').read_bytes();length=(plan.get('screen_load') or plan.get('qr_cps_marker') or plan['qr_payload'])['installer_length'];(out/(name+'.asm')).write_text(disasm(code[:length],layout['stage']))
        prof=json.loads((profiles/(folder.name+'.json')).read_text());text,receipt=decode(R/'build/release/qemu-proof/qr-regression'/folder.name/'qr-code/sender-bursts.jsonl',prof)
        (out/'decoded.txt').write_text(text);manifest['qr-code/'+folder.name]=receipt
    (a.out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n');print('Exported',len(manifest),'decoded captures and all version-specific payload disassemblies')
if __name__=='__main__':main()
