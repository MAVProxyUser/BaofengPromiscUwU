#!/usr/bin/env python3
"""Flash validated DBG2 receivers, send one finite DMR PoC, and save crash evidence."""
import argparse
import datetime
import hashlib
import json
import re
import struct
import subprocess
import sys
import time
from pathlib import Path
from dbg2_client import Link, Dbg, DbgError, decode_record

ROOT = Path(__file__).resolve().parents[1]
LOADER_MAGIC = 0x544f4f42
RESET_MAGIC = 0x21544252


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2) + '\n')


def prove_moan(before, after, later, profile):
    """Bind a fresh frozen scheduler to the actual stock unchecked-copy call."""
    sym = lambda name: profile['symbols'][name]['address']
    f = after.get('fault') or {}
    regs = f.get('r') or [0] * 16
    expected_destination = (sym('dmr.buffer') + after['counter']) & 0xffffffff
    from firmware_offsets import proprietary_copy_return
    stock=next((ROOT/'build/release/standalone/stock-images').glob('*-'+profile['sha256'][:12]+'.bin'))
    allowed_calls={(sym('dmr.unchecked_copy')+18,10),
                   (proprietary_copy_return(stock,profile),5)}
    checks = {
        'accepted_header': after['trace']['headers'] > before['trace']['headers'],
        'counter_corrupted': after['counter'] > 0x7ffff,
        'scheduler_stopped': after['tick'] == later['tick'],
        'fault_crc': bool(f.get('crc_ok')),
        'current_boot_fault': f.get('boot') == after['info']['boot_count'],
        'fault_tick': f.get('tick') == after['tick'],
        'unchecked_copy_return': (regs[15],regs[2]) in allowed_calls,
        'memcpy_exception': sym('os.memcpy') <= f.get('epc',0) < sym('os.memcpy') + 64,
        'redirected_destination': regs[0] == expected_destination,
        'expected_copy_size': (regs[15],regs[2]) in allowed_calls,
    }
    return {'passed': all(checks.values()), 'checks': checks,
            'expected_destination': expected_destination,
            'corrupted_counter': after['counter']}


class ReliableLink(Link):
    def xfer(self, cmd, payload=b'', **kwargs):
        if cmd in (1, 2, 0x10, 0x12, 0x20, 0x30):
            return self.xfer_resync(cmd, payload)
        try:
            return super().xfer(cmd, payload, **kwargs)
        except DbgError:
            # Observation commands are safe to repeat. Mutations use their
            # explicit one-shot resynchronization path below.
            if cmd in (1, 2, 0x10, 0x12, 0x20, 0x30):
                return self.xfer_resync(cmd, payload)
            raise


