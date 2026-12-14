#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Kevin Finisterre
"""Replay genuine sender modem records into the stock DM32 QEMU RX device."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import socket
import sys
import time

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--research', type=Path)
p.add_argument('--records', type=Path, required=True)
p.add_argument('--out', type=Path, required=True)
p.add_argument('--port', type=int, default=41281)
p.add_argument('--pins', default='')
p.add_argument('--drop-dbsn',type=int,help='Omit one confirmed block to reproduce RF loss')
a = p.parse_args()
root = a.research.resolve() if a.research else Path(__file__).resolve().parents[1]/"build/emulator"
release = root / 'local_evidence/releases/BaoFengMemoryCorruption-stock'

from qemu_runtime import machine, word, read_mem, read_pc

os.environ['QEMU_BINARY'] = str(root / 'qemu/build/qemu-system-cskyv2')
os.environ['QEMU_BIOS'] = str(root / 'qemu/pc-bios')
blob = a.records.read_bytes()
if not blob or len(blob) % 36:
    raise SystemExit('expected complete 36-byte DMR2 modem records')
frames = [blob[i:i+36] for i in range(0, len(blob), 36)]
if any(b[:4] != b'DMR2' or b[11] > 24 for b in frames):
    raise SystemExit('invalid modem-link framing')
header_index=next(i for i,f in enumerate(frames) if f[10]==6)
block_count=frames[header_index][20]&0x7f
frames=frames[:header_index+1+block_count]
if a.drop_dbsn is not None:
    frames=[f for i,f in enumerate(frames) if not (i>header_index and f[10]==7 and f[12]>>1==a.drop_dbsn)]
a.out.mkdir(parents=True, exist_ok=False)
env = {'DM32_SPINOR': root/'local_evidence/persistent/private-codeplug-01/QEMU_ONLY_private_datachip.bin',
       'DM32_PINSEQ': a.pins, 'DM32_DMR_LINK_BIND': a.port,
       'DM32_DMR_LINK_PEER': a.port+1, 'DM32_MODEM_LOG': (a.out/'modem.log').resolve(),
       'DM32_GRAMDUMP': (a.out/'receiver.rgb565').resolve()}
image = release/'firmware/dm32-01.01.049-emulator.bin'
def state(c):
    return {'pc': read_pc(c)[0], 'frequency_hz': word(c, 0x3e1dc)*10,
            'counter': word(c, 0x3c5e0), 'idle': word(c, 0x426c4),
            'tick': word(c, 0x426d0), 'payload_head': read_mem(c,0x3c2b6,24).hex()}
with machine(image,a.out/'receiver.log',env) as (c,_):
    c.send_packet('c');time.sleep(7);c.sock.sendall(b'\x03');c.read_packet()
    before=state(c)
    if before['frequency_hz'] != int.from_bytes(frames[0][4:8],'big'):
        raise SystemExit('sender/receiver frequency mismatch: '+str(before))
    c.send_packet('c')
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
        for frame in frames:
            sock.sendto(frame,('127.0.0.1',a.port))
            time.sleep(.060)
    time.sleep(2)
    c.sock.sendall(b'\x03');c.read_packet()
    after=state(c)
    c.send_packet('c');time.sleep(1);c.sock.sendall(b'\x03');c.read_packet()
    later=state(c)
result={'boundary':'actual sender records -> modeled modem RX RAM/interrupt -> stock handler; debugger reads only',
        'records_sha256':hashlib.sha256(blob).hexdigest(),'image_sha256':hashlib.sha256(image.read_bytes()).hexdigest(),
        'frames_sent':len(frames),'drop_dbsn':a.drop_dbsn,'before':before,'after':after,'later':later,
        'counter_corrupted':after['counter']>830,'scheduler_stopped':after['tick']==later['tick']}
result['passed']=result['counter_corrupted'] and result['scheduler_stopped']
(a.out/'result.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result,indent=2))
raise SystemExit(0 if result['passed'] else 1)
