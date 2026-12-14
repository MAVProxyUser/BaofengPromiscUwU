#!/usr/bin/env python3
"""Curate passing menu captures and render reproducible payload waveform media."""
import argparse,json,shutil,subprocess,sys
from pathlib import Path
R=Path(__file__).resolve().parents[1];p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',type=Path,required=True);p.add_argument('--menu-results',type=Path,required=True);p.add_argument('--led-matrix',type=Path,required=True);p.add_argument('--cps-matrix',type=Path,required=True);p.add_argument('--stock-version');a=p.parse_args();release=R/'build/release';proof=release/'qemu-proof/menu-modes';proof.mkdir(parents=True,exist_ok=True)
rows=json.loads((a.menu_results/'results.json').read_text());assert all(x['result']['passed'] or (a.stock_version=='DM32.01.01.049' and 'qr-code' in x['case'] and len(x['result'].get('qr_packet_contracts',[]))==10 and all(q['passed'] for q in x['result']['qr_packet_contracts'])) for x in rows)
for row in rows:
 name=row['case'];src=a.menu_results/name;dst=proof/name;dst.mkdir(exist_ok=True)
 for n in ['result.json','QEMU_ONLY_receiver.json','sender-records.bin','stock-ptt-records.bin','sender-views.json','sender-bursts.jsonl']:
  shutil.copy2(src/n,dst/n)
shutil.copy2(a.menu_results/'results.json',proof/'results.json')
commands=[sys.executable,str(R/'tools/render_payload_waveforms.py'),'--source',str(a.source),'--out',str(release/'waveforms')]
for name in ['uwu','uwu-moan','moan','groan','uwu-groan','cps-uwu','cps-uwu-moan','cps-uwu-groan','qr-code','uwu-qr-code']:commands+=['--capture',name+'='+str(proof/name/'sender-bursts.jsonl')]
led=json.loads((a.led_matrix/'matrix.json').read_text());assert len(led)==16 and all(x['result']['passed'] for x in led)
for row in led:
 if a.stock_version and row['result']['stock_receipt']['stock_version']!=a.stock_version:continue
 version=row['result']['stock_receipt']['stock_version'];src=release/'qemu-proof/groan-stock-matrix'/Path(row['file']).stem/'sender-bursts.jsonl';assert src.exists();commands+=['--capture','groan-'+version+'='+str(src)]
cps=json.loads((a.cps_matrix/'matrix.json').read_text());assert len(cps)==(1 if a.stock_version else 16) and all(x['result']['passed'] for x in cps)
for row in cps:
 version=row['result']['stock_receipt']['stock_version'];src=release/'qemu-proof/cps-stock-matrix'/Path(row['file']).stem/'sender-bursts.jsonl';assert src.exists();commands+=['--capture','cps-uwu-'+version+'='+str(src)]
dual=json.loads((release/'qemu-proof/cps-groan-stock-matrix/matrix.json').read_text());assert len(dual)==(1 if a.stock_version else 16) and all(x['result']['passed'] for x in dual)
for row in dual:
 version=row['result']['stock_receipt']['stock_version'];src=release/'qemu-proof/cps-groan-stock-matrix'/Path(row['file']).stem/'sender-bursts.jsonl';assert src.exists();commands+=['--capture','cps-uwu-groan-'+version+'='+str(src)]
faulting=json.loads((release/'qemu-proof/cps-moan-stock-matrix/matrix.json').read_text());assert len(faulting)==(1 if a.stock_version else 16) and all(x['result']['passed'] for x in faulting)
for row in faulting:
 version=row['result']['stock_receipt']['stock_version'];src=release/'qemu-proof/cps-moan-stock-matrix'/Path(row['file']).stem/'sender-bursts.jsonl';assert src.exists();commands+=['--capture','cps-uwu-moan-'+version+'='+str(src)]
