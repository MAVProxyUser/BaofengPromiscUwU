#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Kevin Finisterre
"""Exercise the real PromiscUwU UI and modem against a stock DM32 QEMU radio."""
import argparse, contextlib, hashlib, json, os, socket, struct, subprocess, sys, threading, time
from pathlib import Path

def full_lc(mask):
    # Ordinary group voice announcement: station 123 calling TG 9.
    data = bytes.fromhex('00000000000900007b')
    def mul(a,b):
        p=0
        while b:
            if b&1:p^=a
            a=((a<<1) ^ (0x11d if a&0x80 else 0))&255;b>>=1
        return p
    r2=r1=r0=0
    for b in data:
        f=b^r2;r2,r1,r0=r1^mul(f,14),r0^mul(f,56),mul(f,64)
    return data+bytes(x^mask for x in (r2,r1,r0))

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--research',type=Path)
    ap.add_argument('--stock',type=Path,help='Arbitrary vendor .bin receiver; hash/profile verified')
    ap.add_argument('--trace-loads',action='store_true',help='Read each staged artwork chunk during the native inter-message quiet gap')
    ap.add_argument('--diagnose-first',action='store_true',help='Stop after the first native message and save read-only dispatch evidence')
    ap.add_argument('--derived',type=Path,help='Optional matching, already-validated DBG2 receiver directory')
    ap.add_argument('--no-screenshots',action='store_true')
    ap.add_argument('--ptt',action='store_true',help='Hear a real stock-emulator PTT call instead of injecting link control')
    ap.add_argument('--source',type=Path,required=True)
    ap.add_argument('--sender',type=Path,required=True,help='Full emulator-only sender image')
    ap.add_argument('--qemu',type=Path,help='Alternative local QEMU binary')
    ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--port',type=int,default=41580)
    ap.add_argument('--direct',action='store_true',help='Use the PromiscUwU serial send command')
    ap.add_argument('--mode',choices=['qr-code','uwu-qr-code'],default='qr-code')
    ap.add_argument('--auto',action='store_true',help='Enable Auto moan and exercise reception-triggered send')
    ap.add_argument('--manual',action='store_true',help='Fill the front-panel manual send form')
    a=ap.parse_args();r=a.research.resolve() if a.research else Path(__file__).resolve().parents[1]/"build/emulator";a.out=a.out.resolve();a.out.mkdir(parents=True,exist_ok=False)
    if a.auto and a.mode!='moan':ap.error('--auto exercises the Moan-only automatic mode')
    release=r/'local_evidence/releases/BaoFengMemoryCorruption-stock'
    sys.path[:0]=[str(a.source.resolve()/'tools/rfoundry')]
    from qemu_runtime import machine,word,read_pc,read_mem
    from gdb_rsp import read_all_regs
    from payload_passwords import passwords
    unlock=passwords(a.source/'build/classic-test/rfoundry_dm32.elf') if (a.source/'build/classic-test/rfoundry_dm32.elf').exists() else passwords(Path(__file__).resolve().parents[1]/'build/release/baofeng-promiscuwu.elf')
    from rfoundry.debuglink import Link
    import serial
    qemu=a.qemu.resolve() if a.qemu else r/'qemu/build/qemu-system-cskyv2';bios=r/'qemu/pc-bios'
    os.environ.update(QEMU_BINARY=str(qemu),QEMU_BIOS=str(bios))
    receiver_image=release/'firmware/dm32-01.01.049-emulator.bin'
    layout={'dmr.counter':0x3c5e0,'os.tick':0x426d0,'os.idle_hook':0x426c4}
    stock_receipt=None
    if a.stock:
        from prepare_matrix_image import prepare
        receiver_image=a.out/'QEMU_ONLY_receiver.bin';stock_receipt=prepare(a.stock,receiver_image)
        layout={k:v.get('address') for k,v in stock_receipt['profile']['symbols'].items()}
    if a.derived:
        derived=json.loads((a.derived/'manifest.json').read_text());assert derived['stock_sha256']==stock_receipt['stock_sha256'];receiver_image=a.derived/'qemu/QEMU_ONLY_receiver.bin'
    b=a.port; fixture=r/'local_evidence/persistent/private-codeplug-01/QEMU_ONLY_private_datachip.bin'
    env={'DM32_ADC_CH2':'0x2e0','DM32_SPINOR':str(fixture)}
    receiver_env={**env,'DM32_PCM_CLOCK':'1','DM32_BURST_CAPTURE':a.out/'receiver-bursts.jsonl',**({'DM32_PTT':'12000:8000' if a.auto else '12000:1500','DM32_KEYLOG':'1'} if a.ptt else {}),'DM32_DMR_LINK_BIND':b,'DM32_DMR_LINK_PEER':b+4,
                  'DM32_MODEM_LOG':a.out/'receiver-modem.log','DM32_GRAMDUMP':a.out/'receiver.rgb565'}
    sender_env={**os.environ,**env,'DM32_PCM_CLOCK':'1','DM32_BURST_CAPTURE':str(a.out/'sender-bursts.jsonl'),'DM32_DMR_LINK_BIND':str(b+1),'DM32_DMR_LINK_PEER':str(b+2),
                'DM32_MODEM_LOG':str(a.out/'sender-modem.log'),'DM32_GRAMDUMP':str(a.out/'sender.rgb565'),'DM32_GRAMSEQ':'0' if a.no_screenshots else '1'}
    target_records=[];target_voice=[];records=[];voice_records=[];led_samples=[];auth_checks={};stop=threading.Event();first_record=threading.Event();receiver_ready=threading.Event()
    receiver_ready.set()
    def bridge(sock):
        sock.settimeout(.2)
        while not stop.is_set():
            try:frame,_=sock.recvfrom(2048)
            except socket.timeout:continue
            (voice_records if frame[:4]==b'DMR3' else records).append(frame);first_record.set()
            if not receiver_ready.wait(35):return
            sock.sendto(frame,('127.0.0.1',b))
    def bridge_target(sock):
        sock.settimeout(.2)
        while not stop.is_set():
            try:frame,_=sock.recvfrom(2048)
            except socket.timeout:continue
            (target_voice if frame[:4]==b'DMR3' else target_records).append(frame);sock.sendto(frame,('127.0.0.1',b+1))
    def state(c):
        return {'pc':read_pc(c)[0],'counter':word(c,layout['dmr.counter']),'tick':word(c,layout['os.tick']),
                'registers':read_all_regs(c),'counter_address':hex(layout['dmr.counter']),'tick_address':hex(layout['os.tick']), 'idle_hook':word(c,layout['os.idle_hook']), 'led_count':word(c,0x56100), 'gpio':word(c,0x14100000),'cps_tx':word(c,layout['cps.tx_slot']),'cps_replies':word(c,0x56908),'qr_draws':word(c,0x56f04),'qr_image_hash':word(c,0x56f08),**({'dbg_state_magic':word(c,derived['layout']['DBG_STATE_ADDR']+0xe0)} if a.derived else {})}
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock, socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as back, (a.out/'sender.log').open('w') as log:
        back.bind(('127.0.0.1',b+4));reverse=threading.Thread(target=bridge_target,args=(back,),daemon=True);reverse.start()
        sock.bind(('127.0.0.1',b+2));worker=threading.Thread(target=bridge,args=(sock,),daemon=True);worker.start()
        try:
            with machine(receiver_image,a.out/'receiver.log',receiver_env) as (c,receiver_serial):
                c.send_packet('c');time.sleep(7);c.sock.sendall(b'\x03');c.read_packet();before=state(c)
                proc=subprocess.Popen([str(qemu),'-M','dm32','-cpu','ck803','-L',str(bios),'-display','none','-monitor','none',
                    '-serial',f'tcp:127.0.0.1:{b+3},server,nowait','-S','-gdb',f'tcp:127.0.0.1:{b+5}','-kernel',str(a.sender.resolve())],env=sender_env,stdout=log,stderr=log)
                from gdb_rsp import RspClient
                sc=None
                try:
                    for _ in range(100):
                        try:sc=RspClient('127.0.0.1',b+5,timeout=10);break
                        except OSError:time.sleep(.1)
                    if sc is None:raise RuntimeError('Sender GDB unavailable')
                    sc.command('?');sc.send_packet('c')
                    time.sleep(8)
                    d=Link.__new__(Link);d.s=serial.serial_for_url(f'socket://127.0.0.1:{b+3}',timeout=.05);d.timeout=25;d.seq=0x40
                    try:
                        version=d.version();print(version,flush=True)
                        def request(cmd,payload):
                            result=d.request(cmd,payload);time.sleep(.4);return result
                        request(0x0a,b'\x05'+struct.pack('<I',145525000))
                        request(0x0a,bytes([31,1,1,1]))
                        time.sleep(1)
                        views={'channel':d.request(9,b'\x01').hex(),'dmr':d.request(9,b'\x02').hex()}
                        if a.ptt and not a.auto:
                            # Actual GPIO PTT drives the stock target's own modem TX path.
                            c.send_packet('c')
                            deadline=time.monotonic()+40
                            while not any(f[:4]==b'DMR2' and f[10]==2 for f in target_records) and time.monotonic()<deadline:time.sleep(.05)
                            assert any(f[:4]==b'DMR2' and f[10]==2 for f in target_records),'stock PTT terminator was not observed'
                            time.sleep(.4);c.sock.sendall(b'\x03');c.read_packet()
                        elif not a.auto:
                            for typ,mask in [(1,0x96)]*4+[(2,0x99)]:
                                payload=full_lc(mask)
                                frame=b'DMR2'+struct.pack('>I',145525000)+bytes([1,0,typ,len(payload)])+payload.ljust(24,b'\0')
                                sock.sendto(frame,('127.0.0.1',b+1));time.sleep(.06)
                            time.sleep(2)
                        # Start both radios together for the test. The RX shim does not
                        # model RF carrier wake-up from stock's long-idle power saver.
                        # Drive the normal sender menu, or the serial equivalent.
                        if a.auto:
                            request(6,b'\x02')
                            request(0x0a,bytes([35,0,2])+struct.pack('<II',144125000,145525000))
                            def key(action):return request(6,bytes([0,action,0,0]))
                            key(24)
                            for _ in range(5):key(2)
                            key(5) # Open password gate
                            for digit in str(unlock['radio_moan_request']['decimal']):key(9+int(digit))
                            key(5) # Auto moan ON
                            for _ in range(5):key(1)
                            key(5) # Start scan (the explicit VFO tune above stopped it)
                            c.send_packet('c')
                            if not a.ptt:
                                for i in range(100):
                                    typ,mask=(1,0x96) if i<99 else (2,0x99)
                                    payload=full_lc(mask)
                                    frame=b'DMR2'+struct.pack('>I',145525000)+bytes([1,0,typ,len(payload)])+payload.ljust(24,b'\0')
                                    sock.sendto(frame,('127.0.0.1',b+1));time.sleep(.06)
                            if not first_record.wait(60):raise RuntimeError('Auto moan did not transmit after the target announcement')
                        elif a.direct:
                            # Keep the stock guest at the same fresh RX point while
                            # exercising the sender's password screen. The model
                            # does not reproduce physical carrier wake from long-idle
                            # stock power saving. No guest memory is changed.
                            if False:c.send_packet('c')
                            request(0x0e,bytes([0x70])+struct.pack('<BIIBBI',['uwu','uwu-moan','moan','groan','uwu-groan','cps-uwu','cps-uwu-moan','cps-uwu-groan','qr-code','uwu-qr-code'].index(a.mode),123,9,1,1,145525000))
                            if True:
                                def auth_screen():return d.request(9,b'\x06')[5:].decode('ascii','replace')
                                def auth_key(n):request(6,bytes([0,n,0,0]))
                                time.sleep(.3);assert 'ui.screen=sender-unlock\n' in auth_screen()
                                assert not records and not voice_records;auth_checks['prompt_before_tx']=True
                                auth_key(6);assert 'ui.screen=sender-unlock\n' not in auth_screen();time.sleep(.5)
                                assert not records and not voice_records;auth_checks['cancel_without_tx']=True
                                request(0x0e,bytes([0x70])+struct.pack('<BIIBBI',['uwu','uwu-moan','moan','groan','uwu-groan','cps-uwu','cps-uwu-moan','cps-uwu-groan','qr-code','uwu-qr-code'].index(a.mode),123,9,1,1,145525000))
                                time.sleep(.3);auth_key(10);auth_key(5);assert 'ui.screen=sender-unlock\n' in auth_screen()
                                assert not records and not voice_records;auth_checks['wrong_password_without_tx']=True
                                for digit in str(unlock['radio_groan_request']['decimal']):auth_key(9+int(digit))
                                c.send_packet('c');auth_key(5);assert 'ui.screen=sender-unlock\n' not in auth_screen();auth_checks['correct_password_resumed']=True
                        else:
                            request(6,b'\x02')
                            def key(action):request(6,bytes([0,action,0,0]))
                            def check_screen(name):
                                deadline=time.monotonic()+4
                                while True:
                                    view=d.request(9,b'\x06')[5:].decode('ascii','replace')
                                    if 'ui.screen='+name+'\n' in view:return
                                    if time.monotonic()>=deadline:raise AssertionError(view)
                                    time.sleep(.1)
                            def screenshot(name):
                                if a.no_screenshots:return
                                from PIL import Image
                                info=d.request(5);w,h=struct.unpack_from('<HH',info);total=struct.unpack_from('<I',info,10)[0];raw=bytearray()
                                while len(raw)<total:
                                    part=d.request(5,struct.pack('<IH',len(raw),1000));assert struct.unpack_from('<I',part,14)[0]==len(raw);raw+=part[18:]
                                rgb=bytearray()
                                for v, in struct.iter_unpack('<H',raw):rgb.extend(((v>>11)*255//31,((v>>5)&63)*255//63,(v&31)*255//31))
                                Image.frombytes('RGB',(w,h),bytes(rgb)).save(a.out/(name+'.png'))
                            # Select the receiver's exact firmware through Payload settings.
                            if True:
                                versions=[json.loads(p.read_text())['version'] for p in sorted((Path(__file__).resolve().parents[1]/'build/release/standalone/profiles').glob('*.json'))]
                                wanted=(stock_receipt or {}).get('stock_version','DM32.01.01.049')
                                key(24);check_screen('sender')
                                for _ in range(6):key(2)
                                key(5);check_screen('payload-settings');key(5);check_screen('groan-version')
                                for _ in range(versions.index(wanted)):key(2)
                                key(5);key(6);key(6);check_screen('home')
                            # Home directly selects the highlighted heard station.
                            if a.manual:
                                key(24);check_screen('sender');screenshot('sender-menu')
                                key(5);time.sleep(.4);key(5);time.sleep(.4) # start and stop
                                for _ in range(4):key(2)
                                key(5);check_screen('settings');key(6);check_screen('sender')
                                key(2);key(5) # Open password gate
                                for digit in str(unlock['radio_moan_request']['decimal']):key(9+int(digit))
                                key(5);key(5) # Auto moan ON then OFF
                                request(0x0a,b'\x05'+struct.pack('<I',145525000))
                                request(0x0a,bytes([31,1,1,1]))
                                key(1);key(1);key(5);check_screen('send-settings')
                                values=[('145525000','145525000'),('01','01'),('1','1'),('00000000','00000123'),('00000009','00000009')]
                                for old,new in values:
                                    key(5)
                                    for i,(x,y) in enumerate(zip(old,new)):
                                        for _ in range((int(y)-int(x))%10):key(1)
                                        if i+1<len(new):key(8)
                                    key(5);key(2)
                                key(2) # Source ID -> Payload
                                screenshot('send-settings');key(5)
                            else:
                                screenshot('heard-screen');key(5)
                            check_screen('send-payload');screenshot('choose-payload')
                            for _ in range(['uwu','uwu-moan','moan','groan','uwu-groan','cps-uwu','cps-uwu-moan','cps-uwu-groan','qr-code','uwu-qr-code'].index(a.mode)):key(2)
                            key(5)
                            if True:
                                check_screen('sender-unlock');key(9);key(5);check_screen('sender-unlock')
                                for digit in str(unlock['radio_groan_request']['decimal']):key(9+int(digit))
                                screenshot('password-entry');key(5)
                            check_screen('send-settings')
                            screenshot('review-send');c.send_packet('c');key(5)
                        if a.diagnose_first:
                            assert a.derived
                            deadline=time.monotonic()+40
                            while len([f for f in records if f[10] in (3,6,7)])<183 and time.monotonic()<deadline:time.sleep(.05)
                            time.sleep(.25);c.sock.sendall(b'\x03');c.read_packet()
                            from read_rx_trace import read_trace
                            class Observer:
                                def peek(self,address,size):return read_mem(c,address,size)
                                def readw(self,address,count):return struct.unpack('<'+'I'*count,self.peek(address,count*4))
                            trace,trace_raw=read_trace(Observer(),derived)
                            (a.out/'first-message-trace.json').write_text(json.dumps(trace,indent=2)+'\n')
                            (a.out/'first-message-memory.bin').write_bytes(read_mem(c,0x18005000,640))
                            (a.out/'first-message-state.json').write_text(json.dumps(state(c),indent=2)+'\n')
                            raise RuntimeError('Read-only first-message diagnostic complete')
                        if a.trace_loads:
                            bundle=Path(__file__).resolve().parents[1]/'payloads/qr-code'/(stock_receipt['stock_version']+'-'+stock_receipt['stock_sha256'][:12]);manifest=json.loads((bundle/'manifest.json').read_text());load_rows=[]
                            for index,name in enumerate(n for n in manifest['messages'] if n.startswith('load-')):
                                deadline=time.monotonic()+30
                                while len([f for f in records if f[10] in (3,6,7)])<(index+1)*390 and time.monotonic()<deadline:time.sleep(.02)
                                time.sleep(.2);c.sock.sendall(b'\x03');c.read_packet();plan=json.loads((bundle/name/'plan.json').read_text())['screen_load'];got=read_mem(c,plan['address'],plan['length']);row={'message':name,'sha256':hashlib.sha256(got).hexdigest(),'expected':plan['sha256'],'counter':word(c,layout['dmr.counter']),'idle_hook':word(c,layout['os.idle_hook'])};row['passed']=row['sha256']==row['expected'];load_rows.append(row);(a.out/'load-progress.json').write_text(json.dumps(load_rows,indent=2)+'\n')
                                if a.derived:
                                    from read_rx_trace import read_trace
                                    class Observer:
                                        def peek(self,address,size):return read_mem(c,address,size)
                                        def readw(self,address,count):return struct.unpack('<'+'I'*count,self.peek(address,count*4))
                                    trace,_=read_trace(Observer(),derived);(a.out/(name+'-trace.json')).write_text(json.dumps(trace,indent=2)+'\n')
                                c.send_packet('c');print(name,'PASS' if row['passed'] else 'MISMATCH',flush=True)
                                if not row['passed']:raise RuntimeError('Artwork load diverged: '+name)
                            time.sleep(30)
                        else:time.sleep(335)
                        views['final_dmr']=d.request(9,b'\x02').hex()
                        views['final_core']=d.request(9,b'\x00').hex()
                        (a.out/'sender-views.json').write_text(json.dumps(views,indent=2)+'\n')
                    finally:d.close()
                    c.sock.sendall(b'\x03');c.read_packet();after=state(c)
                    c.send_packet('c');time.sleep(11);c.sock.sendall(b'\x03');c.read_packet();later=state(c)
                    # Final-only observation: no pauses while modem records arrive.
                    artwork=read_mem(c,0x18005000,len((Path(__file__).resolve().parents[1]/'payloads/qr-code/artwork-lzss.bin').read_bytes()));(a.out/'received-artwork-lzss.bin').write_bytes(artwork)
                    (a.out/'receiver-before-cps.rgb565').write_bytes((a.out/'receiver.rgb565').read_bytes())
                    cps_reply=b''
                    c.send_packet('c')
                    try:
                        with socket.create_connection(('127.0.0.1',receiver_serial),timeout=3) as cps:
                            cps.settimeout(5);time.sleep(.8)
                            for byte in b'PSEARCH':cps.sendall(bytes([byte]));time.sleep(.025)
                            while len(cps_reply)<8:
                                try:chunk=cps.recv(8-len(cps_reply))
                                except socket.timeout:break
                                if not chunk:break
                                cps_reply+=chunk
                    finally:c.sock.sendall(b'\x03');c.read_packet()
                    cps_after=state(c)
                finally:
                    # Capture the sender's own crash record and CPU state before
                    # stopping it. Observation only; no guest writes or recovery.
                    try:
                        if sc is None:raise RuntimeError('Sender never started')
                        try:
                            sc.sock.sendall(b'\x03');sc.read_packet()
                            snap={'registers':read_all_regs(sc),'crash_store_address':'0x18007f00','crash_store_hex':read_mem(sc,0x18007f00,256).hex()}
                            (a.out/'sender-cpu.json').write_text(json.dumps(snap,indent=2)+'\n')
                        finally:sc.close()
                    except Exception as exc:(a.out/'sender-cpu-error.txt').write_text(str(exc)+'\n')
                    proc.terminate();proc.wait(10)
        finally:
            stop.set();worker.join(1);reverse.join(1)
            (a.out/'stock-ptt-records.bin').write_bytes(b''.join(target_records))
            (a.out/'sender-records.bin').write_bytes(b''.join(records))
            (a.out/'stock-voice-records.bin').write_bytes(b''.join(target_voice))
            (a.out/'sender-voice-records.bin').write_bytes(b''.join(voice_records))
    (a.out/'stock-ptt-records.bin').write_bytes(b''.join(target_records))
    blob=b''.join(records);(a.out/'sender-records.bin').write_bytes(blob)
    result={'boundary':'full sender UI -> native modem -> modeled RF link -> unchanged stock RX handler',
        'sender_version':version,'qemu_sha256':hashlib.sha256(qemu.read_bytes()).hexdigest(),'stock_voice_bursts':len(target_voice),'sender_voice_link_bursts':len(voice_records),'stock_receipt':{k:v for k,v in (stock_receipt or {}).items() if k!='profile'},'announcement':'stock GPIO PTT' if a.ptt else 'ordinary injected LC','workflow':'auto' if a.auto else 'manual' if a.manual else 'direct' if a.direct else 'heard-menu','sender_sha256':hashlib.sha256(a.sender.read_bytes()).hexdigest(),
        'led_samples':led_samples,'auth_checks':auth_checks,'records':len(records),'records_sha256':hashlib.sha256(blob).hexdigest(),'before':before,'after':after,'later':later}
    voice=[f[12:21].hex() for f in records if f[10]==1]
    result['stock_ptt_records']=len(target_records);result['stock_voice_lc']=[f[12:21].hex() for f in target_records if f[10]==1];result['mode']=a.mode;result['voice_lc']=voice
    expected_group=9
    if a.ptt and not (a.direct or a.manual or a.auto) and result['stock_voice_lc']:
        expected_group=int.from_bytes(bytes.fromhex(result['stock_voice_lc'][0])[3:6],'big')
    result['expected_voice_talkgroup']=expected_group
    capture=a.out/'sender-bursts.jsonl'
    bursts=[json.loads(line) for line in capture.read_text().splitlines()] if capture.exists() else []
    voice_at=[i for i,x in enumerate(bursts) if x['send_type']&8]
    data_at=[i for i,x in enumerate(bursts) if not x['send_type']&8 and (x['send_type']>>4)&15 in (6,7)]
    result['burst_capture_sha256']=hashlib.sha256(capture.read_bytes()).hexdigest() if capture.exists() else None
    result['voice_bursts']=len(voice_at)
    result['post_data_voice']=bool(voice_at and data_at and min(voice_at)<min(data_at) and max(voice_at)>max(data_at))
    voice_ok=bool(voice) and all(bytes.fromhex(v)[0]&0x3f==0 and int.from_bytes(bytes.fromhex(v)[3:6],'big')==expected_group for v in voice)
    from verify_packet_contract import verify
    root=Path(__file__).resolve().parents[1]
    receipt=result['stock_receipt'];stem=receipt['stock_version']+'-'+receipt['stock_sha256'][:12]
    data=[f for f in records if f[10] in (3,6,7)]
    bundle=root/'payloads/qr-code'/stem;manifest=json.loads((bundle/'manifest.json').read_text());plan=manifest['layout'];contracts=[]
    for i,name in enumerate(manifest['messages']):
      path=a.out/('qr-records-%02d.bin'%i);path.write_bytes(b''.join(data[i*390:(i+1)*390]));contracts.append(verify(path,'qr',bundle/name/'plan.json',require_repair=True))
    result['qr_packet_contracts']=contracts
    raw=(a.out/'receiver-before-cps.rgb565').read_bytes();assert len(raw)==256*320*2
    pixels=(root/'payloads/qr-code/artwork-palette4.bin').read_bytes();palette=struct.unpack_from('<16H',pixels);wrong=[]
    for y in range(plan['height']):
      for x in range(plan['width']):
        i=y*plan['width']+x;want=palette[(pixels[32+i//2]>>((i&1)*4))&15];got=struct.unpack_from('<H',raw,2*((plan['top']+y)*256+plan['left']+x))[0]
        if got!=want:wrong.append((x,y,got,want))
    from PIL import Image
    rgb=bytearray()
    for y in range(320):
      for x in range(240):
        v=struct.unpack_from('<H',raw,2*(y*256+x))[0];rgb.extend(((v>>11)*255//31,((v>>5)&63)*255//63,(v&31)*255//31))
    Image.frombytes('RGB',(240,320),bytes(rgb)).save(a.out/'receiver-qr.png')
    result['qr_pixel_mismatches']=len(wrong);result['first_mismatches']=wrong[:8];result['artwork_source_sha256']=plan['source_sha256'];result['screen_sha256']=hashlib.sha256(raw).hexdigest();result['qr_messages']=len(manifest['messages'])
    result['cps_reply_hex']=cps_reply.hex();result['cps_after']=cps_after
    result['derived_receiver_sha256']=derived['application_sha256'] if a.derived else None
    result['dbg_state_preserved']=not a.derived or before['dbg_state_magic']==later['dbg_state_magic']
    result['passed']=bool(cps_reply==b'\x06UwU!UwU' and result['dbg_state_preserved'] and len(data)==390*len(manifest['messages']) and after['idle_hook']==plan['poll'] and later['qr_draws']>0 and later['qr_image_hash']==plan['image_fnv'] and not wrong and all(x['passed'] for x in contracts) and (a.mode=='qr-code' or voice_ok and result['post_data_voice']))
    (a.out/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
    return 0 if result['passed'] else 1

if __name__=='__main__':raise SystemExit(main())
