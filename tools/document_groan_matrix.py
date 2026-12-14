#!/usr/bin/env python3
"""Publish verified version-specific LED results and their exact modem captures."""
import argparse,hashlib,json,shutil
from pathlib import Path
R=Path(__file__).resolve().parents[1];A='<!-- promiscuwu-groan-matrix:start -->';B='<!-- promiscuwu-groan-matrix:end -->'
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--matrix',type=Path,required=True);a=p.parse_args();rows=json.loads((a.matrix/'matrix.json').read_text());stock=R/'build/release/standalone/stock-images';assert {x['file'] for x in rows}=={x.name for x in stock.glob('*.bin')};proof=R/'build/release/qemu-proof/groan-stock-matrix';proof.mkdir(parents=True,exist_ok=True)
t=['| Receiving stock firmware | SHA-256 prefix | Idle callback | Tick address | Result |','| --- | --- | --- | --- | --- |']
for row in rows:
 j=row['result'];name=Path(row['file']).stem;src=a.matrix/name;profile=json.loads((R/'build/release/standalone/profiles'/(name+'.json')).read_text());s=profile['symbols'];assert j['passed'] and j['announcement']=='stock GPIO PTT',name;assert j['after']['idle_hook']==0x56000 and j['later']['led_count']>j['after']['led_count'],name;assert j['after']['tick']!=j['later']['tick'] and {1,2}<={x['gpio']&3 for x in j['led_samples']},name;assert hashlib.sha256((stock/row['file']).read_bytes()).hexdigest()==row['sha256'];dst=proof/name;dst.mkdir(exist_ok=True)
 for f in ['result.json','QEMU_ONLY_receiver.json','sender-records.bin','stock-ptt-records.bin','sender-views.json','sender-bursts.jsonl']:shutil.copy2(src/f,dst/f)
 t.append(f"| `{profile['version']}` | `{row['sha256'][:12]}` | `{s['os.idle_hook']['address']:#x}` | `{s['os.tick']['address']:#x}` | Red/green confirmed |")
(proof/'matrix.json').write_text(json.dumps(rows,indent=2)+'\n');text=A+'\n## Groan LED stock matrix\n\nEvery row boots the identified stock image, drives its ordinary PTT announcement, selects its exact receiver version in the sender menu, enters the binary-derived keypad password, and delivers the sender\'s actual queued records through the modeled modem. Read-only observations verify the installed idle callback, advancing scheduler and resident counters, and both LED GPIO states. These are emulator results; the existing physical stock LED confirmations are `.032` and `.049`.\n\n'+'\n'.join(t)+'\n\nExact plans and machine code are in `payloads/groan/`; complete register results and command captures are in `build/release/qemu-proof/groan-stock-matrix/`.\n'+B
for name in ['README.md','MOAN.md']:
 p=R/name;s=p.read_text()
 if A in s:
  h,z=s.split(A,1);_,z=z.split(B,1);s=h+text+z
 else:
  marker='<!-- promiscuwu-stock-matrix:end -->';assert marker in s;s=s.replace(marker,marker+'\n\n'+text)
 p.write_text(s)
print('Published',len(rows),'stock LED proofs')
