#!/usr/bin/env python3
"""Print the decimal keypad passwords from the exact release ELF symbol table."""
import argparse,json,struct
from pathlib import Path
def symbols(path,wanted):
 b=Path(path).read_bytes()
 if b[:6]!=b'\x7fELF\x01\x01':raise ValueError('expected ELF32 little endian')
 off=struct.unpack_from('<I',b,32)[0];size,n=struct.unpack_from('<HH',b,46);sections=[struct.unpack_from('<10I',b,off+i*size) for i in range(n)];out={}
 for s in sections:
  if s[1]!=2:continue
  strings=sections[s[6]];names=b[strings[4]:strings[4]+strings[5]]
  for x in range(s[4],s[4]+s[5],s[9]):
   name,value=struct.unpack_from('<II',b,x);text=names[name:].split(b'\0',1)[0].decode('ascii','replace')
   if text in wanted:
    if text in out and out[text]!=value:raise ValueError('Ambiguous ELF symbol: '+text)
    out[text]=value
 if set(out)!=set(wanted):raise ValueError('ELF symbols missing: '+str(set(wanted)-set(out)))
 return out
def passwords(path):
 out={k:{'hex':hex(v),'decimal':v} for k,v in symbols(path,('radio_moan_request','radio_groan_request')).items()}
 if len(out)!=2:raise ValueError('payload entry symbols missing')
 return out
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--elf',type=Path,required=True);a=p.parse_args();print(json.dumps(passwords(a.elf),indent=2))
