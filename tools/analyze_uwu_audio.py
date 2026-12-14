#!/usr/bin/env python3
"""Verify five UwU clips in the physical target's passive decoder recording."""
import argparse, hashlib, json, wave
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]

def read_wav(path):
    with wave.open(str(path), 'rb') as w:
        assert w.getnchannels() == 1 and w.getsampwidth() == 2
        return np.frombuffer(w.readframes(w.getnframes()), '<i2').astype(float), w.getframerate()

def envelope(samples, width):
    return np.sqrt(np.mean(np.pad(samples, (0, (-len(samples)) % width)).reshape(-1, width)**2, axis=1))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('trial',type=Path)
    p.add_argument('--reference',type=Path,default=ROOT/'build/release/waveforms/uwu-original-clip.wav')
    a=p.parse_args(); receipt=a.trial/'result.json'; d=json.loads(receipt.read_text())
    wav=a.trial/d['receiver_pcm']['file']; y,rate=read_wav(wav); x,sr=read_wav(a.reference)
    assert sr%rate==0 and rate%100==0
    factor=sr//rate; x=x[:len(x)//factor*factor].reshape(-1,factor).mean(axis=1)
    ey=envelope(y,rate//100); ex=envelope(x,rate//100); ex-=ex.mean()
    ones=np.ones(len(ex)); denominator=np.sqrt(np.maximum(1,np.correlate(ey*ey,ones,'valid')-np.correlate(ey,ones,'valid')**2/len(ex)))*np.linalg.norm(ex)
    scores=np.correlate(ey,ex,'valid')/denominator
    candidates=[i for i in range(1,len(scores)-1) if scores[i]>=.75 and scores[i]>=scores[i-1] and scores[i]>=scores[i+1]]
    chosen=[]
    for i in sorted(candidates,key=lambda j:float(scores[j]),reverse=True):
        if all(abs(i-j)>=80 for j in chosen):chosen.append(i)
    matches=[{'start_seconds':i/100,'envelope_correlation':float(scores[i])} for i in sorted(chosen)]
    lc=bytes.fromhex(d['after']['rx_lc']); settings=d['send_settings']; tx=d['sender_tx']; before=d['receiver_reset_info']; after=d['receiver_final_info']
    checks={'five_source_matches':len(matches)==5,'same_boot':before['boot_count']==after['boot_count'],
      'no_new_fault':before['fault_seq']==after['fault_seq'],'scheduler_running':d['after']['tick']>d['before_send']['tick'],
      'group_call':lc[0]&63==0 and int.from_bytes(lc[3:6],'big')==settings[4],
      'expected_source':int.from_bytes(lc[6:9],'big')==d['source_identity']['after'],
      'expected_frequency':d['after']['frequency_hz']==settings[0] and tx['frequencies']==[str(settings[0])],
      'sender_ok':tx['tx_observed'] and tx['dmr']['dmr.tx_error']==['ok'] and tx['dmr']['dmr.target_private']==['0'],
      'capture_not_full':d['receiver_pcm']['metadata'][1]<d['receiver_pcm']['metadata'][2] and d['receiver_pcm']['metadata'][5]==0,
      'no_debugger_memory_writes':d['receiver_memory_writes'] is False}
    proof={'checks':checks,'passed':all(checks.values()),'matches':matches,'seconds':len(y)/rate,
      'rms_pcm16':float(np.sqrt(np.mean(y*y))),'peak_pcm16':float(np.max(np.abs(y))),
      'wav_sha256':hashlib.sha256(wav.read_bytes()).hexdigest(),'reference_sha256':hashlib.sha256(a.reference.read_bytes()).hexdigest(),
      'method':'10 ms RMS envelope; normalized correlation; threshold 0.75; peaks separated by at least 0.8 seconds',
      'physical_boundary':'native sender RF -> target RF modem -> stock AMBE decoder -> passive bounded RAM trace -> read-only DBG2'}
    d['audio_proof']=proof;d['passed']=proof['passed'];d['verdict']='Five UwU clips decoded by physical target' if proof['passed'] else 'Audio proof incomplete'
    receipt.write_text(json.dumps(d,indent=2)+'\n')
    # A reproducible, labelled spectrogram. The WAV is real target PCM, not I/Q.
    size=128;hop=20;frames=np.lib.stride_tricks.sliding_window_view(y,size)[::hop]*np.hanning(size)
    spec=np.abs(np.fft.rfft(frames,axis=1)).T;db=20*np.log10(np.maximum(spec,1));v=np.clip((db-(db.max()-65))/65,0,1)
    colors=np.stack((255*np.clip(v*1.8-.5,0,1),200*v,255*np.clip(1.5*v,0,1)),axis=2).astype('uint8')
    chart=Image.fromarray(colors[::-1]).resize((1000,300));im=Image.new('RGB',(1130,440),'white');im.paste(chart,(90,60));draw=ImageDraw.Draw(im)
    draw.text((90,16),'Physical DM32 .049 receiver: native decoded UwU audio',fill='black');draw.text((10,60),f'{rate//2} Hz',fill='black');draw.text((40,345),'0 Hz',fill='black')
    for sec in range(int(len(y)/rate)+1):
        px=90+round(sec/(len(y)/rate)*1000);draw.line((px,360,px,366),fill='black');draw.text((px-4,370),str(sec),fill='black')
    for n,m in enumerate(matches,1):draw.text((90+round(m['start_seconds']/(len(y)/rate)*1000),395),f"UwU {n}",fill='black')
    im.save(a.trial/'receiver-decoded.png');print(json.dumps(proof,indent=2));return 0 if proof['passed'] else 1

if __name__=='__main__':raise SystemExit(main())
