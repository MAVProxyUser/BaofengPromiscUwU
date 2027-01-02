#!/usr/bin/env python3
"""Deliver universal tick-trampoline Groan records to a derived receiver and confirm
that the HW tick-vector slot 0x10084 is redirected to the resident, the LED counter
advances, and the GPIO LEDs toggle — all without reading any per-version os.tick address.

Pass criteria (differ from test_debug_receiver_groan.py):
  * word(0x10084) == 0x56000 in every sample taken after delivery
    (the universal technique: the HW tick slot was patched, not os.tick)
  * led_count at 0x56100 is strictly increasing
  * GPIO bits 0-1 at 0x14100000 show both LED states {1, 2}
  * OSTickCtr is advancing (the original OS tick ISR was not broken)
"""
import argparse, hashlib, json, os, socket, time
from pathlib import Path
from qemu_runtime import machine, freeport, word, read_pc
from dbg2_client import Link, Dbg
from gdb_rsp import read_all_regs
from test_hardware_stock_matrix import ReliableLink

ROOT = Path(__file__).resolve().parents[1]

TICK_HW_SLOT = 0x10084          # universal HW tick vector slot
RESIDENT     = 0x56000          # where the trampoline lives
COUNTER_ADDR = 0x56100          # led counter (resident + 0x100)
GPIO_ADDR    = 0x14100000       # GPIO base


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--derived', type=Path, required=True,
                   help='debug-receiver build dir (contains manifest.json and qemu/)')
    p.add_argument('--payload', type=Path, required=True,
                   help='payloads/universal/<version>/ directory')
    a = p.parse_args()

    m = json.loads((a.derived / 'manifest.json').read_text())
    profile = next(
        json.loads(x.read_text())
        for x in (ROOT / 'build/release/standalone/profiles').glob('*.json')
        if json.loads(x.read_text())['sha256'] == m['stock_sha256']
    )
    idle    = profile['symbols']['os.idle_hook']['address']
    os_tick = profile['symbols']['os.tick']['address']
    tick_ctr = m['layout']['T_OSTICKCTR']

    out = a.derived / 'qemu-universal'
    out.mkdir(exist_ok=True)

    # Build a DMR2-format records file for the universal payload by patching
    # the universal dmr-records.bin blocks into the groan packet-contract
    # template for this firmware version (same structure, different installer code).
    groan_contract = ROOT / 'payloads/packet-contract/groan-049-dmr2.bin'
    univ_rec_path  = a.payload / 'dmr-records.bin'
    if not groan_contract.exists():
        raise FileNotFoundError(f'groan packet-contract not found: {groan_contract}')

    template = bytearray(groan_contract.read_bytes())
    univ_rec = univ_rec_path.read_bytes()
    rec_frames = [univ_rec[i:i+12] for i in range(0, len(univ_rec), 12)]
    for i, rec_data in enumerate(rec_frames):
        off = (32 + i) * 36
        # Skip the confirmed-data header frame: the sender QEMU substitutes the
        # radio's own DMR-ID as src, changing the CRC; keep the template value.
        if bytes(template[off+12:off+24]) != rec_data and template[off+10] == 6:
            continue
        template[off+12:off+24] = rec_data
    raw    = bytes(template)
    frames = [raw[i:i+36] for i in range(0, len(raw), 36)]
    assert all(f[:4] == b'DMR2' for f in frames)

    port = freeport()
    # Resolve QEMU binary: prefer env vars already set, then fall back to local
    # emulator tree, then the dm32uv-qemu-work build used for development.
    if 'QEMU_BINARY' not in os.environ or 'QEMU_BIOS' not in os.environ:
        candidates = [
            ROOT / 'build/emulator/qemu',
            Path.home() / 'Documents/dm32_mi_research/dm32uv-qemu-work/qemu',
        ]
        for c in candidates:
            qb = c / 'build/qemu-system-cskyv2'
            if qb.exists():
                os.environ.setdefault('QEMU_BINARY', str(qb))
                os.environ.setdefault('QEMU_BIOS', str(c / 'pc-bios'))
                break
    env = {
        'DM32_ADC_CH2':      '0x2e0',
        'DM32_SPINOR':       ROOT / 'build/release/standalone/fixtures/QEMU_ONLY_bench-codeplug.bin',
        'DM32_DMR_LINK_BIND': port,
        'DM32_DMR_LINK_PEER': freeport(),
    }

    with machine(a.derived / 'qemu/QEMU_ONLY_receiver.bin', out / 'receiver.log', env) as (c, uart):
        c.send_packet('c')
        time.sleep(3)
        l = ReliableLink('socket://127.0.0.1:' + str(uart), timeout=3, retries=2)
        d = Dbg(l, chunk=32)

        def snapshot():
            return {
                'tick_ctr':      d.readw(tick_ctr, 1)[0],
                'hw_tick_slot':  d.readw(TICK_HW_SLOT, 1)[0],
                'idle_hook':     d.readw(idle, 1)[0],
                'os_tick':       d.readw(os_tick, 1)[0],
                'led_count':     d.readw(COUNTER_ADDR, 1)[0],
                'gpio':          d.readw(GPIO_ADDR, 1)[0],
            }

        try:
            assert d.info()['build_id'] == m['build_id']
            before = snapshot()

            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                for f in frames:
                    s.sendto(f, ('127.0.0.1', port))
                    time.sleep(.06)

            time.sleep(1)
            samples = []
            for _ in range(12):
                samples.append(snapshot())
                time.sleep(.35)
            regs  = d.regs()
            trace = d.readw(m['trace_address'], 8)

        except Exception:
            c.sock.sendall(b'\x03')
            c.read_packet()
            diagnostic = {
                'registers':     read_all_regs(c),
                'tick_ctr':      word(c, tick_ctr),
                'hw_tick_slot':  word(c, TICK_HW_SLOT),
                'idle_hook':     word(c, idle),
                'led_count':     word(c, COUNTER_ADDR),
                'gpio':          word(c, GPIO_ADDR),
                'counter':       word(c, profile['symbols']['dmr.counter']['address']),
                'dbg_state': {
                    hex(o): word(c, m['layout']['DBG_STATE_ADDR'] + o)
                    for o in (0x80, 0xe0, 0x108, 0x11c, 0x120, 0x14c, 0x150, 0x15c, 0x1f4)
                },
            }
            (out / 'diagnostic.json').write_text(json.dumps(diagnostic, indent=2) + '\n')
            raise
        finally:
            l.close()

    # Pass conditions for the universal (HW tick-slot) technique:
    #   1. TICK_HW_SLOT was patched to point at the resident in every sample
    #   2. OS tick counter is still advancing (we did not break the OS tick ISR)
    #   3. LED counter is advancing
    #   4. Both GPIO LED states appeared in the samples
    tick_slot_ok = all(x['hw_tick_slot'] == RESIDENT for x in samples)
    tick_ctr_ok  = samples[-1]['tick_ctr'] > samples[0]['tick_ctr']
    led_count_ok = samples[-1]['led_count'] > samples[0]['led_count']
    gpio_ok      = {1, 2} <= {x['gpio'] & 3 for x in samples}

    passed = tick_slot_ok and tick_ctr_ok and led_count_ok and gpio_ok

    result = {
        'stock_version':       m['stock_version'],
        'stock_sha256':        m['stock_sha256'],
        'application_sha256':  m['application_sha256'],
        'records_sha256':      hashlib.sha256(raw).hexdigest(),
        'records':             len(frames),
        'technique':           'hw-tick-slot',
        'tick_hw_slot':        hex(TICK_HW_SLOT),
        'before':              before,
        'samples':             samples,
        'registers':           regs,
        'trace':               trace,
        'checks': {
            'tick_slot_patched': tick_slot_ok,
            'os_tick_alive':     tick_ctr_ok,
            'led_count_rising':  led_count_ok,
            'gpio_both_states':  gpio_ok,
        },
        'passed': bool(passed),
    }
    (out / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
    print(m['stock_version'], passed, flush=True)
    return 0 if passed else 1


if __name__ == '__main__':
    raise SystemExit(main())
