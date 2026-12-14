#!/usr/bin/env python3
"""Finish a DM32 vendor update whose erase ACK was lost, before block 1."""
import argparse,importlib.util,sys
from pathlib import Path
R=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--port',required=True);p.add_argument('--image',type=Path,required=True);p.add_argument('--after-erase-before-block-1',action='store_true');a=p.parse_args()
if not a.after_erase_before_block_1:p.error('requires the explicit known protocol position')
sys.path.insert(0,str(R/'build/release/serial-flasher'));import serial_loader as s
model=s.MODELS['dm32'];raw,_=s.load(a.image,model);s.check_image(raw,model);port=s.SerialPort(a.port)
try:
 f=s.Flasher(port,model=model,step_timeout=5,retries=2,progress=s.progress_bar)
 # send_block requires the loader's 0x43 response before sending any data.
 for i in range(s.blocks_needed(len(raw))):
  f.send_block((i+1)&255,raw[i*s.BLOCK:(i+1)*s.BLOCK]);s.progress_bar(i+1,s.blocks_needed(len(raw)))
 port.write(bytes([s.EOT]));f.read_exact(1,.5);print('Completed the interrupted update; restart requested.',flush=True)
finally:port.close()
