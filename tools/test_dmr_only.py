#!/usr/bin/env python3
"""Boot the sender and verify configured analog channels and FM mode are refused."""
import argparse,json,os,socket,struct,subprocess,sys,time
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',type=Path,required=True);p.add_argument('--sender',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=False)
r=Path(__file__).resolve().parents[1];sys.path.insert(0,str(a.source.resolve()/'tools/rfoundry'));from rfoundry.debuglink import Link
import serial
with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
env=dict(os.environ,DM32_ADC_CH2='0x2e0');q=r/'build/emulator/qemu';rows=[]
with (a.out/'qemu.log').open('w') as log:
 proc=subprocess.Popen([str(q/'build/qemu-system-cskyv2'),'-M','dm32','-cpu','ck803','-L',str(q/'pc-bios'),'-display','none','-monitor','none','-serial',f'tcp:127.0.0.1:{port},server,nowait','-kernel',str(a.sender.resolve())],env=env,stdout=log,stderr=log)
 try:
  time.sleep(9);d=Link.__new__(Link);d.s=serial.serial_for_url(f'socket://127.0.0.1:{port}',timeout=.05);d.timeout=3;d.seq=0x40
  try:
   version=d.version();features=set(version['features'].split(','));assert 'DMR' in features and not features.intersection({'FM','VFO_FM','P25','NXDN'})
   def req(data):v=d.request(0x0a,data);time.sleep(.25);return v
   def view():return dict(x.split('=',1) for x in d.request(9,b'\x00')[5:].decode().splitlines() if '=' in x)
   req(bytes([20,0]));req(bytes([4,0]))
   for pos in range(16):
    req(bytes([2])+struct.pack('<H',pos));v=view();rows.append({'requested_position':pos,'mode':v['mode'],'selected_channel':int(v['channel_number'])});assert v['mode']=='dmr';assert int(v['channel_number'])<=9
   req(bytes([31,0,255,0]));assert view()['mode']=='dmr'
   result={'passed':True,'version':version,'channel_requests':rows,'fm_mode_request':'refused'};(a.out/'result.json').write_text(json.dumps(result,indent=2)+'\n');print('DMR-only codeplug and explicit FM request: PASS')
  finally:d.close()
 finally:proc.terminate();proc.wait(10)
