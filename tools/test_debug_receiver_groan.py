#!/usr/bin/env python3
"""Deliver captured Groan records to a derived receiver and observe LEDs over DBG2."""
import argparse, hashlib, json, os, socket, time
from pathlib import Path
from qemu_runtime import machine, freeport, word, read_pc
from dbg2_client import Link, Dbg
from gdb_rsp import read_all_regs
from test_hardware_stock_matrix import ReliableLink

ROOT=Path(__file__).resolve().parents[1]

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--derived',type=Path,required=True)
    p.add_argument('--records',type=Path,required=True)
    a=p.parse_args();m=json.loads((a.derived/'manifest.json').read_text())
    profile=next(json.loads(x.read_text()) for x in (ROOT/'build/release/standalone/profiles').glob('*.json') if json.loads(x.read_text())['sha256']==m['stock_sha256'])
    idle=profile['symbols']['os.idle_hook']['address'];tick=m['layout']['T_OSTICKCTR']
    out=a.derived/'qemu-groan';out.mkdir(exist_ok=True)
    raw=a.records.read_bytes();assert raw and len(raw)%36==0
    frames=[raw[i:i+36] for i in range(0,len(raw),36)]
    assert all(f[:4]==b'DMR2' for f in frames)
    port=freeport();q=ROOT/'build/emulator/qemu'
    os.environ.update(QEMU_BINARY=str(q/'build/qemu-system-cskyv2'),QEMU_BIOS=str(q/'pc-bios'))
    env={'DM32_ADC_CH2':'0x2e0','DM32_SPINOR':ROOT/'build/release/standalone/fixtures/QEMU_ONLY_bench-codeplug.bin','DM32_DMR_LINK_BIND':port,'DM32_DMR_LINK_PEER':freeport()}
    with machine(a.derived/'qemu/QEMU_ONLY_receiver.bin',out/'receiver.log',env) as(c,uart):
        c.send_packet('c');time.sleep(3)
        l=ReliableLink('socket://127.0.0.1:'+str(uart),timeout=3,retries=2);d=Dbg(l,chunk=32)
        def snapshot():return {'tick':d.readw(tick,1)[0],'idle_hook':d.readw(idle,1)[0],'led_count':d.readw(0x56100,1)[0],'gpio':d.readw(0x14100000,1)[0]}
        try:
            assert d.info()['build_id']==m['build_id'];before=snapshot()
            with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:
                for f in frames:s.sendto(f,('127.0.0.1',port));time.sleep(.06)
            time.sleep(1);samples=[]
            for _ in range(12):samples.append(snapshot());time.sleep(.35)
            regs=d.regs();trace=d.readw(m['trace_address'],8)
        except Exception:
            c.sock.sendall(b'\x03');c.read_packet()
            diagnostic={'registers':read_all_regs(c),'tick':word(c,tick),'idle_hook':word(c,idle),'led_count':word(c,0x56100),'gpio':word(c,0x14100000),'counter':word(c,profile['symbols']['dmr.counter']['address']),
                'tick_hook':word(c,m['layout']['T_TICKHOOK_PTR']),'dbg_state':{hex(o):word(c,m['layout']['DBG_STATE_ADDR']+o) for o in (0x80,0xe0,0x108,0x11c,0x120,0x14c,0x150,0x15c,0x1f4)},'uart':{hex(o):word(c,0x14030000+o) for o in (4,0xc,0x14)}}
            (out/'diagnostic.json').write_text(json.dumps(diagnostic,indent=2)+'\n')
            raise
        finally:l.close()
    passed=all(x['idle_hook']==0x56000 for x in samples) and samples[-1]['tick']>samples[0]['tick'] and samples[-1]['led_count']>samples[0]['led_count'] and {1,2}<={x['gpio']&3 for x in samples}
    result={'stock_version':m['stock_version'],'stock_sha256':m['stock_sha256'],'application_sha256':m['application_sha256'],'records_sha256':hashlib.sha256(raw).hexdigest(),'records':len(frames),'before':before,'samples':samples,'registers':regs,'trace':trace,'passed':bool(passed)}
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(m['stock_version'],passed,flush=True)
    return 0 if passed else 1

if __name__=='__main__':raise SystemExit(main())
