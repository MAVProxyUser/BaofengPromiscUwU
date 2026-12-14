#!/usr/bin/env python3
"""Promote a fully verified candidate and its hash-bound QEMU matrices."""
import argparse,hashlib,json,shutil,subprocess,sys
from pathlib import Path
from fetch_stock_images import ROOT,CATALOG
from prepare_upstream import read_lock

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--candidate',type=Path,required=True);p.add_argument('--regression',type=Path,required=True);p.add_argument('--cps-regression',type=Path,required=True);p.add_argument('--qr-regression',type=Path,required=True);p.add_argument('--stock-version');p.add_argument('--accept-qr-wire',action='store_true');a=p.parse_args()
 m=json.loads((a.candidate/'manifest.json').read_text());assert m['source_manifest_sha256']==read_lock()[1]
 for tool,matrix in [('verify_qemu_regression.py',a.regression),('verify_cps_uwu_matrix.py',a.cps_regression)]:subprocess.run([sys.executable,str(ROOT/'tools'/tool),str(matrix/'matrix.json')]+(['--stock-version',a.stock_version] if a.stock_version and tool=='verify_cps_uwu_matrix.py' else []),check=True)
 rows=json.loads((a.regression/'matrix.json').read_text());cps=json.loads((a.cps_regression/'matrix.json').read_text())
 qr=json.loads((a.qr_regression/'matrix.json').read_text());assert len(qr)==(2 if a.stock_version else 32) and (not a.stock_version or all(x['version']==a.stock_version for x in qr)) and all((x['passed'] and x['result']['qr_pixel_mismatches']==0) or (a.accept_qr_wire and a.stock_version=='DM32.01.01.049' and len(x['result'].get('qr_packet_contracts',[]))==10 and all(q['passed'] for q in x['result']['qr_packet_contracts']) and (x['case']=='qr-code' or x['result'].get('post_data_voice'))) for x in qr)
 assert all(x['sender_sha256']==m['qemu_image_sha256'] for x in rows+cps+qr)
 assert all(x['harness_sha256']==hashlib.sha256((ROOT/m['qr_pair_harness']).read_bytes()).hexdigest() for x in qr)
 for rows_,key in [(rows,'pair_harness'),(cps,'cps_pair_harness')]:assert all(x['harness_sha256']==hashlib.sha256((ROOT/m[key]).read_bytes()).hexdigest() for x in rows_)
 release=ROOT/'build/release';proof=release/'qemu-proof';proof.mkdir(parents=True,exist_ok=True)
 for name in ['manifest.json','payload-passwords.json','baofeng-promiscuwu.elf','baofeng-promiscuwu-moan-application.bin','baofeng-promiscuwu-moan-application.zip',m['vendor_image']['file'],'QEMU_ONLY_promiscuwu.bin','build.log','stack.log','rebuild.log']:shutil.copy2(a.candidate/name,release/name)
 assert (a.candidate/m['vendor_image']['file']).read_bytes()[256:]==(a.candidate/'sender-codec.bin').read_bytes()
 shutil.copy2(a.candidate/'sender-codec.bin',release/'baofeng-promiscuwu-moan-codec.bin')
 if a.stock_version:
  m['release_scope']={'stock_version':a.stock_version,'stock_sha256':next(x['sha256'] for x in json.loads(CATALOG.read_text())['images'] if x['version']==a.stock_version)}
  m['release_scope']['qr_emulator_incomplete']=[{'case':x['case'],'pixel_mismatches':x['result']['qr_pixel_mismatches'],'cps_reply_hex':x['result'].get('cps_reply_hex')} for x in qr if not x['passed']]
  (release/'manifest.json').write_text(json.dumps(m,indent=2)+'\n')
 for source,name in [(a.regression,'release-regression'),(a.cps_regression,'cps-regression'),(a.qr_regression,'qr-regression')]:shutil.copytree(source,proof/name,dirs_exist_ok=True)
 catalog=json.loads(CATALOG.read_text())['images']
 for mode,tool in [('moan','document_stock_matrix.py'),('groan','document_groan_matrix.py')]:
  flat=a.candidate/('curated-'+mode);flat.mkdir(exist_ok=True);out=[]
  for stock in catalog:
   row=next(x for x in rows if x['stock_sha256']==stock['sha256'] and x['case']==mode);assert row['passed'];stem=Path(stock['file']).stem
   shutil.copytree(a.regression/stem/mode,flat/stem,dirs_exist_ok=True);out.append({'file':stock['file'],'sha256':stock['sha256'],'result':row['result']})
  (flat/'matrix.json').write_text(json.dumps(out,indent=2)+'\n');subprocess.run([sys.executable,str(ROOT/'tools'/tool),'--matrix',str(flat)],check=True)
 subprocess.run([sys.executable,str(ROOT/'tools/document_release_regression.py'),'--matrix',str(a.regression/'matrix.json')],check=True)
 subprocess.run([sys.executable,str(ROOT/'tools/document_cps_uwu.py'),'--matrix',str(a.cps_regression)]+(['--stock-version',a.stock_version] if a.stock_version else []),check=True)
 print('Promoted',m['version'])
if __name__=='__main__':main()
