#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Kevin Finisterre
"""Drive PromiscUwU through its normal serial debug protocol."""
import argparse, json, struct, sys, time
from pathlib import Path

def open_link(port, source):
    bundled=Path(__file__).resolve().parents[1]/'build/release/serial-flasher'
    sys.path.insert(0,str(source/'tools/rfoundry' if (source/'tools/rfoundry/rfoundry').is_dir() else bundled/'rfoundry'))
    from rfoundry.debuglink import Link
    import serial
    link = Link.__new__(Link)
    link.s = serial.serial_for_url(port,do_not_open=True) if '://' in port else serial.Serial()
    link.s.port, link.s.baudrate, link.s.timeout = port, 115200, .05
    link.s.rtscts = link.s.dsrdtr = False
    link.s.rts = link.s.dtr = False  # Digirig RTS is PTT.
    link.s.open()
    link.timeout, link.seq = 3, 0x40
    time.sleep(.2)
    return link

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',type=Path,default=Path(__file__).resolve().parents[1]/'build/upstream-bench')
    p.add_argument('--port',required=True)
    sub=p.add_subparsers(dest='command',required=True)
    sub.add_parser('info');sub.add_parser('status');sub.add_parser('reboot');sub.add_parser('log')
    s=sub.add_parser('send');s.add_argument('mode',choices=['uwu','uwu-moan','moan','groan','uwu-groan','cps-uwu','cps-uwu-moan','cps-uwu-groan','qr-code','uwu-qr-code'])
    s.add_argument('--station',type=int,required=True);s.add_argument('--talkgroup',type=int,required=True)
    s.add_argument('--frequency',type=int,required=True);s.add_argument('--cc',type=int,default=1)
    s.add_argument('--timeslot',type=int,choices=[1,2],default=1);s.add_argument('--allow-rf',action='store_true')
    a=p.parse_args();d=open_link(a.port,a.source.resolve())
    try:
        if a.command=='info':print(json.dumps(d.version(),indent=2))
        elif a.command=='status':
            for n in (0,1,2,4,5):
                print(d.request(9,bytes([n]))[5:].decode('ascii','replace'),end='')
        elif a.command=='log':
            while True:
                r=d.request(8);print(r[5:].decode('ascii','replace'),end='')
                if not r[4]:break
        elif a.command=='reboot':
            chip=d.request(0x0b);token=struct.unpack_from('<I',chip,6)[0]
            print('reboot',d.request(0x0d,struct.pack('<BI',0,token)).hex())
        else:
            if not a.allow_rf:p.error('send requires --allow-rf')
            if a.frequency not in (144125000,145525000):p.error('this bench client is limited to channels 7 and 8')
            if not 0<a.station<=0xffffff or not 0<a.talkgroup<=0xffffff or not 0<=a.cc<=15:p.error('invalid ID or color code')
            mode=['uwu','uwu-moan','moan','groan','uwu-groan','cps-uwu','cps-uwu-moan','cps-uwu-groan','qr-code','uwu-qr-code'].index(a.mode)
            d.request(0x0a,bytes([35,0,2])+struct.pack('<II',144125000,145525000))
            time.sleep(.03)
            d.request(0x0e,bytes([0x70])+struct.pack('<BIIBBI',mode,a.station,a.talkgroup,a.cc,a.timeslot,a.frequency))
            time.sleep(.3)
            screen=d.request(9,b'\x06')[5:].decode('ascii','replace')
            if 'ui.screen=sender-unlock\n' in screen:
                print('Authorization required on the sender: enter the function address and press Home, or press P1 to cancel. No transmission has been confirmed.')
                return 3
            print('Queued',a.mode,'station',a.station,'TG',a.talkgroup,'Hz',a.frequency,'CC',a.cc,'TS',a.timeslot)
    finally:d.close()

if __name__=='__main__':raise SystemExit(main())
