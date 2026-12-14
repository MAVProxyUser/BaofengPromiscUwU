#!/usr/bin/env python3
"""Convert a selected channel in captured signed-int8 IQ to 48 kHz FM discriminator WAV."""
import argparse,json,math
from pathlib import Path
import numpy as np
from scipy import signal
from scipy.io import wavfile

def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('capture',type=Path);ap.add_argument('--live',action='store_true');ap.add_argument('--target',type=int,choices=[144125000,145525000]);ap.add_argument('--start',type=float,required=True);ap.add_argument('--end',type=float,required=True);ap.add_argument('--out',type=Path,required=True);a=ap.parse_args();a.out.mkdir(parents=True,exist_ok=False)
 meta=json.loads((a.capture/'result.json').read_text()) if (a.capture/'result.json').exists() else {'sample_rate':8000000,'center_hz':144825000,'target_hz':a.target,'capture_sha256':None};assert a.live or meta['capture_sha256'];fs=meta['sample_rate'];meta['target_hz']=a.target or meta['target_hz'];assert fs==8000000
 raw=np.memmap(a.capture/'rx.cs8',dtype=np.int8,mode='r');offset=meta['target_hz']-meta['center_hz'];first=int(a.start*fs)//125*125;last=min(len(raw)//2,int(a.end*fs)//125*125);assert last>first
 chunks=[];pad=5000
 for start in range(first,last,fs):
  stop=min(last,start+fs);lo=max(0,start-pad);lo-=lo%125;hi=min(len(raw)//2,stop+pad);hi-=hi%125
  v=np.asarray(raw[2*lo:2*hi],dtype=np.float32).reshape(-1,2);x=(v[:,0]+1j*v[:,1])/128
  # Keep mixer phase continuous across independently filtered chunks.
  phase=np.remainder(np.arange(lo,hi,dtype=np.float64)*offset/fs,1)
  x*=np.exp(-2j*np.pi*phase).astype(np.complex64)
  z=signal.resample_poly(x,1,125,window=('kaiser',8.6))
  chunks.append(z[(start-lo)//125:(stop-lo)//125])
 z=np.concatenate(chunks);z=signal.sosfiltfilt(signal.butter(6,8500,fs=64000,output='sos'),z)
 hz=np.angle(z[1:]*z[:-1].conj())*64000/(2*np.pi);power=abs(z[:-1])**2
 active=power>max(float(np.percentile(power,85))*.08,1e-12)
 vals=hz[active];low,high=np.percentile(vals,[1,99]);cfo=float(np.mean(vals[(vals>=low)&(vals<=high)]))
 hz-=cfo;pcm=signal.resample_poly(hz,3,4,window=('kaiser',8.6));discriminator=np.clip(np.rint(pcm*5),-32768,32767).astype('<i2');wavfile.write(a.out/'discriminator.wav',48000,discriminator)
 audio=signal.sosfiltfilt(signal.butter(5,[250,3200],btype='bandpass',fs=48000,output='sos'),pcm)
 scale=20000/max(float(np.percentile(abs(audio),99.9)),1);wavfile.write(a.out/'fm-listen.wav',48000,np.clip(np.rint(audio*scale),-32768,32767).astype('<i2'))
 report={'source_capture':str(a.capture.resolve()),'source_sha256':meta['capture_sha256'],'source_interval_seconds':[first/fs,last/fs],'channel_hz':meta['target_hz'],'intermediate_sample_rate':64000,'output_sample_rate':48000,'estimated_carrier_offset_hz':cfo,'discriminator_scale_pcm_per_hz':5,'active_deviation_percentiles_hz':np.percentile(hz[active],[1,10,25,50,75,90,99]).tolist(),'note':'discriminator.wav has no speech de-emphasis; fm-listen.wav is an analog-listening aid, not a DMR voice decode.'}
 (a.out/'result.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
if __name__=='__main__':main()
