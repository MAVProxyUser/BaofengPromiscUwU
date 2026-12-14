#!/usr/bin/env python3
"""Publish the completed, hash-bound two-radio QEMU matrix."""
import argparse
import hashlib
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
START = '<!-- promiscuwu-stock-matrix:start -->'
END = '<!-- promiscuwu-stock-matrix:end -->'

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--matrix', type=Path, required=True)
    a = p.parse_args()
    rows = json.loads((a.matrix/'matrix.json').read_text())
    stock = ROOT/'build/release/standalone/stock-images'
    assert {x['file'] for x in rows} == {x.name for x in stock.glob('*.bin')}, 'incomplete corpus'
    proof = ROOT/'build/release/qemu-proof/stock-matrix'
    proof.mkdir(parents=True, exist_ok=True)
    table = ['| Stock firmware | SHA-256 prefix | PTT records | Moan records | Result |',
             '| --- | --- | ---: | ---: | --- |']
    for row in rows:
        r = row['result'];name = Path(row['file']).stem;src = a.matrix/name
        assert r['passed'] and r['announcement']=='stock GPIO PTT', name
        assert r['packet_contract']['passed'] and r['packet_contract']['records']==447 and r['after']['counter']==0x5555775f and r['after']['pc']==0x0300c080, name
        assert r['after']['tick']==r['later']['tick'] and r['stock_voice_lc'], name
        assert all('registers' in r[x] for x in ('before','after','later')), name
        assert hashlib.sha256((stock/row['file']).read_bytes()).hexdigest()==row['sha256'], name
        assert hashlib.sha256((src/'sender-records.bin').read_bytes()).hexdigest()==r['records_sha256'], name
        dest=proof/name;dest.mkdir(exist_ok=True)
        for f in ('result.json','QEMU_ONLY_receiver.json','sender-records.bin','stock-ptt-records.bin','sender-views.json'):
            shutil.copy2(src/f,dest/f)
        table.append(f"| `{r['stock_receipt']['stock_version']}` | `{row['sha256'][:12]}` | {r['stock_ptt_records']} | {r['records']} | Freeze confirmed |")
    (proof/'matrix.json').write_text(json.dumps(rows,indent=2)+'\n')
    prose = (f'All **{len(rows)} published stock images** complete the stock-PTT → heard-radio selection → moan → stopped-scheduler test. '
      'The stock corpus is pinned to [BaoFengMemoryCorruption commit d6ace9b](https://github.com/MAVProxyUser/BaoFengMemoryCorruption/tree/d6ace9b07e14249c8543bd95f27941017070292f/firmware/stock-images). '
      'Each result records the original image hash, the exact emulator startup compatibility bytes, the emitted DMR2 records, and full before/after CPU registers. '
      'The success condition is counter `0x5555775f`, fault PC `0x0300c080`, and an unchanged scheduler tick after another second of execution. '
      'The original receive/reassembly code executes in every row.\n\n'+ '\n'.join(table)+
      '\n\nThe `.00.01.048` corpus file is a truncated analysis image. Its missing suffix comes from the byte-matching [complete stock dump](https://github.com/awkaplan/dm32uv-re/blob/024a0a9ad269f725d24534d355b0f5c975ddb292/data/firmware/patching/progmem_stock_DP570UV_20260926_FULL.bin), SHA-256 `9b08ce6d8d0b63617d9c1f9548d93ea6008a9ebce5cd36089752f74a62a09716`; the wrapper checks the entire shared prefix. '
      'The physical data-only and combined tests are confirmed on stock `.049`. The other rows establish emulator behavior at the decoded modem boundary; RF reception on each corresponding physical radio is not independently claimed. '
      'The standalone archive carries every stock file, profile, compatibility receipt, packet capture, and register result under `build/release/standalone/` and `build/release/qemu-proof/stock-matrix/`.')
    section=START+'\n## PromiscUwU stock firmware test matrix\n\n'+prose+'\n'+END
    for name,anchor in [('README.md','**Experimental firmware'),('MOAN.md','## Troubleshooting')]:
        path=ROOT/name;s=path.read_text()
        if START in s:
            head,tail=s.split(START,1);_,tail=tail.split(END,1);s=head+section+tail
        else:
            index=s.index(anchor);s=s[:index]+section+'\n\n'+s[index:]
        path.write_text(s)
    print(f'Published {len(rows)} complete stock proofs')

if __name__=='__main__':main()
