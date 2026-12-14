#!/usr/bin/env python3
"""Normal sender UI control and bounded stock CPS/PTT operations for the bench."""
import json,struct,time
from pathlib import Path
from promisc_client import open_link
from payload_passwords import symbols,passwords

def cps_exchange(port,request=b'PROGRAM',timeout=20):
    if request==b'PROGRAM':
        from cps_uwu_client import Port,reset_stock
        link=Port(port)
        try:return reset_stock(link,timeout=timeout,boot_wait=0)
        finally:link.close()
    import serial
    s=serial.Serial();s.port=port;s.baudrate=115200;s.timeout=.05
    s.rtscts=s.dsrdtr=False;s.rts=s.dtr=False;s.open()
    try:
        s.reset_input_buffer();s.write(request);s.flush();end=time.monotonic()+timeout;rx=bytearray()
        while time.monotonic()<end:
            rx.extend(s.read(64))
            if b'\x06' in rx:break
        return {'request_hex':request.hex(),'response_hex':bytes(rx).hex(),'ack':b'\x06' in rx}
    finally:s.rts=s.dtr=False;s.close()

def stock_ptt(port,seconds=2):
    """Digirig RTS physically keys the connected radio; always release it."""
    if not 0<seconds<=8:raise ValueError('PTT hold must be 0..8 seconds')
    import serial
    s=serial.Serial();s.port=port;s.baudrate=115200;s.timeout=.05
    s.rtscts=s.dsrdtr=False;s.rts=s.dtr=False;s.open()
    try:s.rts=True;time.sleep(seconds)
    finally:s.rts=False;s.dtr=False;s.close()

