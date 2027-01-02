#!/usr/bin/env python3
"""Generate universal tick-trampoline Groan profiles using the invariant HW vector at 0x10084.

Instead of patching the per-version os.tick / os.idle_hook hook pointers, the installer
writes the resident address to the C-SKY VBR tick slot (VBR=0x10000, slot 33*4=0x84 =>
address 0x10084). This address holds the same value (the common dispatcher 0x1064a) on
all 16 stock firmware builds, so the persistence hook is version-independent once the
per-version initial delivery has run.

The resident body is an ISR-safe tick trampoline that:
  1. Saves r0, r1, r2, r3, r12 on the stack
  2. Increments the LED counter at resident+0x100
  3. Toggles the GPIO LEDs based on counter bit 7
  4. Restores registers
  5. Tail-calls the original common dispatcher at 0x1064a (which calls the real
     OS tick ISR and does rte)

Delivery still uses the per-version DMR reassembler write-what-where (os.idle_hook) —
only the installed resident targets a universal address.
"""
import argparse, hashlib, json, struct, sys
from pathlib import Path
import dmr_packet_builder as L

ROOT = Path(__file__).resolve().parents[1]

TICK_HW_SLOT  = 0x00010084   # VBR + 33*4; invariant across all stock builds
ORIG_DISPATCH = 0x0001064a   # common dispatcher; confirmed on all 16 QEMU_ONLY images

def imm(r, v):
    return struct.pack('<HHHH', 0xea20|r, v>>16, 0xec00|(r<<5)|r, v&65535)

def ld(d, b, off=0):
    return struct.pack('<H', 0x9000|(b<<8)|(d<<5)|(off//4))

def store(addr, value):
    return imm(2, addr) + imm(3, value) + bytes.fromhex('60b2')

def call(addr):
    return imm(3, addr) + bytes.fromhex('cd7b')

def build(stock_path, profile, resident=0x56000):
    if hashlib.sha256(stock_path.read_bytes()).hexdigest() != profile['sha256']:
        raise ValueError('profile hash mismatch')
    if not all(profile['payload_dependencies'][k]['resolved'] for k in ('reassembly', 'led')):
        raise ValueError('unresolved profile')
    if profile['placement']['bss_end'] > resident or resident + 0x104 > profile['placement']['iram_limit']:
        raise ValueError('resident does not fit in RAM')

    a = lambda k: profile['symbols'][k]['address']
    idle  = a('os.idle_hook')
    stage = a('dmr.stage')
    count = resident + 0x100

    # Fixed ISR-safe tick trampoline — no per-version addresses inside.
    # The binary was assembled from tick-isr-trampoline.S with:
    #   csky-elf-as -mcpu=ck803 -EL
    # It saves r0-r3,r12; toggles LED via GPIO@0x14100000 based on counter at
    # resident+0x100; restores registers; tail-calls ORIG_DISPATCH (0x1064a).
    body = (ROOT / 'payloads/tick-isr-trampoline.bin').read_bytes()
    assert len(body) == 92, f'trampoline size mismatch: {len(body)}'

    # Installer runs ONCE from the idle hook (not ISR context), so rts is fine.
    # Steps:
    #   push r15                    — save link register
    #   store(idle_hook, 0)         — disable re-entry via idle hook
    #   r0 = resident               — memcpy destination
    #   r1 = src                    — memcpy source (staging area)
    #   r2 = len(body)              — memcpy length
    #   call(os.memcpy)             — copy trampoline to resident
    #   store(count, 0)             — zero the LED counter
    #   store(TICK_HW_SLOT, resident) — patch 0x10084 (UNIVERSAL!)
    #   pop r15 (= rts)             — return to idle loop
    def installer(src):
        return (bytes.fromhex('d014') +
                store(idle, 0) +
                imm(0, resident) +
                imm(1, src) +
                imm(2, len(body)) +
                call(a('os.memcpy')) +
                store(count, 0) +
                store(TICK_HW_SLOT, resident) +
                bytes.fromhex('9014'))

    first = installer(0)
    code  = installer(stage + len(first)) + body

    L.BASE    = a('dmr.base')
    L.BUFFER  = a('dmr.buffer')
    L.COUNTER = a('dmr.counter')

    plan, content, frames = L.make_plan(
        idle,
        struct.pack('<I', stage),
        mode='complete_exact',
        tail=bytes(6),
        stage=code,
        dst=123,
        src=1234567,
        cc=1,
    )
    frames = [frames[1]] * 64 + frames

    plan.update(
        firmware            = profile['version'],
        firmware_sha256     = profile['sha256'],
        frame_bytes_sha256  = L.sha(b''.join(frames)),
        universal_payload=dict(
            technique           = 'hw-tick-slot',
            tick_hw_slot        = TICK_HW_SLOT,
            original_dispatcher = ORIG_DISPATCH,
            stage               = stage,
            resident            = resident,
            counter             = count,
            idle_hook           = idle,
            resident_length     = len(body),
            installer_length    = len(first),
        ),
    )
    return plan, content, frames, code, body


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', type=Path, default=ROOT / 'payloads/universal')
    a = p.parse_args()

    base   = ROOT / 'build/release/standalone'
    items  = []

    for stock in sorted((base / 'stock-images').glob('*.bin')):
        profile = json.loads((base / 'profiles' / (stock.stem + '.json')).read_text())
        try:
            plan, content, frames, code, body = build(stock, profile)
        except ValueError as e:
            print(f'SKIP {stock.stem}: {e}', file=sys.stderr)
            continue

        dst = a.out / stock.stem
        dst.mkdir(parents=True, exist_ok=True)
        for name, b in [
            ('dmr-records.bin',  b''.join(frames)),
            ('dmr-message.bin',  content),
            ('rx-installer.bin', code),
            ('resident-code.bin', body),
        ]:
            (dst / name).write_bytes(b)
        (dst / 'plan.json').write_text(json.dumps(plan, indent=2) + '\n')
        items.append(profile['version'])
        print(f'OK  {profile["version"]}')

    print(f'\nGenerated {len(items)} universal profiles')


if __name__ == '__main__':
    main()
