#!/usr/bin/env python3
"""Publish complete, hash-bound CPS UwU stock results and operator commands."""
import argparse,json,hashlib,shutil
from pathlib import Path
from fetch_stock_images import ROOT,CATALOG
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--matrix',type=Path,required=True);p.add_argument('--stock-version');a=p.parse_args()
rows=json.loads((a.matrix/'matrix.json').read_text());stocks=json.loads(CATALOG.read_text())['images'];stocks=[x for x in stocks if x['version']==a.stock_version] if a.stock_version else stocks;assert stocks;cases=('cps-uwu','cps-uwu-moan','cps-uwu-groan')
assert len(rows)==len(stocks)*3 and len({(r['sender_sha256'],r['harness_sha256'],r['qemu_sha256']) for r in rows})==1
proof=ROOT/'build/release/qemu-proof/cps-stock-matrix';proof.mkdir(parents=True,exist_ok=True);flat=[]
table=['| Stock firmware | CPS UwU | CPS UwU + moan | CPS UwU + groan |','|---|---|---|---|']
for stock in stocks:
 for case in cases:
  matched=[r for r in rows if r['stock_sha256']==stock['sha256'] and r['case']==case];assert len(matched)==1 and matched[0]['passed'],(stock['version'],case)
  row=matched[0];src=a.matrix/Path(stock['file']).stem/case;j=json.loads((src/'result.json').read_text());assert j==row['result'] and hashlib.sha256((src/'sender-records.bin').read_bytes()).hexdigest()==j['records_sha256']
  if case in cases:
   family=proof if case=='cps-uwu' else ROOT/('build/release/qemu-proof/cps-'+case.removeprefix('cps-uwu-')+'-stock-matrix')
   family.mkdir(parents=True,exist_ok=True);dst=family/Path(stock['file']).stem;dst.mkdir(exist_ok=True)
   for n in ('result.json','QEMU_ONLY_receiver.json','sender-records.bin','stock-ptt-records.bin','sender-views.json','sender-bursts.jsonl'):shutil.copy2(src/n,dst/n)
   if case=='cps-uwu':flat.append({'file':stock['file'],'sha256':stock['sha256'],'result':j})
 table.append('| `'+stock['version']+'` | PASS | PASS | PASS |')