qr=json.loads((release/'qemu-proof/qr-regression/matrix.json').read_text());assert len(qr)==(2 if a.stock_version else 32) and all(x['passed'] or (a.stock_version=='DM32.01.01.049' and len(x['result'].get('qr_packet_contracts',[]))==10 and all(q['passed'] for q in x['result']['qr_packet_contracts'])) for x in qr)
for row in qr:
 if row['case']!='qr-code':continue
 version=row['version'];stem=version+'-'+row['stock_sha256'][:12];src=release/'qemu-proof/qr-regression'/stem/'qr-code/sender-bursts.jsonl';assert src.exists();commands+=['--capture','qr-code-'+version+'='+str(src)]
subprocess.run(commands,check=True)
A='<!-- promiscuwu-waveforms:start -->';B='<!-- promiscuwu-waveforms:end -->';manifest=json.loads((release/'waveforms/manifest.json').read_text());visuals=R/'images/waveforms';visuals.mkdir(parents=True,exist_ok=True)
for image in (release/'waveforms').glob('*.png'):shutil.copy2(image,visuals/image.name)
lookup={x['name']:x for x in manifest}
s='''## Waveforms and spectrograms

These are reproducible **48 kHz stereo I/Q WAV reconstructions** of the commands captured from the running sender's native modem. Left is I; right is Q. They are not microphone audio or independent over-the-air SDR recordings. The capture includes real native-codec AMBE voice bursts, link control, color code, timeslot, transmit frequency, and timestamps. The renderer supplies the modem's BPTC/Golay/embedded-LC coding and C4FM shaping, and decodes each generated data burst back to its captured twelve bytes as a check. `uwu-speaker-reference.wav` separately contains the five original audible PCM clips.

| Menu payload | Duration | Modem commands | I/Q WAV |
| --- | ---: | ---: | --- |
'''
for name in ['uwu','uwu-moan','moan','groan','uwu-groan','cps-uwu','cps-uwu-moan','cps-uwu-groan','qr-code','uwu-qr-code']:
 j=lookup[name];s+=f"| {name} | {j['seconds']:.2f} s | {j['modem_commands']} | `build/release/waveforms/{name}.wav` |\n"
s+='\n'
for name in ['uwu','uwu-moan','moan','groan','uwu-groan','cps-uwu','cps-uwu-moan','cps-uwu-groan','qr-code','uwu-qr-code']:s+=f'![{name} modem waveform](images/waveforms/{name}.png)\n\n'
s+='''The embedded spectrograms live in the repository-visible `images/waveforms/` directory. Every corresponding WAV, source capture, and decoded packet listing is included in the standalone archive under `build/release/`; these larger generated files are intentionally outside the normal Git source tree. `python3 tools/verify_document_media.py` checks the visual links and the duplicate spectrogram hashes.

The sender preserves the established first pass: Moan uses two 120-record messages; Groan and each CPS choice use one 180-record message. It then sends a bounded 207-record selective-retry repair, making the totals 447 and 387. QR uses ten pairs of 183 ordinary records plus 207 repair records, with a two-second quiet interval. The repair stages bytes by DBSN, repeats the 81 safe prefix blocks, repeats the counter block four times, then commits five redirected bytes through a proprietary SAP=1 header. Compare the complete record count, header placement, CRCs, payload bytes, and receiver result; duration alone is not a pass condition.

The waveform directory also contains a distinct `groan-DM32.<version>.wav` and `.png` for each validated release firmware selection. The CPS UwU profile has matching version-specific WAVs and PNGs. Their framing is fixed; their machine-code addresses, data bytes, and checksums differ. `manifest.json` records source-capture hashes, output hashes, command counts and exact durations. The complete modem JSONL captures are included beside the passing QEMU results.

Regenerate a waveform from any saved capture:

```sh
python3 tools/render_payload_waveforms.py --source build/upstream-fixed \\
  --out build/my-waveforms \\
  --capture moan=build/release/qemu-proof/menu-modes/moan/sender-bursts.jsonl
```

'''
section=A+'\n'+s+B
path=R/'MOAN.md';doc=path.read_text()
if A in doc:
 head,tail=doc.split(A,1);_,tail=tail.split(B,1);doc=head+section+tail
else:doc=doc.replace('## Troubleshooting',section+'\n\n## Troubleshooting')
path.write_text(doc)
print('Published all menu captures and',len(manifest),'waveform sets')
