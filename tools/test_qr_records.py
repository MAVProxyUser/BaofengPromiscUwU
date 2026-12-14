#!/usr/bin/env python3
"""Compare the compiled sender's artwork reconstruction with every packet plan."""
import subprocess,tempfile,json,hashlib
from pathlib import Path
R=Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as tmp:
 d=Path(tmp);(d/'test.c').write_text('#include <stdint.h>\n#include <string.h>\n#include <stdio.h>\n#define GROAN_PROFILE_COUNT 16\n#include "'+str(R/'overlay/core/radio/qr_records.h')+'"\nint main(void){uint8_t out[830];for(unsigned p=0;p<16;p++)for(unsigned n=0;n<QR_MESSAGE_COUNT;n++){qr_build_message(p,n,out);fwrite(out,1,830,stdout);}return 0;}\n');subprocess.run(['cc','-O2',str(d/'test.c'),'-o',str(d/'test')],check=True);got=subprocess.check_output([str(d/'test')]);expected=b'';count=0
 for folder in sorted((R/'payloads/qr-code').iterdir()):
  if not (folder/'manifest.json').exists():continue
  m=json.loads((folder/'manifest.json').read_text())
  for name in m['messages']:
   b=(folder/name/'dmr-message.bin').read_bytes()+bytes(4);assert len(b)==830;expected+=b;count+=1
 assert got==expected,'sender message reconstruction changed'
 print('PASS:',count,'exact artwork messages;',hashlib.sha256(got).hexdigest())
