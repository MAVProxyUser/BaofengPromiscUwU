#!/usr/bin/env python3
"""Wrap a stock DM32 vendor/application image for QEMU; preserve RX code."""
import argparse,hashlib,json
from pathlib import Path
from firmware_scan_core import image
ROOT=Path(__file__).resolve().parents[1]
def prepare(stock,out):
 im=image(stock);original=im;root=ROOT/'build/release/standalone';ref=image(root/'fixtures/DM32.01.01.049.bin');completion=None
 required=im['startup']['iram_flash']+im['startup']['iram_end']-im['startup']['iram_start']
 if im['base']+len(im['body'])<required:
  # The published .048 analysis image is a documented truncated stock read.
  # Its matching complete stock dump supplies only the absent suffix.
  if im['sha256']!='c7c46f9f131f062eec29ec8dec12169cae80f2bfb87a1b6f1dfa28debda11c84':
   raise ValueError('stock image is truncated before the end of its IRAM load image')
  full=image(root/'fixtures/DM32.00.01.048-full-stock.bin')
  if full['sha256']!='9b08ce6d8d0b63617d9c1f9548d93ea6008a9ebce5cd36089752f74a62a09716' or full['body'][:len(im['body'])]!=im['body']:
   raise ValueError('complete .048 stock image does not match the supplied prefix')
  completion={'source':'fixtures/DM32.00.01.048-full-stock.bin','sha256':full['sha256'],'matching_prefix_bytes':len(im['body'])}
  im=full
 boot=(root/'fixtures/QEMU_ONLY_stock-049.bin').read_bytes()[:0xc000]
 app=im['body'][0x300c000-im['base']:];raw=bytearray(boot+app+b'\xff'*(0x100000-0xc000-len(app)))
 if len(raw)!=0x100000:raise ValueError('application does not fit')
 off=0xc67e6-0xc000;sig=ref['body'][off-10:off+14];hits=[];at=0
 while True:
  x=raw.find(sig,at)
  if x<0:break
  hits.append(x+10);at=x+1
 changes=[]
 if len(hits)==1:
  x=hits[0];assert raw[x:x+4]==bytes.fromhex('20e90400');raw[x:x+4]=bytes.fromhex('036c036c');changes.append({'offset':hex(x),'before':'20e90400','after':'036c036c','reason':'emulator hardware authentication compatibility'})
 elif hits:raise ValueError('ambiguous auth context')
 else:
  # The older HR-vocoder branch has a different ALPU retry implementation.
  # Match its complete third-call/store/test sequence, then return the
  # missing chip's successful status through the existing firmware logic.
  hr=bytes.fromhex('00e04600c36c8f6c6d1040a36c106083cc7403e93000')
  x=raw.find(hr)
  if x>=0:
   if raw.find(hr,x+1)>=0:raise ValueError('ambiguous HR ALPU context')
   x+=4;assert raw[x:x+2]==bytes.fromhex('c36c');raw[x:x+2]=bytes.fromhex('0033')
   changes.append({'offset':hex(x),'before':'c36c','after':'0033','reason':'HR ALPU third retry: modeled successful chip status'})
 out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes(raw)
 h=original['sha256'];profiles=list((root/'profiles').glob('*-'+h[:12]+'.json'))
 if len(profiles)!=1:
  from scan_stock_firmware import scan
  profile=scan(stock,json.loads((root/'signatures.json').read_text()))
 else:profile=json.loads(profiles[0].read_text())
 if profile['sha256']!=h:raise ValueError('profile hash mismatch')
 receipt={'stock_sha256':h,'stock_version':original['version'],'emulator_sha256':hashlib.sha256(raw).hexdigest(),'compatibility_changes':changes,'profile':profile}
 if completion:receipt['stock_completion']=completion
 out.with_suffix('.json').write_text(json.dumps(receipt,indent=2)+'\n');return receipt
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--stock',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
 if not a.out.name.startswith('QEMU_ONLY_'):p.error('output name must start QEMU_ONLY_')
 print(json.dumps({k:v for k,v in prepare(a.stock,a.out).items() if k!='profile'},indent=2))
