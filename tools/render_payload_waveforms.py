#!/usr/bin/env python3
"""Reconstruct DMR I/Q WAVs from actual QEMU modem-command captures."""
import argparse,ctypes,hashlib,json,os,re,struct,subprocess,sys,wave
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'lib'))
from dmr_modulation import devs_to_iq_c4fm

def bits(data):return np.unpackbits(np.frombuffer(data,dtype=np.uint8)).tolist()
def packed(b):return np.packbits(np.asarray(b,dtype=np.uint8)).tobytes()
def array(b):return (ctypes.c_uint8*len(b)).from_buffer_copy(b)
def encoder(source,out):
 lib=out/'dmr-waveform-fec.so'
 subprocess.run(['cc','-shared','-fPIC','-O2','-I',str(source/'core'),str(source/'core/dmr/fec/dmrFec.c'),str(source/'core/dmr/call/dmr_lc.c'),'-o',str(lib)],check=True)
 c=ctypes.CDLL(str(lib.resolve()));c.dmrFecEmbEncode.restype=ctypes.c_uint16
 return c

def burst(c,row):
 st=row['send_type'];payload=bytes.fromhex(row['payload']);sync=bits(bytes.fromhex(row['sync']))
 if st&8:
  assert len(payload)==27
  idx=(st>>4)%6;v=bits(payload)
  if idx==0:middle=[1-x for x in sync]
  else:
   emb=c.dmrFecEmbEncode(row['cc'],False,[0,1,3,3,2,0][idx]);lc=(ctypes.c_uint8*16)();c.dmr_emb_lc_encode_bits(array(bytes.fromhex(row['lc'])),lc)
   fragment=bits(bytes(lc)[(idx-1)*4:idx*4]) if idx<=4 else [0]*32
   e=bits(emb.to_bytes(2,'big'));middle=e[:8]+fragment+e[8:]
  return v[:108]+middle+v[108:]
 typ=(st>>4)&15
 assert len(payload)==12,(typ,len(payload))
 b=(ctypes.c_uint8*33)();c.dmrFecBptcEncode(array(payload),b);c.dmrFecSlotTypeEncode(row['cc'],typ,b)
 result=bits(bytes(b));result[108:156]=sync
 recovered=(ctypes.c_uint8*12)();assert c.dmrFecBptcDecode(array(packed(result)),recovered)>=0 and bytes(recovered)==payload
 return result

def render(c,capture,out,name):
 rows=[json.loads(x) for x in capture.read_text().splitlines() if x.strip()]
 assert rows
 fs=48000;start=rows[0]['t_ns'];offsets=[round((x['t_ns']-start)*fs/1e9) for x in rows]
 iq=np.zeros(offsets[-1]+1320+fs//4,dtype=np.complex64)
 mapping=np.array([648.,1944.,-648.,-1944.]);voice=0
 for row,off in zip(rows,offsets):
  b=np.asarray(burst(c,row),dtype=np.uint8).reshape(-1,2);dev=mapping[b[:,0]*2+b[:,1]]
  samples,rate=devs_to_iq_c4fm(dev,sps=10);assert rate==fs
  iq[off:off+len(samples)]=samples*.70;voice+=bool(row['send_type']&8)
 wav=out/(name+'.wav');pcm=np.column_stack((iq.real,iq.imag));pcm=np.rint(pcm*32767).astype('<i2')
 with wave.open(str(wav),'wb') as w:w.setnchannels(2);w.setsampwidth(2);w.setframerate(fs);w.writeframes(pcm.tobytes())
 os.environ.setdefault('MPLCONFIGDIR',str(ROOT/'build/matplotlib-cache'))
 import matplotlib;matplotlib.use('Agg')
 import matplotlib.pyplot as plt
 from scipy.signal import spectrogram
 f,t,z=spectrogram(iq,fs,nperseg=256,noverlap=192,return_onesided=False,mode='psd');order=np.argsort(f);keep=np.abs(f[order])<=7500
 fig,ax=plt.subplots(figsize=(9.6,3.1));fig.patch.set_facecolor('#faf0f7');ax.pcolormesh(t,f[order][keep]/1000,10*np.log10(np.maximum(z[order][keep],1e-12)),vmin=-85,vmax=-35,shading='auto',cmap='magma');ax.set(xlabel='Time (s)',ylabel='Offset (kHz)',title=name.replace('-',' ')+' — reconstructed modem I/Q');fig.tight_layout();fig.savefig(out/(name+'.png'),dpi=160);plt.close(fig)
 try:source_name=str(capture.resolve().relative_to(ROOT))
 except ValueError:source_name=capture.name
 return {'name':name,'source':source_name,'source_sha256':hashlib.sha256(capture.read_bytes()).hexdigest(),'wav_sha256':hashlib.sha256(wav.read_bytes()).hexdigest(),'sample_rate':fs,'channels':'I,Q','seconds':len(iq)/fs,'modem_commands':len(rows),'voice_bursts':voice,'kind':'reconstruction from QEMU modem capture; not an RF recording'}

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--capture',action='append',required=True,help='NAME=sender-bursts.jsonl');a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);c=encoder(a.source,a.out);results=[]
 for item in a.capture:
  name,path=item.split('=',1);r=render(c,Path(path),a.out,name);results.append(r);print(name,r['seconds'],flush=True)
 (a.out/'manifest.json').write_text(json.dumps(results,indent=2)+'\n')
 (a.out/'dmr-waveform-fec.so').unlink()
 pcm=(a.source/'core/dmr/ambe/uwu_pcm.h').read_text().split('= {',1)[1].split('}',1)[0]
 samples=[int(x) for x in re.findall(r'-?\d+',pcm)];assert samples
 for name,repeats in [('uwu-original-clip.wav',1),('uwu-speaker-reference.wav',5)]:
  with wave.open(str(a.out/name),'wb') as w:
   w.setnchannels(1);w.setsampwidth(2);w.setframerate(8000);w.writeframes(struct.pack('<%dh'%len(samples),*samples)*repeats)
 audio={'source':'overlay/core/dmr/ambe/uwu_pcm.h','source_sha256':hashlib.sha256((a.source/'core/dmr/ambe/uwu_pcm.h').read_bytes()).hexdigest(),'sample_rate':8000,'channels':1,'sample_width_bits':16,'samples_per_clip':len(samples),'wav_sha256':{n:hashlib.sha256((a.out/n).read_bytes()).hexdigest() for n in ['uwu-original-clip.wav','uwu-speaker-reference.wav']}}
 (a.out/'audio-source.json').write_text(json.dumps(audio,indent=2)+'\n')
if __name__=='__main__':main()