(proof/'matrix.json').write_text(json.dumps(flat,indent=2)+'\n')
(ROOT/'build/release/qemu-proof/cps-groan-stock-matrix/matrix.json').write_text(json.dumps([{'file':s['file'],'sha256':s['sha256'],'result':next(r['result'] for r in rows if r['stock_sha256']==s['sha256'] and r['case']=='cps-uwu-groan')} for s in stocks],indent=2)+'\n')
(ROOT/'build/release/qemu-proof/cps-moan-stock-matrix/matrix.json').write_text(json.dumps([{'file':s['file'],'sha256':s['sha256'],'result':next(r['result'] for r in rows if r['stock_sha256']==s['sha256'] and r['case']=='cps-uwu-moan')} for s in stocks],indent=2)+'\n')
text='''## CPS UwU: a stock-readable execution marker

Choose **CPS UwU**, **CPS UwU + moan**, or **CPS UwU + groan**. The firmware selector must match the receiving stock image exactly. The combined Groan choice uses the same cancellable address-password gate as Groan LED. CPS UwU is private confirmed DMR data addressed to the selected station; it is not an audio clip. It installs a RAM callback through the real reassembly overflow. A subsequent ordinary CPS `PSEARCH` returns eight bytes: `06 55 77 55 21 55 77 55`, or ACK + `UwU!UwU`. Reboot removes the marker.

```sh
python3 tools/promisc_client.py --source build/upstream-fixed \\
  --port /dev/cu.usbserial-1120 send cps-uwu --station 123 --talkgroup 1 \\
  --frequency 145525000 --cc 1 --timeslot 1 --allow-rf
# Wait for the finite data call to finish, then query the target.
python3 tools/cps_uwu_client.py query --port /dev/cu.usbserial-2120 --expect uwu
```

Query last: stock CPS can enter programming mode and reboot on session timeout. For a fresh trial, `python3 tools/cps_uwu_client.py reset --port /dev/cu.usbserial-2120` sends the documented info-loop exit `FF FF FF FF 0C`, completes the `PROGRAM` / `02` / `06` handshake, sends the no-write exit, and waits for the radio to restart. The automatic hardware helpers stop before RF transmission if that handshake does not complete. A positive reply proves the RF installer executed and the version-specific callback address was correct. It does not substitute for Groan's independent GPIO observations. CPS UwU + moan installs the marker before freezing the scheduler; that frozen radio may no longer service CPS, so use CPS-only when the serial reply itself is the required observation.

The `.049` path is:

```text
32 addressed CSBK -> 64 warmups -> DATA_HEADER (send sequence 7, 83 blocks)
    DBSN 0..80: 810 bytes copied from RXBUF into 0x3c2b6 onward
                installer staged at 0x3c2c8
    DBSN 81:    04 64 00 00 ... -> count @ 0x3c5e0 = 0x6404
                stock copy adds 10 -> 0x640e
    DBSN 82:    c8 c2 03 00 ... -> 0x3c2b6 + 0x640e = 0x426c4
                idle callback now points to the staged installer
    idle task:  clear temporary hook; copy resident to 0x56800
                replace CPS TX callback @ 0x18000a88 with 0x56800
    PSEARCH:    wrapper matches ACK + DP570UV, substitutes ACK + UwU!UwU
                tail-jumps to stock CPS transmit @ 0x0302b72c
```

The resident occupies `0x56800..0x5690b`, separate from Groan's `0x56000` LED resident. Its reply counter is at `0x56908`. Every other version comes from its hash-verified profile, including the NRF-family CPS slot at `0x18000a90`. The installer also resets the accumulated byte count and the four-byte receive-active state at `dmr.rx_state + 12`. CPS UwU + moan uses its own 180-record first pass plus the 207-record repair: after installing the marker, its executable installer sets the counter to `0x5555775f` and calls the stock `memcpy(buffer + counter, stage, 10)`, producing the documented CPU fault. This is an explicit terminal action by code already executing through the overflow. CPS UwU + groan uses a separate 180-record first pass plus repair whose installer also copies the unchanged LED resident to `0x56000`, clears its counter, and installs the idle hook. Each compound result comes from one genuine reassembly overflow; neither depends on a second receive session. The original standalone Moan and Groan first passes are preserved; their bounded repair is documented below.

Generate all sixteen packet plans, exact machine-code bytes, and the sender table with `python3 tools/build_cps_uwu_profiles.py`. Run `tools/test_cps_uwu_pair.py` for one stock image or `tools/test_cps_uwu_matrix.py` for the complete corpus. The standalone archive includes the captured records, decoded headers/DBSN/CRC9/CRC32 fields, per-version C-SKY disassembly, and reconstructed I/Q WAVs. `tools/test_cps_uwu_hardware.py` performs one finite bench send and accepts only the exact ordinary CPS reply; optional DBG2 observations are read-only.

'''+ '\n'.join(table)+'\n\nThese are two-radio QEMU results through the unchanged stock reassembler and real stock CPS UART. Physical results are identified separately.\n'
start='<!-- promiscuwu-cps-uwu:start -->';end='<!-- promiscuwu-cps-uwu:end -->';path=ROOT/'MOAN.md';s=path.read_text();section=start+'\n'+text+end
if start in s:s=s[:s.index(start)]+section+s[s.index(end)+len(end):]
else:s=s.replace('## Troubleshooting',section+'\n\n## Troubleshooting')
path.write_text(s);print('Published',len(rows),'CPS UwU stock proofs')
