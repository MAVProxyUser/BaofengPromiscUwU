#!/usr/bin/env python3
"""Deliver a selective-retry CPS installer through the real stock reassembler."""
import argparse,os,json,time,socket,hashlib,sys
from pathlib import Path
from qemu_runtime import machine,freeport,read_pc,word
from prepare_matrix_image import prepare
from build_retry_records import make_records,dmr2
import serial
R=Path(__file__).resolve().parents[1]
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--stock',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--qemu',type=Path,default=R/'build/emulator/qemu/build-voice/qemu-system-cskyv2');a=p.parse_args();a.out.mkdir(parents=True,exist_ok=False);rec=prepare(a.stock,a.out/'QEMU_ONLY_receiver.bin');profile=rec['profile'];folder=R/'payloads/cps-uwu'/a.stock.stem;old=(folder/'dmr-records.bin').read_bytes();raw=dmr2(make_records((folder/'dmr-message.bin').read_bytes(),old[64*12:65*12]));(a.out/'dmr2.bin').write_bytes(raw)
 os.environ.update(QEMU_BINARY=str(a.qemu.resolve()),QEMU_BIOS=str(R/'build/emulator/qemu/pc-bios'));port=freeport();env={'DM32_SPINOR':R/'build/release/standalone/fixtures/QEMU_ONLY_bench-codeplug.bin','DM32_DMR_LINK_BIND':port,'DM32_DMR_LINK_PEER':freeport(),'DM32_ADC_CH2':'0x2e0'}
 with machine(a.out/'QEMU_ONLY_receiver.bin',a.out/'receiver.log',env)as(c,uart):
  c.send_packet('c');time.sleep(3)
  with socket.socket(socket.AF_INET,socket.SOCK_DGRAM)as s:
   for i in range(0,len(raw),36):s.sendto(raw[i:i+36],('127.0.0.1',port));time.sleep(.06)
  time.sleep(1);s=serial.serial_for_url('socket://127.0.0.1:'+str(uart),115200,timeout=3);s.write(b'PSEARCH');ack=s.read(8);s.close();c.sock.sendall(b'\x03');c.read_packet();result={'stock_version':rec['stock_version'],'stock_sha256':rec['stock_sha256'],'records_sha256':hashlib.sha256(raw).hexdigest(),'records':len(raw)//36,'reply_hex':ack.hex(),'pc':hex(read_pc(c)[0]),'counter':word(c,profile['symbols']['dmr.counter']['address']),'receiver_memory_writes':False,'passed':ack==b'\x06UwU!UwU'}
 (a.out/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(result['stock_version'],result['passed'],flush=True);return 0 if result['passed'] else 1
if __name__=='__main__':raise SystemExit(main())
