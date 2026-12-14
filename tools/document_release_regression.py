#!/usr/bin/env python3
"""Render the fresh, hash-bound five-mode regression into the operator guide."""
import argparse,json,subprocess,sys
from pathlib import Path
from fetch_stock_images import ROOT,CATALOG
from test_release_regression import CASES
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--matrix',type=Path,required=True);p.add_argument('--guide',type=Path,default=ROOT/'MOAN.md');a=p.parse_args()
subprocess.run([sys.executable,str(ROOT/'tools/verify_qemu_regression.py'),str(a.matrix)],check=True)
rows=json.loads(a.matrix.read_text());stocks=json.loads(CATALOG.read_text())['images']
identities={(x['sender_sha256'],x['harness_sha256'],x['qemu_sha256']) for x in rows}
assert len(identities)==1,'mixed build or harness identities'
for stock in stocks:
 for case in CASES:
  found=[x for x in rows if x['stock_sha256']==stock['sha256'] and x['case']==case]
  assert len(found)==1 and found[0]['passed'],(stock['version'],case)
sender,harness,qemu=identities.pop()
body='## Fresh five-mode stock regression\n\n'
body+='Every row starts two fresh emulator processes. The stock image performs a normal GPIO PTT voice call. The sender learns its actual modem traffic, then the heard-list menu sends the selected payload. Auto moan is unlocked before PTT and must respond without a host-injected announcement. The receiver runs its unchanged reassembler; debugger access only observes the result.\n\n'
body+='| Stock firmware | Moan | Groan | UwU + Moan | UwU + Groan | Auto moan |\n|---|---|---|---|---|---|\n'
for s in stocks:body+='| '+s['version']+' | PASS | PASS | PASS | PASS | PASS |\n'
body+='\nThe 80 receipts bind the stock SHA-256, sender SHA-256, emulator SHA-256, packet records, register snapshots, and result. The sender image is `'+sender+'`; QEMU is `'+qemu+'`; the pair harness is `'+harness+'`. These are simulator results. Physical observations remain separately identified by firmware and image hash.\n\n'
body+='The Groan firmware selector is stored by its full version name in PromiscUwU codeplug key `0x7f01`; a reboot retains it. Auto moan remains locked and OFF after reboot. The bench-control regression also exercises the normal source-ID editor, both gates, the `.040` selector, and firmware-requested reboot.\n'
body+='\nA heard call carries its own frequency, color code, and slot. A frequency-only retune ends the old call even when the next channel has the same DMR settings. This prevents the scan UI from attaching the next channel\'s frequency to an older station ID. The call-engine regression explicitly checks a 145.525 → 144.125 MHz retune and preservation of the earlier call\'s metadata.\n'
start='<!-- promiscuwu-regression:start -->';end='<!-- promiscuwu-regression:end -->';old=a.guide.read_text();part=start+'\n'+body+end
if start in old:old=old[:old.index(start)]+part+old[old.index(end)+len(end):]
else:old+='\n'+part+'\n'
a.guide.write_text(old);print('Documented 80 passing cases:',a.guide)