class Campaign:
    def __init__(self, args):
        self.a = args
        self.require_groan=args.mode in ('both','groan')
        self.a.out.mkdir(parents=True, exist_ok=True)
        self.profiles = {j['sha256']: j for p in
                         (ROOT/'build/release/standalone/profiles').glob('*.json')
                         for j in [json.loads(p.read_text())]}
        self.rows = []
        self.sender = self.sender_command('info', capture=True)
        write_json(self.a.out/'sender.json', self.sender)

    def sender_command(self, *args, capture=False, log=None):
        cmd = [sys.executable, str(ROOT/'tools/promisc_client.py'),
               '--source', str(self.a.source), '--port', self.a.sender_port, *args]
        if capture:
            return json.loads(subprocess.check_output(cmd, text=True))
        if log:
            with log.open('w') as f:
                subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, check=True)
        else:
            subprocess.run(cmd, check=True)

    def sender_groan_setup(self, version):
        from promisc_client import open_link
        from payload_passwords import passwords
        names=re.findall(r'"(DM32[^" ]+)"',(ROOT/'overlay/core/radio/groan_records.h').read_text().splitlines()[2])
        index=names.index(version)
        elf=getattr(self.a,'sender_elf',self.a.source/'build/classic-test/rfoundry_dm32.elf')
        if not elf.exists():elf=ROOT/'build/release/baofeng-promiscuwu.elf'
        password=passwords(elf)['radio_groan_request']['decimal']
        d=open_link(self.a.sender_port,self.a.source)
        def key(n):d.request(6,bytes([0,n,0,0]));time.sleep(.3)
        def screen():return d.request(9,b'\x06')[5:].decode('ascii','replace')
        def home():
            for _ in range(12):
                if 'ui.screen=home\n' in screen():return
                key(6)
            raise RuntimeError('Cannot return to listening screen: '+screen())
        def focus(index):
            current=int(re.search(r'ui.focus=(\d+)',screen()).group(1))
            for _ in range(abs(index-current)):key(2 if index>current else 1)
        try:
            d.request(6,b'\x02');home();key(24);focus(6)
            key(5);key(5)
            assert 'ui.screen=groan-version\n' in screen(),screen()
            focus(index)
            key(5);home();key(24);focus(3)
            key(5)
            focus(6)
            key(5)
            focus(3)
            key(5)
            if 'ui.screen=sender-unlock\n' in screen():
                for digit in str(password):key(9+int(digit))
                key(5)
            assert 'ui.screen=send-settings\n' in screen()
            home()
        finally:d.close()

    def connect(self, wait=40):
        deadline = time.monotonic() + wait
        last = None
        while time.monotonic() < deadline:
            link = None
            try:
                link = ReliableLink(self.a.receiver_port, timeout=3, retries=2)
                dbg = Dbg(link, chunk=32)
                if not link.wake():
                    assert dbg.ping() == b'UCOS-DBG1'
                return link, dbg
            except Exception as exc:
                last = exc
                if link:
                    link.close()
                print('DBG2 wait:', exc, flush=True)
                time.sleep(.5)
        raise RuntimeError('receiver monitor unavailable: ' + str(last))

    @staticmethod
    def validated_manifest(folder, require_groan=False):
        m = json.loads((folder/'manifest.json').read_text())
        q = json.loads((folder/'qemu/result.json').read_text())
        c = json.loads((folder/'qemu-crash/result.json').read_text())
        assert hashlib.sha256((folder/'receiver-application.bin').read_bytes()).hexdigest() == m['application_sha256']
        assert q['passed'] and q['application_sha256'] == m['application_sha256']
        assert q['reset_info']['reset_count'] > q['info']['reset_count']
        assert c['passed'] and c.get('application_sha256', m['application_sha256']) == m['application_sha256']
        if require_groan:
            g=json.loads((folder/'qemu-groan/result.json').read_text())
            assert g['passed'] and g['application_sha256']==m['application_sha256']
        return m

    def install(self, folder, m):
        link, dbg = self.connect()
        try:
            if dbg.info()['build_id'] == m['build_id']:
                return
            status, _ = link.xfer_resync(0x5f, struct.pack('<I', LOADER_MAGIC))
            assert status == 0
        finally:
            link.close()
        time.sleep(.7)
        with (self.a.out/(folder.name+'-flash.log')).open('w') as log:
            run = subprocess.run([sys.executable, str(ROOT/'build/release/serial-flasher/serial_loader.py'),
                                  '--model', 'dm32', str(folder/'receiver-vendor-update.bin'),
                                  '--port', self.a.receiver_port, '--yes'],
                                 stdout=log, stderr=subprocess.STDOUT, timeout=900)
        if run.returncode:
            text=(self.a.out/(folder.name+'-flash.log')).read_text()
            if 'step 7 (erase):' not in text or 'writing 1/' in text:
                raise RuntimeError('vendor update failed; see '+folder.name+'-flash.log')
            with (self.a.out/(folder.name+'-resume.log')).open('w') as log:
                subprocess.run([sys.executable,str(ROOT/'tools/resume_vendor_erase.py'),
                                '--port',self.a.receiver_port,'--image',str(folder/'receiver-vendor-update.bin'),
                                '--after-erase-before-block-1'],stdout=log,stderr=subprocess.STDOUT,check=True,timeout=900)
        link, dbg = self.connect()
        try:
            assert dbg.info()['build_id'] == m['build_id']
        finally:
            link.close()

    def reset(self, m):
        link, dbg = self.connect()
        try:
            old = dbg.info()
            assert old['build_id'] == m['build_id']
            status, _ = link.xfer_resync(0x5e, struct.pack('<I', RESET_MAGIC))
            assert status == 0
        finally:
            link.close()
        time.sleep(4)
        link, dbg = self.connect()
        try:
            new = dbg.info()
            assert new['build_id'] == m['build_id']
            assert new['reset_count'] > old['reset_count']
            return {'before': old, 'after': new}
        finally:
            link.close()

    def snapshot(self, m, path):
        sy = lambda name: self.profiles[m['stock_sha256']]['symbols'][name]['address']
        link, dbg = self.connect()
        result = {}
        def save(key, value):
            result[key] = value
            write_json(path, result)
        try:
            save('info', dbg.info())
            save('trace', dict(zip(('magic', 'headers', 'blocks', 'last_before', 'last_tick',
                                    'last_after', 'copies', 'dispatch_calls'), dbg.readw(m['trace_address'], 8))))
            if m.get('trace_words',8)>8:
                raw=dbg.readw(m['trace_address']+32,m['trace_words']-8)
                save('dispatch', {'type_status_counts':[raw[n:n+4] for n in range(0,64,4)],'last_args':raw[64:68],'last_wire_hex':struct.pack('<3I',*raw[68:71]).hex(),'header_seen':raw[71],'last_header_hex':struct.pack('<3I',*raw[72:75]).hex(),'last_header_args':raw[75:79],'l2_rx_status':raw[79],'l2_config':raw[80],'last_dispatch_frequency_hz':raw[81]})
            for name, address in [('counter', sy('dmr.counter')), ('tick', sy('os.tick')),
                                  ('idle_hook',sy('os.idle_hook')),('led_count',0x56100),('gpio',0x14100000),
                                  ('frequency_hz', sy('radio.frequency_pair')),
                                  ('own_id', sy('dmr.own_id'))]:
                value = dbg.readw(address, 1)[0]
                save(name, value * 10 if name == 'frequency_hz' else value)
            save('cc', dbg.peek(sy('dmr.configured_cc'), 1)[0] & 15)
            save('regs', dbg.regs())
            fault = dbg.fault_get()
            save('fault', decode_record(fault) if fault else None)
        finally:
            link.close()
        return result

    def test_one(self, folder):
        deadline=time.monotonic()+self.a.wait_validation
        while self.require_groan and not (folder/'qemu-groan/result.json').exists() and time.monotonic()<deadline:
            time.sleep(1)
        m = self.validated_manifest(folder,self.require_groan)
        dest = self.a.out/folder.name/self.a.mode
        dest.mkdir(parents=True, exist_ok=True)
        existing = dest/'result.json'
        if existing.exists():
            old = json.loads(existing.read_text())
            if old.get('passed') and old.get('monitor_application_sha256') == m['application_sha256'] and old.get('sender',{}).get('git') == self.sender.get('git'):
                return old
        print(m['stock_version'], 'flashing/identifying', flush=True)
        self.install(folder, m)
        if self.a.mode=='groan':self.sender_groan_setup(m['stock_version'])
        attempts = []
        for number in range(1, self.a.attempts + 1):
            run = dest/('attempt-%02d' % number)
            run.mkdir(exist_ok=True)
            print(m['stock_version'], 'attempt', number, 'software reset', flush=True)
            write_json(run/'reset.json', self.reset(m))
            before = self.snapshot(m, run/'before.json')
            assert before['frequency_hz'] == self.a.frequency, ('receiver channel mismatch', before['frequency_hz'])
            assert before['counter'] == 0
            self.sender_command('send', self.a.mode, '--station', str(before['own_id']),
                                '--talkgroup', '9', '--frequency', str(self.a.frequency),
                                '--cc', str(before['cc']), '--timeslot', '1', '--allow-rf', log=run/'send.log')
            time.sleep(42)
            after = self.snapshot(m, run/'after.json')
            time.sleep(1)
            later = self.snapshot(m, run/'later.json')
            rx_trace = None
            if m.get('rx_ring'):
                from read_rx_trace import read_trace, save_report
                link, dbg = self.connect()
                try:
                    dbg.chunk = 256
                    ring, raw_ring = read_trace(dbg, m)
                finally:
                    link.close()
                save_report(ring, raw_ring, run/'rx-trace.json')
                rx_trace = {'file': 'attempt-%02d/rx-trace.json' % number,
                            'total': ring['total'], 'overwritten': ring['overwritten'],
                            'raw_sha256': ring['raw_sha256'], 'summary': ring['summary']}
            led_samples=[]
            if self.a.mode=='groan':
                link,dbg=self.connect()
                try:
                    for _ in range(12):
                        led_samples.append({'gpio':dbg.readw(0x14100000,1)[0],'led_count':dbg.readw(0x56100,1)[0]});time.sleep(.35)
                finally:link.close()
                passed=(after['idle_hook']==0x56000 and after['tick']!=later['tick'] and later['led_count']>after['led_count'] and {1,2}<={x['gpio']&3 for x in led_samples})
            else:
                fault_proof = prove_moan(before, after, later, self.profiles[m['stock_sha256']])
                passed = fault_proof['passed']
            attempt = {'number': number, 'before': before, 'after': after, 'later': later, 'passed': bool(passed)}
            if rx_trace: attempt['rx_trace'] = rx_trace
            if self.a.mode != 'groan': attempt['fault_proof'] = fault_proof
            if led_samples:attempt['led_samples']=led_samples
            attempts.append(attempt)
            print(m['stock_version'], 'PASS' if passed else 'NOT PROVEN', hex(after['counter']), after['trace'], flush=True)
            if passed:
                break
        result = {'time_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
                  'stock_version': m['stock_version'], 'stock_sha256': m['stock_sha256'],
                  'monitor_application_sha256': m['application_sha256'], 'monitor_build_id': m['build_id'],
                  'sender': self.sender, 'mode':self.a.mode,'receiver_memory_writes': False,
                  'attempts': attempts, 'passed': any(x['passed'] for x in attempts)}
        write_json(existing, result)
        return result

    def run(self):
        folders = sorted((x for x in self.a.derived_dir.iterdir() if (x/'manifest.json').exists()),
                         key=lambda x: (0 if x.name.startswith('DM32.01.01.049-') else
                                        2 if x.name.startswith('DM32.00.') else 1, x.name))
        modes=['moan','groan'] if self.a.mode=='both' else [self.a.mode]
        for folder in folders:
            if self.a.only and self.a.only not in folder.name:
                continue
            for mode in modes:
                self.a.mode=mode
                result = self.test_one(folder)
                self.rows.append(result)
                write_json(self.a.out/'matrix.json', self.rows)
                if not result['passed']:
                    print('Stopping before another flash: establish complete RF reception for this image first.', flush=True)
                    return 1
        return 0 if self.rows else 1


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--receiver-port', required=True)
    p.add_argument('--sender-port', required=True)
    p.add_argument('--source', type=Path, default=ROOT/'build/upstream-fixed')
    p.add_argument('--derived-dir', type=Path, default=ROOT/'build/release/debug-receivers')
    p.add_argument('--out', type=Path, default=ROOT/'build/release/hardware-proof/stock-matrix')
    p.add_argument('--only')
    p.add_argument('--mode', choices=['moan','uwu-moan','groan','both'], default='both')
    p.add_argument('--wait-validation',type=int,default=0,help='Wait for a concurrent QEMU Groan validation before flashing')
    p.add_argument('--attempts', type=int, choices=[1, 2, 3], default=2)
    p.add_argument('--frequency', type=int, choices=[144125000, 145525000], default=145525000)
    p.add_argument('--allow-rf', action='store_true')
    args = p.parse_args()
    if not args.allow_rf:
        p.error('--allow-rf is required')
    return Campaign(args).run()


if __name__ == '__main__':
    raise SystemExit(main())