class Sender:
    def __init__(self,port,source,elf):
        self.d=open_link(port,source);self.d.timeout=25;self.d.request(6,b'\x02');self.elf=elf;self.password=passwords(elf)
        self.sy=symbols(elf,['auto_moan','auto_pending','auto_resume','auto_last_id','auto_last_hz','recent_n','recent','moan_req','moan_voice_state','meow_state','groan_profile','pm'])
    def close(self):self.d.close()
    def key(self,n):self.d.request(6,bytes([0,n,0,0]));time.sleep(.25)
    def view(self,n):
        text=self.d.request(9,bytes([n]))[5:].decode('ascii','replace')
        return dict(x.split('=',1) for x in text.splitlines() if '=' in x)
    def read(self,name,n):
        a=self.sy[name];b=self.d.request(12,struct.pack('<IH',a,n));assert struct.unpack_from('<I',b)[0]==a
        return b[4:]
    def number(self,name,n=1):return int.from_bytes(self.read(name,n),'little')
    def state(self):
        return {'version':self.d.version(),'core':self.view(0),'dmr':self.view(2),'features':self.view(4),'ui':self.view(6),
                'state':{k:self.number(k,4 if k in ('auto_last_id','auto_last_hz') else 1) for k in ['auto_moan','auto_pending','auto_resume','auto_last_id','auto_last_hz','recent_n','moan_req','moan_voice_state','meow_state','groan_profile']}}
    def home(self):
        for _ in range(12):
            if self.view(6).get('ui.screen')=='home':return
            self.key(6)
        raise RuntimeError('Cannot return to heard screen')
    def focus(self,index):
        current=int(self.view(6)['ui.focus'])
        for _ in range(abs(index-current)):self.key(2 if index>current else 1)
    def wait_screen(self,name,seconds=3):
        end=time.monotonic()+seconds
        while time.monotonic()<end:
            view=self.view(6)
            if view.get('ui.screen')==name:return view
            time.sleep(.1)
        raise RuntimeError('Expected screen '+name+', got '+str(view))
    def menu(self,index):self.home();self.key(24);self.wait_screen('sender');self.focus(index)
    def limit(self):self.d.request(10,bytes([35,0,2])+struct.pack('<II',144125000,145525000))
    def scan(self,on):
        active=self.view(4).get('scan')!='off'
        if active!=on:self.menu(0);self.key(5)
        self.home()
    def auto(self,on):
        if bool(self.number('auto_moan'))!=on:
            self.menu(5);self.key(5)
            if self.view(6)['ui.screen']=='sender-unlock':
                for n in str(self.password['radio_moan_request']['decimal']):self.key(9+int(n))
                self.key(5)
        assert bool(self.number('auto_moan'))==on
        self.home()
    def groan_version(self,index):
        self.menu(6);self.key(5);self.key(5);assert self.view(6)['ui.screen']=='groan-version'
        self.focus(index);self.key(5);self.home();assert self.number('groan_profile')==index
    def power(self,wanted):
        before=self.view(0);count=int(before['power_count'])
        if not 0<=wanted<count:raise ValueError('Power index outside radio range')
        for _ in range(count):
            current=int(self.view(0)['power'])
            if current==wanted:break
            self.d.request(10,bytes([7,1 if wanted>current else 255]));time.sleep(.3)
        after=self.view(0);assert int(after['power'])==wanted
        return {k:after[k] for k in ('power','power_name','tx_drive','pa_keyup')}
    def tune_bench(self,hz,cc=1,slot=1,power=4):
        if hz not in (144125000,145525000):raise ValueError('Outside configured bench channels')
        self.d.request(10,b'\x05'+struct.pack('<I',hz));time.sleep(.3)
        self.d.request(10,bytes([31,1,cc,slot]));time.sleep(.3)
        return self.power(power)
    def distinct_source(self,station):
        before=int(self.view(2)['dmr.own_id'])
        if before!=station:return {'before':before,'after':before,'changed':False}
        return self.source_id(station%0xffffff+1)
    def source_id(self,wanted):
        if not 0<wanted<=0xffffff:raise ValueError('Invalid source ID')
        before=int(self.view(2)['dmr.own_id'])
        if before==wanted:return {'before':before,'after':before,'changed':False}
        self.menu(3);self.key(5);assert self.view(6)['ui.screen']=='send-settings'
        current=struct.unpack('<6I',self.read('pm',24))[5];self.focus(5);self.key(5)
        for i,(x,y) in enumerate(zip('%08d'%current,'%08d'%wanted)):
            for _ in range((int(y)-int(x))%10):self.key(1)
            if i<7:self.key(8)
        self.key(5);self.home()
        end=time.monotonic()+5
        while int(self.view(2)['dmr.own_id'])!=wanted and time.monotonic()<end:time.sleep(.2)
        assert int(self.view(2)['dmr.own_id'])==wanted
        return {'before':before,'after':wanted,'changed':True,'method':'normal source-ID setting UI'}
    def heard(self,station):
        return self.number('recent_n')>0 and struct.unpack_from('<I',self.read('recent',8))[0]==station
    def prepare_heard(self,mode,station,hz,cc,ts):
        if not self.heard(station):raise RuntimeError('Newest heard station is not the expected target')
        self.home();self.key(5);assert self.view(6)['ui.screen']=='send-payload'
        self.focus(['uwu','uwu-moan','moan','groan','uwu-groan','cps-uwu','cps-uwu-moan','cps-uwu-groan','qr-code','uwu-qr-code'].index(mode));self.key(5)
        if self.view(6)['ui.screen']=='sender-unlock':
            for n in str(self.password['radio_groan_request']['decimal']):self.key(9+int(n))
            self.key(5)
        assert self.view(6)['ui.screen']=='send-settings'
        values=struct.unpack('<6I',self.read('pm',24))
        if values[:4]!=(hz,cc,ts,station):raise RuntimeError('Heard settings differ: '+str(values))
        self.focus(7);return values
    def fire_prepared(self):
        assert self.view(6)['ui.screen']=='send-settings' and int(self.view(6)['ui.focus'])==7
        self.key(5)
    def reboot(self):
        chip=self.d.request(11);token=struct.unpack_from('<I',chip,6)[0]
        return self.d.request(13,struct.pack('<BI',0,token)).hex()
    def screenshot(self,path):
        from PIL import Image
        info=self.d.request(5);w,h=struct.unpack_from('<HH',info);total=struct.unpack_from('<I',info,10)[0];raw=bytearray()
        while len(raw)<total:
            part=self.d.request(5,struct.pack('<IH',len(raw),1000));assert struct.unpack_from('<I',part,14)[0]==len(raw);raw+=part[18:]
        rgb=bytearray()
        for v, in struct.iter_unpack('<H',raw):rgb.extend(((v>>11)*255//31,((v>>5)&63)*255//63,(v&31)*255//31))
        Image.frombytes('RGB',(w,h),bytes(rgb)).save(path)
