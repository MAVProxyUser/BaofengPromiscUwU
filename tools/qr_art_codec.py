"""Small deterministic LZSS stream used by the stock QR artwork resident."""
from collections import defaultdict,deque

def compress(raw):
 index=defaultdict(deque);out=bytearray();p=0
 while p<len(raw):
  control=len(out);out.append(0)
  for bit in range(8):
   if p>=len(raw):break
   key=raw[p:p+3];candidates=index[key]
   while candidates and p-candidates[0]>4095:candidates.popleft()
   best=0;offset=0
   for old in reversed(candidates):
    n=0
    while n<18 and p+n<len(raw) and raw[old+n]==raw[p+n]:n+=1
    if n>best:best=n;offset=p-old
    if best==18:break
   if best>=3:
    out[control]|=1<<bit;token=(offset<<4)|(best-3);out+=token.to_bytes(2,'little');n=best
   else:out.append(raw[p]);n=1
   for j in range(n):index[raw[p+j:p+j+3]].append(p+j)
   p+=n
 return bytes(out)

def decompress(data,length):
 out=bytearray();p=0
 while len(out)<length:
  control=data[p];p+=1
  for bit in range(8):
   if len(out)>=length:break
   if control>>bit&1:
    token=int.from_bytes(data[p:p+2],'little');p+=2;off=token>>4
    if not off or off>len(out):raise ValueError('invalid LZSS offset')
    for _ in range((token&15)+3):out.append(out[-off])
   else:out.append(data[p]);p+=1
 if len(out)!=length or p!=len(data):raise ValueError('LZSS length mismatch')
 return bytes(out)
