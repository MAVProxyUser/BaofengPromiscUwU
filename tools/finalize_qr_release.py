#!/usr/bin/env python3
"""Revalidate and assemble a QR-artwork release using local, pinned inputs only."""
import argparse,hashlib,json,shutil,subprocess,sys
from pathlib import Path
R=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',type=Path,required=True);p.add_argument('--candidate',type=Path,required=True);p.add_argument('--qemu',type=Path,required=True);p.add_argument('--standalone-qemu',type=Path,default=R/'build/release-audit-extracted/BaofengPromiscUwU/build/emulator/qemu/build/qemu-system-cskyv2');p.add_argument('--jobs',type=int,default=2);a=p.parse_args();a.source=a.source.resolve();a.candidate=a.candidate.resolve();a.qemu=a.qemu.resolve();py=sys.executable
assert 1<=a.jobs<=2,'keep enough CPU for each modeled receiver'
def run(name,*args):
 cmd=[py,str(R/'tools'/name),*map(str,args)];print('+',name,flush=True)
 with (a.candidate/(name+'.log')).open('w') as f:subprocess.run(cmd,cwd=R,stdout=f,stderr=subprocess.STDOUT,check=True)
common=['--source',a.source,'--sender',a.candidate/'QEMU_ONLY_promiscuwu.bin','--qemu',a.qemu]
run('test_qr_records.py')
run('test_release_regression.py',*common,'--out',a.candidate/'regression','--jobs',a.jobs,'--port',44000,'--retry-incomplete')
run('test_cps_uwu_matrix.py',*common,'--out',a.candidate/'cps-regression','--jobs',a.jobs,'--port',46000,'--retry-incomplete')
run('test_qr_matrix.py',*common,'--out',a.candidate/'qr-regression','--jobs',1,'--port',50000,'--retry-incomplete')
run('test_payload_menu.py',*common,'--stock',R/'build/release/standalone/stock-images/DM32.01.01.049-03107b6f600e.bin','--out',a.candidate/'menu-modes','--jobs',1,'--port',54000)
stock040=next((R/'build/release/standalone/stock-images').glob('DM32.01.01.040-*.bin'))
run('test_moan_header_first_pair.py','--source',a.source,'--sender',a.candidate/'QEMU_ONLY_promiscuwu.bin','--qemu',a.standalone_qemu.resolve(),'--stock',stock040,'--ptt','--no-screenshots','--mode','groan','--out',a.candidate/'standalone-extracted','--port',56000)
run('curate_release_proofs.py','--candidate',a.candidate,'--regression',a.candidate/'regression','--cps-regression',a.candidate/'cps-regression','--qr-regression',a.candidate/'qr-regression')
proof=R/'build/release/qemu-proof';shutil.copytree(a.candidate/'standalone-extracted',proof/'standalone-extracted',dirs_exist_ok=True)
receipt=json.loads((proof/'standalone-build.json').read_text());receipt.update(qemu_sha256=hashlib.sha256(a.standalone_qemu.read_bytes()).hexdigest(),pair_result='build/release/qemu-proof/standalone-extracted/result.json',pair_passed=True);(proof/'standalone-build.json').write_text(json.dumps(receipt,indent=2)+'\n')
run('publish_payload_media.py','--source',a.source,'--menu-results',a.candidate/'menu-modes','--led-matrix',a.candidate/'curated-groan','--cps-matrix',R/'build/release/qemu-proof/cps-stock-matrix')
run('export_packet_details.py')
run('document_release_details.py')
run('document_qr.py','--matrix',a.candidate/'qr-regression')
run('render_operator_guide.py',R/'MOAN.md',R/'PromiscUwU-Guide.pdf')
shutil.copy2(R/'PromiscUwU-Guide.pdf',R/'build/release/PromiscUwU-Guide.pdf')
run('verify_markdown_links.py')
run('verify_document_media.py')
print('Candidate promoted; inspect the rendered PDF, refresh the archive-built-QEMU receipt, then run tools/package_release.py.',flush=True)
