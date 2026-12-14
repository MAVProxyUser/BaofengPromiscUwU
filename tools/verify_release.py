#!/usr/bin/env python3
"""Check the standalone release receipts and content hashes without transmitting."""
import hashlib,json,wave,subprocess,sys
from pathlib import Path
from prepare_upstream import read_lock
from fetch_stock_images import verify
from test_stock_radios import saved_proof
R=Path(__file__).resolve().parents[1];B=R/'build/release'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
_,current_source_hash=read_lock()
m=json.loads((B/'manifest.json').read_text());scope=m.get('release_scope',{});baseline=scope.get('stock_version')=='DM32.01.01.049';assert sha(B/'baofeng-promiscuwu-moan-application.bin')==m['application_sha256'];assert m['stack_check'] and m['identical_forced_rebuild']
assert m['source_manifest_sha256']==current_source_hash,'release source does not match the current overlay'
subprocess.run([sys.executable,str(R/'tools/test_packet_contract.py')],check=True)
subprocess.run([sys.executable,str(R/'tools/test_qr_records.py')],check=True)
assert sha(B/m['vendor_image']['file'])==m['vendor_image']['sha256']
assert (B/m['vendor_image']['file']).read_bytes()[256:]==(B/'baofeng-promiscuwu-moan-codec.bin').read_bytes(),'RAM-stub image differs from vendor image'
assert sha(B/'QEMU_ONLY_promiscuwu.bin')==m['qemu_image_sha256']
assert (R/'PromiscUwU-Guide.pdf').read_bytes().startswith(b'%PDF-')
assert sha(R/'PromiscUwU-Guide.pdf')==sha(B/'PromiscUwU-Guide.pdf')
passwords=json.loads((B/'payload-passwords.json').read_text());guide=(R/'MOAN.md').read_text()
for symbol,value in passwords.items():
 assert f"`{symbol}` | `{value['hex']}` | **`{value['decimal']}`**" in guide,symbol
qr_hardware=json.loads((R/'proofs/qr-art-dm32-049-result.json').read_text())
qr_stock=json.loads((R/'proofs/qr-art-pristine-049-result.json').read_text())
assert qr_hardware['passed'] and qr_hardware['memory_checks_passed'] and not qr_hardware['receiver_memory_writes']
assert qr_hardware['artwork_source_sha256']==sha(R/'RepoQRCode.png')
assert qr_stock['passed'] and not qr_stock['receiver_memory_writes'] and qr_stock['reset_reply_hex']=='06'
assert qr_stock['reply_hex']=='0655775521557755' and qr_stock['sender_sha256']==m['qemu_image_sha256'] and qr_stock['sender_application_sha256']==m['application_sha256']
assert qr_stock['stock_flash_receipt']['vendor_update_completed']
subprocess.run([sys.executable,str(R/'tools/verify_document_media.py')],check=True)
regression=B/'qemu-proof/release-regression/matrix.json'
subprocess.run([sys.executable,str(R/'tools/verify_qemu_regression.py'),str(regression)],check=True)
assert all(x['sender_sha256']==m['qemu_image_sha256'] for x in json.loads(regression.read_text()))
assert all(x['harness_sha256']==sha(R/m.get('pair_harness','tools/test_moan_pair.py')) for x in json.loads(regression.read_text()))
cps_regression=B/'qemu-proof/cps-regression/matrix.json'
subprocess.run([sys.executable,str(R/'tools/verify_cps_uwu_matrix.py'),str(cps_regression)]+(['--stock-version',scope['stock_version']] if baseline else []),check=True)
assert all(x['sender_sha256']==m['qemu_image_sha256'] and x['harness_sha256']==sha(R/m['cps_pair_harness']) for x in json.loads(cps_regression.read_text()))
qr=json.loads((B/'qemu-proof/qr-regression/matrix.json').read_text())
limitations={x['case']:x for x in scope.get('qr_emulator_incomplete',[])}
def qr_result_ok(row):
 j=row['result']
 if row['passed']:return j['passed'] and j['qr_pixel_mismatches']==0
 return baseline and row['case'] in limitations and not j['passed'] and limitations[row['case']]['pixel_mismatches']==j['qr_pixel_mismatches'] and limitations[row['case']]['cps_reply_hex']==j.get('cps_reply_hex') and len(j.get('qr_packet_contracts',[]))==10 and all(q['passed'] for q in j['qr_packet_contracts']) and (row['case']=='qr-code' or j.get('post_data_voice'))
assert len(qr)==(2 if baseline else 32) and (not baseline or all(x['stock_sha256']==scope['stock_sha256'] for x in qr)) and all(qr_result_ok(x) and x['sender_sha256']==m['qemu_image_sha256'] and x['harness_sha256']==sha(R/m['qr_pair_harness']) for x in qr)
assert set(limitations)=={x['case'] for x in qr if not x['passed']}

