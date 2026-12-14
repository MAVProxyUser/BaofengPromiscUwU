#!/usr/bin/env python3
from pathlib import Path
import hashlib,subprocess,tarfile,shutil,sys,os
root=Path(__file__).resolve().parent.parent;release=root/'build/release'
subprocess.run([sys.executable,str(root/'tools/verify_release.py')],cwd=root,check=True)
shutil.copy2(root/'MOAN.md',release/'MOAN.md')
shutil.copy2(root/'README.md',release/'README.md')
(release/'tracked-source-changes.patch').write_bytes(subprocess.check_output(['git','diff','--binary'],cwd=root))
paths=[Path(x.decode()) for x in subprocess.check_output(['git','ls-files','--cached','--others','--exclude-standard','-z'],cwd=root).split(b'\0') if x]
paths += [p.relative_to(root) for p in (root/'payloads').rglob('*') if p.is_file()]
paths += [p.relative_to(root) for p in release.rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.suffix!='.pyc']
inventory=Path('build/release/CONTENTS.sha256')
paths=sorted(set(p for p in paths if p!=inventory and (root/p).is_file()))
(root/inventory).write_text(''.join(hashlib.sha256((root/p).read_bytes()).hexdigest()+'  '+p.as_posix()+'\n' for p in paths))
paths.append(inventory)
archive=root.parent/'BaofengPromiscUwU-fixed.tar.gz'
candidate=archive.with_name(archive.name+'.candidate')
with tarfile.open(candidate,'w:gz',compresslevel=6) as t:
 for p in sorted(set(paths)):
  if (root/p).is_file():t.add(root/p,arcname=str(Path('BaofengPromiscUwU')/p),recursive=False)
with tarfile.open(candidate) as t:
 all_names=t.getnames();names=set(all_names)
 assert len(names)==len(all_names),'duplicate archive member'
 for p in ['Installer/index.html','RepoQRCode.png','tools/test_installer.js','tools/build_qr_profiles.py','tools/test_qr_pair.py','tools/test_qr_matrix.py','tools/test_qr_hardware.py','tools/test_qr_records.py','tools/qr_art_codec.py','images/waveforms/qr-code.png','build/release/qemu-proof/qr-regression/matrix.json','AGENT.md','AGENTS.md','SKILL.md','images/waveforms/moan.png','images/waveforms/groan.png','PromiscUwU-Guide.pdf','tools/test_moan_header_first_pair.py','tools/test_cps_uwu_pair.py','tools/test_cps_uwu_hardware.py','tools/cps_uwu_client.py','tools/build_cps_uwu_profiles.py','tools/verify_packet_contract.py','tools/firmware_offsets.py','tools/test_moan_pair.py','tools/run_radio_pair.py','tools/prepare_standalone.py','tools/walk_stock_radios.py','tools/qemu-dm32-complete.patch','tools/qemu-promiscuwu-dmo-sync.patch','tools/qemu-promiscuwu-control-crc.patch','tools/qemu-promiscuwu-sync-optin.patch','tools/build_retry_records.py','tools/test_retry_receiver.py','MOAN.md','build/release/serial-flasher/serial_loader.py','build/release/baofeng-promiscuwu-moan-dm32-049.bin','build/release/QEMU_ONLY_promiscuwu.bin','build/release/standalone/qemu-dm32-source.tar.gz','build/release/qemu-proof/release-regression/matrix.json']:
  assert 'BaofengPromiscUwU/'+p in names,p
with tarfile.open(candidate) as t:
 for line in (root/inventory).read_text().splitlines():
  expected,name=line.split('  ',1);member=t.getmember('BaofengPromiscUwU/'+name);assert member.isfile(),name
  digest=hashlib.sha256()
  with t.extractfile(member) as stream:
   for block in iter(lambda:stream.read(1024*1024),b''):digest.update(block)
  assert digest.hexdigest()==expected,name
digest=hashlib.sha256(candidate.read_bytes()).hexdigest()
os.replace(candidate,archive)
archive.with_name(archive.name+'.sha256').write_text(digest+'  '+archive.name+'\n')
print(archive,archive.stat().st_size,digest)
