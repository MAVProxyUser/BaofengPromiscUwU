#!/usr/bin/env python3
"""C-SKY stock-image normalization, disassembly and relocation-aware matching."""
import collections,hashlib,json,os,re,struct,subprocess,tempfile
from pathlib import Path
START=bytes.fromhex('2c1101c02064ec119f6fec1107c02164')
LINE=re.compile(r'^\s*([0-9a-f]+):\s+([0-9a-f]{4}(?:[0-9a-f]{4})?)\s+([^\s]+)\s*(.*?)\s*$')
BRANCH={'bsr','br','bt','bf','bez','bnez','bhsz','bhz','blsz','blz','jmpi','jsri','jbsr','jbr','jbt','jbf'}
def sha(b):return hashlib.sha256(b).hexdigest()
def image(path):
 raw=Path(path).read_bytes()
 if raw.startswith(b'BFUV32-V2'):base=0x300c000;body=raw[256:];kind='vendor-update'
 elif raw[0xc000:0xc010]==START:base=0x3000000;body=raw;kind='raw-program-flash'
 elif raw[:16]==START:base=0x300c000;body=raw;kind='raw-application'
 else:raise ValueError('Unrecognized C-SKY DM32 stock image layout')
 start=0x300c000-base
 if body[start:start+16]!=START:raise ValueError('Stock startup signature differs')
 values=struct.unpack_from('<8I',body,start+0xc4);ss,se,sf,rs,re_,rf,bs,be=values
 if not(ss==0x18000800 and ss<se<=0x18008000 and rs==0x10000 and rs<re_<=bs<be<=0x58000 and base<=sf<base+len(body) and base<=rf<base+len(body)):raise ValueError('Unrecognized startup copy/zero table')
 versions=list(dict.fromkeys(x.decode() for x in re.findall(rb'(?:DM32|UV32)\.[0-9A-Z.]{7,24}',body)))
 return {'path':str(path),'sha256':sha(raw),'format':kind,'version':versions[-1] if versions else 'unknown','all_version_strings':versions,'base':base,'body':body,'startup':{'sram_start':ss,'sram_end':se,'sram_flash':sf,'iram_start':rs,'iram_end':re_,'iram_flash':rf,'bss_start':bs,'bss_end':be},'raw_length':len(raw)}
def at(im,addr,n):
 s=im['startup'];a=addr
 if s['iram_start']<=a<s['iram_end']:a=s['iram_flash']+a-s['iram_start']
 elif s['sram_start']<=a<s['sram_end']:a=s['sram_flash']+a-s['sram_start']
 off=a-im['base'];return im['body'][off:off+n] if off>=0 else b''
def toolchain(root):
 tc=Path(os.environ.get('CSKY_BINUTILS',str(root/'dependencies/binutils-build')))
 prefix=os.environ.get('CSKY_CROSS',str(root/'build/toolchain/bin/csky-elf-'))
 if Path(prefix+'as').is_file() and Path(prefix+'objdump').is_file():return Path(prefix+'as'),Path(prefix+'objdump')
 a=tc/'gas/as-new';d=tc/'binutils/objdump'
 if not a.is_file() or not d.is_file():raise RuntimeError('C-SKY binutils missing; run demo.py setup binutils or set CSKY_BINUTILS')
 return a,d
def normalize(mn,op):
 op=op.split('//')[0].strip()
 if mn=='lrw':return 'lrw '+op.split(',')[0]
 if mn in BRANCH:return mn+' '+re.sub(r'0x[0-9a-f]+','@',op)
 return mn+' '+op

def disassemble(im,root,cache=None):
 if cache:
  c=Path(cache)/(im['sha256']+'.json')
  if c.is_file():return json.loads(c.read_text())
 a,d=toolchain(root);s=im['startup'];body=im['body'];segs=[(0x300c000,body[0x300c000-im['base']:s['iram_flash']-im['base']]),(s['iram_start'],at(im,s['iram_start'],s['iram_end']-s['iram_start']))];result=[]
 with tempfile.TemporaryDirectory(prefix='dm32-disasm-') as tmp:
  p=Path(tmp)
  for base,data in segs:
   (p/'input.bin').write_bytes(data);(p/'input.S').write_text('.text\n.incbin "'+str(p/'input.bin')+'"\n');subprocess.run([str(a),'-mcpu=ck803','-EL',str(p/'input.S'),'-o',str(p/'input.o')],check=True,capture_output=True)
   out=subprocess.run([str(d),'-d','--adjust-vma='+hex(base),str(p/'input.o')],check=True,capture_output=True,text=True).stdout
   for line in out.splitlines():
    m=LINE.match(line)
    if not m:continue
    addr=int(m[1],16);mn=m[3];op=m[4];value=None;slot=None
    if mn=='lrw':
     v=re.search(r', (0x[0-9a-f]+)',op);q=re.search(r'// (0x[0-9a-f]+)',op)
     if v:value=int(v[1],16)
     if q:slot=int(q[1],16)
    result.append({'a':addr,'n':len(m[2])//2,'m':mn,'o':op.split('//')[0].strip(),'t':normalize(mn,op),'v':value,'slot':slot})
 result.sort(key=lambda x:x['a'])
 if cache:c.parent.mkdir(parents=True,exist_ok=True);c.write_text(json.dumps(result,separators=(',',':')))
 return result
class Matcher:
 def __init__(self,ins):
  self.ins=ins;self.tokens=[x['t'] for x in ins];self.positions=collections.defaultdict(list)
  for i,t in enumerate(self.tokens):self.positions[t].append(i)
 def matches(self,pattern,anchor):
  at=min(range(len(pattern)),key=lambda j:len(self.positions.get(pattern[j],[])));out=[]
  for i in self.positions.get(pattern[at],[]):
   start=i-at
   if start>=0 and self.tokens[start:start+len(pattern)]==pattern:
    seq=self.ins[start:start+len(pattern)]
    if all(x['a']+x['n']==y['a'] for x,y in zip(seq,seq[1:])):out.append(start+anchor)
  return out

def windows(ins,index):
 # Several independent contexts tolerate compiler changes away from the anchor.
 out=[]
 for before,after in [(0,24),(8,16),(16,8),(0,12),(6,6),(10,2)]:
  a=index-before;b=index+after
  if a<0 or b>len(ins):continue
  seq=ins[a:b]
  if any(x['a']+x['n']!=y['a'] for x,y in zip(seq,seq[1:])):continue
  if sum(x['m'] not in BRANCH|{'lrw','.long:','bkpt'} for x in seq)<6:continue
  out.append({'tokens':[x['t'] for x in seq],'anchor':before})
 return out
