#!/usr/bin/env python3
"""Package the current sender against the standard stock .049 release baseline."""
import argparse, hashlib, json, shutil, subprocess, sys
from pathlib import Path

R = Path(__file__).resolve().parents[1]
VERSION = 'DM32.01.01.049'
STEM = VERSION + '-03107b6f600e'
p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--source', type=Path, required=True)
p.add_argument('--candidate', type=Path, required=True)
p.add_argument('--qemu', type=Path, required=True)
p.add_argument('--accept-qr-wire',action='store_true',help='Package the physical .049 QR proof with accurately labeled incomplete emulator screen results')
a = p.parse_args()
a.source, a.candidate, a.qemu = (x.resolve() for x in (a.source, a.candidate, a.qemu))
py = sys.executable
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def run(name, *args):
    print('+', name, flush=True)
    with (a.candidate / ('stock049-' + name + '.log')).open('w') as log:
        subprocess.run([py, str(R/'tools'/name), *map(str,args)], cwd=R,
                       stdout=log, stderr=subprocess.STDOUT, check=True)

manifest=json.loads((a.candidate/'manifest.json').read_text())
regression=a.candidate/'regression'
run('verify_qemu_regression.py', regression/'matrix.json')
rows=json.loads((regression/'matrix.json').read_text())
assert len(rows)==80 and all(x['passed'] and x['sender_sha256']==manifest['qemu_image_sha256'] for x in rows)
menu=a.candidate/'stock049-menu';menu.mkdir(exist_ok=True)
seed=[]
for case in ('moan','groan','uwu-moan','uwu-groan','auto-moan'):
    row=next(x for x in rows if x['version']==VERSION and x['case']==case)
    shutil.copytree(regression/STEM/case,menu/case,dirs_exist_ok=True)
    seed.append({'case':case,'result':row['result']})
run('test_payload_menu.py','--source',a.source,'--sender',a.candidate/'QEMU_ONLY_promiscuwu.bin',
    '--qemu',a.qemu,'--stock',R/'build/release/standalone/stock-images'/(STEM+'.bin'),
    '--out',menu,'--jobs',1,'--port',54000,'--cases','uwu','cps-uwu','cps-uwu-moan','cps-uwu-groan','qr-code','uwu-qr-code',*(['--accept-qr-wire'] if a.accept_qr_wire else []))
new=json.loads((menu/'results.json').read_text())
combined={x['case']:x for x in seed+new}
def accepted(x):
    j=x['result'];return j['passed'] or (a.accept_qr_wire and 'qr-code' in x['case'] and len(j.get('qr_packet_contracts',[]))==10 and all(q['passed'] for q in j['qr_packet_contracts']) and (x['case']=='qr-code' or j.get('post_data_voice')))
assert len(combined)==11 and all(accepted(x) and x['result']['sender_sha256']==manifest['qemu_image_sha256'] and x['result']['qemu_sha256']==sha(a.qemu) for x in combined.values())
(menu/'results.json').write_text(json.dumps(list(combined.values()),indent=2)+'\n')
for family,cases,harness in [('cps',('cps-uwu','cps-uwu-moan','cps-uwu-groan'),'test_cps_uwu_pair.py'),('qr',('qr-code','uwu-qr-code'),'test_qr_pair.py')]:
    dest=a.candidate/('stock049-'+family);dest.mkdir(exist_ok=True);matrix=[]
    for case in cases:
        result=combined[case]['result'];shutil.copytree(menu/case,dest/STEM/case,dirs_exist_ok=True)
        matrix.append({'sender_sha256':manifest['qemu_image_sha256'],'harness_sha256':sha(R/'tools'/harness),'qemu_sha256':sha(a.qemu),'stock_sha256':result['stock_receipt']['stock_sha256'],'case':case,'version':VERSION,'returncode':0 if result['passed'] else 1,'passed':bool(result['passed']),'result':result})
    (dest/'matrix.json').write_text(json.dumps(matrix,indent=2)+'\n')
# The existing verified tarball retains the prior release. Remove stale generated
# captures so the new scope cannot accidentally ship them as current evidence.
for name in ('cps-regression','qr-regression','cps-stock-matrix','cps-groan-stock-matrix','cps-moan-stock-matrix','menu-modes'):
    shutil.rmtree(R/'build/release/qemu-proof'/name,ignore_errors=True)
run('curate_release_proofs.py','--candidate',a.candidate,'--regression',regression,
    '--cps-regression',a.candidate/'stock049-cps','--qr-regression',a.candidate/'stock049-qr','--stock-version',VERSION,*(['--accept-qr-wire'] if a.accept_qr_wire else []))
proof=R/'build/release/qemu-proof'
shutil.copytree(regression/STEM/'groan',proof/'standalone-extracted',dirs_exist_ok=True)
receipt=json.loads((proof/'standalone-build.json').read_text())
receipt.update(qemu_sha256=sha(a.qemu),pair_result='build/release/qemu-proof/standalone-extracted/result.json',stock_version=VERSION,pair_passed=True)
(proof/'standalone-build.json').write_text(json.dumps(receipt,indent=2)+'\n')
for directory in (R/'build/release/waveforms',R/'build/release/packet-analysis',R/'images/waveforms'):
    shutil.rmtree(directory,ignore_errors=True)
run('publish_payload_media.py','--source',a.source,'--menu-results',menu,
    '--led-matrix',a.candidate/'curated-groan','--cps-matrix',proof/'cps-stock-matrix','--stock-version',VERSION)
run('export_packet_details.py','--stock-version',VERSION)
run('document_release_details.py')
run('document_qr.py','--matrix',a.candidate/'stock049-qr','--stock-version',VERSION)
for source,name in [('review-send.png','sender-qr-send-settings.png'),('password-entry.png','sender-qr-unlock.png')]:
    if (menu/'qr-code'/source).exists():shutil.copy2(menu/'qr-code'/source,R/'images'/name)
run('render_operator_guide.py',R/'MOAN.md',R/'PromiscUwU-Guide.pdf')
shutil.copy2(R/'PromiscUwU-Guide.pdf',R/'build/release/PromiscUwU-Guide.pdf')
run('verify_markdown_links.py')
run('verify_document_media.py')
print('Stock .049 release promoted; inspect the PDF and run tools/package_release.py.',flush=True)
