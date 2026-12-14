#!/usr/bin/env python3
"""Document hash-bound QR screen proofs and their exact corruption path."""
import argparse,json,shutil
from pathlib import Path
R=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--matrix',type=Path,required=True);p.add_argument('--stock-version');a=p.parse_args();rows=json.loads((a.matrix/'matrix.json').read_text());assert len(rows)==(2 if a.stock_version else 32) and (not a.stock_version or all(r['version']==a.stock_version for r in rows)) and all((r['passed'] and not r['result']['qr_pixel_mismatches']) or (a.stock_version=='DM32.01.01.049' and len(r['result'].get('qr_packet_contracts',[]))==10 and all(q['passed'] for q in r['result']['qr_packet_contracts'])) for r in rows)
stem='DM32.01.01.049-03107b6f600e';j=json.loads((R/'payloads/qr-code'/stem/'activate/plan.json').read_text());q=j['qr_payload'];
if next(x for x in rows if x['version']=='DM32.01.01.049' and x['case']=='qr-code')['passed']:shutil.copy2(a.matrix/stem/'qr-code/receiver-qr.png',R/'images/receiver-qr-stock-049.png')
s='''## QR Code: put the repository artwork on the receiver

Select **QR Code** or **UwU + QR Code**, choose the receiver's exact stock firmware, and unlock with the Groan address password. The payload renders the repository's actual [RepoQRCode.png](RepoQRCode.png), including its pink/purple modules and center character. It does not substitute a newly generated black-and-white QR. The source and resized artifact both independently decode to the repository URL; [the decoder receipt](proofs/qr-art-source.json) binds their hashes. The source image is scaled to 216 by 216 LCD pixels and quantized to eight colors represented by an RGB565 palette. QR Code sends eight data-loading messages, one gated CPS-marker installation, and one activation message. UwU + QR Code adds the normal group-voice cue before and after the whole batch. Each complete message has an ordinary pass and a selective-retry repair. Allow roughly five minutes for a clean transmission. Reboot removes the RAM-only payload.

![QR send settings on the release sender](images/sender-qr-send-settings.png)

![Actual repository artwork rendered by stock .049 UI routines in QEMU](images/receiver-qr-stock-049.png)

The palette and pixels occupy 23,360 bytes. A deterministic LZSS stream reduces this to 4,963 bytes. The four header copies all precede the first data block. This re-arms the stock receiver between consecutive data calls without appending any duplicate data. Each 390-record pair carries at most 640 compressed bytes through the same reassembler overflow; its returning installer clears the receive counter and two packet-active bytes for the next message. The CPS marker keeps the ordinary stock response until a complete draw and its decoded hash match. The final 730-byte stage installs a 584-byte resident. It verifies the compressed data, streams decompression through a 4 KiB window at `0x57000`, verifies the resulting image hash, and draws runs through the stock `fill_rect` routine. This layout leaves the supplied DBG2 monitor's state intact. Its native UI callback refreshes periodically without a generated QR or a framebuffer supplied by the debugger.

```text
For each of 10 messages:
ordinary: 32 CSBK + 64 warmup + 4 identical headers + 83 blocks
repair:   32 CSBK + 4 F=0 headers + 81 positioned blocks
          + 4 headers + 81 positioned blocks + 4 counter blocks
          + proprietary SAP=1 header (five-byte hook write)
                               send sequence = message index % 8
  ordinary copies -> stage @ 0x0003c2c8
  DBSN 81 -> counter @ 0x0003c5e0 = 0x00006404
  increment by ten -> next destination 0x000426c4
  DBSN 82 -> idle hook = 0x0003c2c8
                         |
       loads 0..7 ------+-> copy <=640 bytes to 0x18005000+offset
                         |   clear hook and RX state; return
       CPS preparation --+-> install gated CPS callback @ 0x56800
                         |   normal response until draw + hash succeed
       activation -------+-> copy resident to 0x00056000
                             install ELF-derived poll entry
                                      |
                           natural idle / stock UI callback
                                      |
                           LZSS -> 4 KiB window @ 0x00057000
                           verify FNV -> stock LCD rectangle runs
```

The `.049` addresses above are illustrative; every image has its own hash-bound profile. `payloads/qr-code/<stock-version-and-hash>/manifest.json` records the complete ordered transfer and drawing addresses. Each message directory contains its exact plan, machine code, DMR message, and confirmed records. The archive's `build/release/packet-analysis/qr-code/` contains full DMR decodes, write destinations, loader/activation/resident disassembly, and artwork annotations. The common compressed stream and expected LCD image are included beside the profiles.

```sh
python3 tools/build_qr_profiles.py
python3 tools/test_qr_records.py
python3 tools/test_qr_pair.py --source build/upstream-fixed \\
  --sender build/release/QEMU_ONLY_promiscuwu.bin \\
  --stock build/release/standalone/stock-images/DM32.01.01.049-03107b6f600e.bin \\
  --ptt --mode qr-code --out build/my-qr-proof
```

For the authorized conducted bench, select the target firmware and unlock the feature on the sender, then use its ordinary serial interface:

```sh
python3 tools/promisc_client.py --source build/upstream-fixed \\
  --port /dev/cu.usbserial-1120 send qr-code \\
  --station 123 --talkgroup 1 --frequency 145525000 \\
  --cc 1 --timeslot 1 --allow-rf
```

The command queues one finite artwork batch. Use `uwu-qr-code` for its voice/data/voice counterpart. If still locked, the sender displays the cancellable address prompt before transmitting.

Use `--mode uwu-qr-code` for the combined choice. `test_qr_matrix.py` runs both choices against all bundled stock images. It verifies every transmitted message, the completion-gated `06 55 77 55 21 55 77 55` CPS response, the decompressed image hash, and all 46,656 artwork pixels in the receiving firmware's actual LCD GRAM. Those matrix rows are simulator results at the modeled modem boundary. The separate [physical `.049` receipt](proofs/qr-art-dm32-049-result.json) records an actual radio-to-radio transfer into the matching recoverable DBG2 derivative: all 4,963 staged bytes match, the decoded image hash matches, the resident completed verified draws, and ordinary CPS returned the completion flag. Receiver observation was read-only. A separate [pristine stock `.049` receipt](proofs/qr-art-pristine-049-result.json) records a normal stock reset, the finite QR batch, and the ordinary CPS completion response. That flag is gated on a completed draw and matching decoded image hash; the exact pixel comparison remains the emulator and DBG2 observation described above. The complete physical receipts are included under `build/release/hardware-proof/qr-art-049/` and `build/release/hardware-proof/qr-art-pristine-049/`. The automated helper `tools/test_qr_hardware.py` reproduces the finite trial and queries CPS last. The conducted test used H power, source ID 7035107, destination 123, CC 1, slot 1, and 145.525 MHz; those are recorded test settings, not universal requirements.

| Receiving stock firmware | QR Code | UwU + QR Code |
|---|---|---|
'''
for v in sorted({r['version'] for r in rows}):
 states=[('PASS' if next(r for r in rows if r['version']==v and r['case']==case)['passed'] else 'Complete wire capture; screen activation not reproduced') for case in ('qr-code','uwu-qr-code')]
 s+=f'| `{v}` | '+ ' | '.join(states)+' |\n'
if any(not r['passed'] for r in rows):s+='\nThe current archive-built emulator captured every expected QR record, but did not complete the draw in the rows marked above. These are incomplete simulator screen proofs, not passes. The separate pristine `.049` hardware completion flag and read-only DBG2 artwork proof establish the physical QR-only baseline. Investigating the modeled receive-admission timing and confirming the combined voice/QR screen result remain follow-up work.\n'
s+=f'\nThe {len(rows)} receipts include stock, sender, emulator and harness hashes, transmitted records, CPU state, LCD hashes, and screenshots. The receipts preserve the observed result without treating a complete transmit capture as proof of a completed draw.\n'
A='<!-- promiscuwu-qr:start -->';B='<!-- promiscuwu-qr:end -->';f=R/'MOAN.md';doc=f.read_text();section=A+'\n'+s+B
if A in doc:h,t=doc.split(A,1);_,t=t.split(B,1);doc=h+section+t
else:doc=doc.replace('## Waveforms and spectrograms',section+'\n\n## Waveforms and spectrograms')
f.write_text(doc)