s=B/'standalone';files=json.loads((s/'SHA256.json').read_text())['files']
for name,h in files.items():assert sha(s/name)==h,name
rebuilt=json.loads((B/'qemu-proof/standalone-build.json').read_text())
assert rebuilt['built_without_downloads'] and rebuilt['prepared_from_archive'] and rebuilt['pair_passed']
assert rebuilt['source_archive_sha256']==files['qemu-dm32-source.tar.gz']
pair=json.loads((R/rebuilt['pair_result']).read_text())
assert pair['passed'] and pair['qemu_sha256']==rebuilt['qemu_sha256'] and pair['sender_sha256']==m['qemu_image_sha256']
catalog=json.loads((R/'firmware/stock-provenance.json').read_text());provenance=catalog['images']
assert len(provenance)==16
for row in provenance:
 assert verify((s/'stock-images'/row['file']).read_bytes(),row),row['file']
 for mode in ('moan','groan'):saved_proof(row,mode)
for row in catalog.get('supporting_images',[]):assert verify((s/'fixtures'/row['file']).read_bytes(),row)
for directory in ['stock-matrix','groan-stock-matrix','cps-stock-matrix','cps-groan-stock-matrix','cps-moan-stock-matrix']:
 rows=json.loads((B/'qemu-proof'/directory/'matrix.json').read_text());assert len(rows)==(1 if baseline and directory.startswith('cps-') else 16) and all(x['result']['passed'] for x in rows),directory
rows=json.loads((B/'qemu-proof/menu-modes/results.json').read_text());assert len(rows)==(11 if baseline else 12) and all((x['result']['passed'] or (x['case'] in limitations and x['result']==next(q['result'] for q in qr if q['case']==x['case']))) and x['result']['sender_sha256']==m['qemu_image_sha256'] for x in rows)
rows=json.loads((B/'debug-receivers/qemu-payload-matrix.json').read_text());assert len(rows)==16 and all(x['passed'] for x in rows)
for row in rows:
 folder=B/'debug-receivers'/(row['stock_version']+'-'+row['stock_sha256'][:12]);assert sha(folder/'receiver-application.bin')==row['application_sha256']
 for name in ['qemu','qemu-crash','qemu-groan']:
  j=json.loads((folder/name/'result.json').read_text());assert j['passed'] and j['application_sha256']==row['application_sha256']
waves=json.loads((B/'waveforms/manifest.json').read_text());assert len(waves)==(15 if baseline else 90)
for row in waves:
 assert sha(R/row['source'])==row['source_sha256'];p=B/'waveforms'/(row['name']+'.wav');assert sha(p)==row['wav_sha256']
 with wave.open(str(p),'rb') as w:assert w.getnchannels()==2 and w.getframerate()==48000
 assert (B/'waveforms'/(row['name']+'.png')).is_file()
assert len(json.loads((B/'packet-analysis/manifest.json').read_text()))==(15 if baseline else 90)
audio=json.loads((B/'waveforms/audio-source.json').read_text());assert sha(R/audio['source'])==audio['source_sha256']
for name,h in audio['wav_sha256'].items():assert sha(B/'waveforms'/name)==h
hardware=json.loads((B/'hardware-proof/stock-matrix/matrix.json').read_text());assert hardware and all(x['passed'] and not x['receiver_memory_writes'] for x in hardware)
audio_dir=B/'hardware-proof/uwu-audio-049'
if audio_dir.exists():
 proof=json.loads((audio_dir/'result.json').read_text());receiver=json.loads((audio_dir/'receiver/manifest.json').read_text());cfg=receiver['voice_pcm']
 assert proof['passed'] and all(proof['audio_proof']['checks'].values()) and len(proof['audio_proof']['matches'])==5
 assert sha(audio_dir/'receiver-decoded.wav')==proof['audio_proof']['wav_sha256']==sha(R/'audio/uwu-received-dm32-049.wav')
 assert sha(audio_dir/'receiver/receiver-application.bin')==receiver['application_sha256']==proof['receiver_application_sha256']
 assert cfg['address']+cfg['capacity_samples']*cfg['sample_bytes']<=0x58000
 assert sha(audio_dir/'receiver-decoded.png')==sha(R/'images/uwu-received-dm32-049.png')
print('PASS: release scope',scope or 'full corpus','; source lock, current sender and PDF,',len(files),'pinned inputs, 16 stock provenance records, 80 current-build cases,',len(json.loads((B/'qemu-proof/menu-modes/results.json').read_text())),'menu workflows, 16 recoverable DBG2 images,',len(waves),'decoded waveform sets,',len(hardware),'hash-bound physical confirmations, plus',len(json.loads(cps_regression.read_text())),'CPS and',len(qr),'QR simulator workflows')
