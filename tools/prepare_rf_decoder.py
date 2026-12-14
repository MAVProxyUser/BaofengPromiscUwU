#!/usr/bin/env python3
"""Build the pinned RF decoder from source carried in the standalone release."""
import hashlib,json,subprocess,tarfile
from pathlib import Path
r=Path(__file__).resolve().parents[1];s=r/'build/release/standalone';out=r/'build/rf-decoder';out.mkdir(parents=True,exist_ok=True);m=json.loads((s/'SHA256.json').read_text())['files']
for name in ('dsd-fme-source','mbelib-source','hackrf-host-source'):
 p=s/(name+'.tar.gz');assert hashlib.sha256(p.read_bytes()).hexdigest()==m[p.name]
 if not (out/name).exists():
  with tarfile.open(p) as t:t.extractall(out,filter='data')
subprocess.run(['docker','build','--build-context','mbelib='+str(out/'mbelib-source'),'-f',str(r/'tools/DSD.Dockerfile'),'-t','baofeng-dsd-fme:cb579258',str(out/'dsd-fme-source')],check=True)
print('Decoder ready; HackRF host source is at',out/'hackrf-host-source')
