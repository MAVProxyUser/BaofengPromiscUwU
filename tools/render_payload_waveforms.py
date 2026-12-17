#!/usr/bin/env python3
"""Reconstruct DMR I/Q WAVs from actual QEMU modem-command captures."""
import argparse,ctypes,hashlib,json,os,re,struct,subprocess,sys,wave
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'lib'))
from dmr_modulation import devs_to_iq_c4fm

def _open_art_image(img_path):
    """Open any PIL-readable image (JPEG/PNG/GIF first-frame) in grayscale."""
    from PIL import Image
    img = Image.open(img_path)
    if hasattr(img, 'n_frames') and img.n_frames > 1:
        img.seek(0)
    return img.convert('L')

def spectrogram_art_iq(img_paths, n_samples, fs, nperseg=1024, noverlap=768, art_amp=0.40, seed=42,
                        fig_px=(1536, 496)):
    """Return a complex64 I/Q signal whose STFT magnitude shows spectrogram art.

    img_paths: one path or a list.
    - 1 image: centered in time; number of frames is chosen so the face appears at its
      natural aspect ratio in the rendered spectrogram (fig_px=(w,h) display pixels).
    - Multiple images: sequential time slots, each using the full ±7500 Hz band and
      aspect-corrected independently — Aphex-Twin-in-time rather than in-frequency.
      Each face appears roughly square when the slot width equals the display height.
    GIF input uses the first frame.  art_amp is the soft-clip ceiling (tanh) so the
    WAV amplitude is bounded even though the ISTFT produces large random peaks.
    """
    from scipy.signal import istft as _istft
    if isinstance(img_paths, (str, Path)):
        img_paths = [img_paths]
    img_paths = list(img_paths)
    n_imgs = len(img_paths)
    hop = nperseg - noverlap
    n_frames = max(1, (n_samples - noverlap) // hop)

    # Displayed ±7500 Hz bin indices in sorted (ascending freq) order
    freqs = np.fft.fftfreq(nperseg, 1.0 / fs)
    order = np.argsort(freqs)
    kept_sorted = np.where(np.abs(freqs[order]) <= 7500)[0]
    n_kept = len(kept_sorted)
    fft_bins = order[kept_sorted]

    # FFT-bin amplitude for PSD = -50 dB at pixel brightness 1.0.
    # Round-trip identity: STFT(ISTFT(spec)) ≈ spec, so
    # Pxx[k,t] = |spec[k,t]|² / (fs × sum(hann²)).  Solving for 1e-5:
    hann_win = np.hanning(nperseg)
    art_amp_spec = np.sqrt(1e-5 * fs * float(np.sum(hann_win ** 2)))

    # Display pixels per time-frame and per freq-bin (for aspect ratio correction)
    px_w, px_h = fig_px
    px_per_frame = px_w / n_frames
    px_per_bin   = px_h / n_kept

    # Sequential time slots: each image gets an equal share of the total frames.
    slot = n_frames // n_imgs
    rng  = np.random.default_rng(seed)
    spec = np.zeros((nperseg, n_frames), dtype=complex)

    for i, path in enumerate(img_paths):
        t_start = i * slot
        t_end   = n_frames if i == n_imgs - 1 else (i + 1) * slot
        n_slot  = t_end - t_start

        img    = _open_art_image(path)
        iw, ih = img.size

        # Number of frames so the face appears at its natural aspect ratio:
        # (n_face × px_per_frame) / (n_kept × px_per_bin) = iw / ih
        n_face = int(n_kept * px_per_bin / px_per_frame * (iw / ih))
        n_face = max(1, min(n_face, n_slot))

        from PIL import Image as _PILImage
        img_rs = img.resize((n_face, n_kept), _PILImage.LANCZOS)
        art    = np.array(img_rs, dtype=float) / 255.0   # [n_kept, n_face]
        # kept_sorted[0] = -7500 Hz (bottom of display); image row 0 = top.
        # Flip so art_f[0] aligns with the bottom-of-display bin.
        art_f  = art[::-1, :].copy()

        # Center the aspect-corrected face within the slot; zero-pad on both sides
        pad    = (n_slot - n_face) // 2
        t0, t1 = t_start + pad, t_start + pad + n_face

        phases  = rng.uniform(0.0, 2.0 * np.pi, (n_kept, n_face))
        s_face  = art_f * art_amp_spec * np.exp(1j * phases)
        s_face[art_f < 0.02] = 0.0
        spec[np.ix_(fft_bins, np.arange(t0, t1))] = s_face

    # Proper ISTFT inversion (preserves per-bin magnitudes on round-trip)
    _, iq_raw = _istft(spec, fs=fs, nperseg=nperseg, noverlap=noverlap,
                       input_onesided=False, window='hann')
    iq_art = np.zeros(n_samples, dtype=complex)
    iq_art[:min(len(iq_raw), n_samples)] = iq_raw[:n_samples]

    # Soft-clip (tanh) to ±art_amp: suppresses rare constructive-phase spikes
    # without affecting typical per-bin amplitudes.
    amp = np.abs(iq_art)
    nz  = amp > 0
    iq_art[nz] *= art_amp * np.tanh(amp[nz] / art_amp) / amp[nz]
    return iq_art.astype(np.complex64)

def bits(data):return np.unpackbits(np.frombuffer(data,dtype=np.uint8)).tolist()
def packed(b):return np.packbits(np.asarray(b,dtype=np.uint8)).tobytes()
def array(b):return (ctypes.c_uint8*len(b)).from_buffer_copy(b)
def encoder(source,out):
 lib=out/'dmr-waveform-fec.so'
 subprocess.run(['cc','-shared','-fPIC','-O2','-I',str(source/'core'),str(source/'core/dmr/fec/dmrFec.c'),str(source/'core/dmr/call/dmr_lc.c'),'-o',str(lib)],check=True)
 c=ctypes.CDLL(str(lib.resolve()));c.dmrFecEmbEncode.restype=ctypes.c_uint16
 return c

class _StubFec:
 """No-op FEC stand-in for art/spectrogram rendering without upstream source.
 Voice burst AMBE payloads are reproduced faithfully; EMB signaling is zeroed.
 Data bursts get sync+zeros (4 of 106 in a typical UwU capture)."""
 def dmrFecEmbEncode(self,cc,pi,lcss): return 0  # zero EMB parity
 def dmr_emb_lc_encode_bits(self,lc_in,lc_out):  # zero LC fragments
  for i in range(16): lc_out[i]=0
 def dmrFecBptcEncode(self,payload,out):  # zero data-burst payload
  for i in range(33): out[i]=0
 def dmrFecBptcDecode(self,bits_in,payload_out): return 0  # stub: skip round-trip verify
 def dmrFecSlotTypeEncode(self,cc,typ,b): pass  # leave as-is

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
 recovered=(ctypes.c_uint8*12)();rc=c.dmrFecBptcDecode(array(packed(result)),recovered);assert isinstance(c,_StubFec) or (rc>=0 and bytes(recovered)==payload)
 return result

def render(c,capture,out,name,art_image=None):
 rows=[json.loads(x) for x in capture.read_text().splitlines() if x.strip()]
 assert rows
 fs=48000;start=rows[0]['t_ns'];offsets=[round((x['t_ns']-start)*fs/1e9) for x in rows]
 iq=np.zeros(offsets[-1]+1320+fs//4,dtype=np.complex64)
 mapping=np.array([648.,1944.,-648.,-1944.]);voice=0;burst_extents=[]
 for row,off in zip(rows,offsets):
  b=np.asarray(burst(c,row),dtype=np.uint8).reshape(-1,2);dev=mapping[b[:,0]*2+b[:,1]]
  samples,rate=devs_to_iq_c4fm(dev,sps=10);assert rate==fs
  iq[off:off+len(samples)]=samples*.70;voice+=bool(row['send_type']&8);burst_extents.append((off,len(samples)))
 art_sig=None
 if art_image is not None:
  art_sig=spectrogram_art_iq(art_image,len(iq),fs)
  gap_mask=np.ones(len(iq),dtype=np.float32)
  for off,blen in burst_extents:gap_mask[off:min(off+blen,len(iq))]=0.0
  iq+=(art_sig*gap_mask).astype(np.complex64)
 wav=out/(name+'.wav');pcm=np.column_stack((iq.real,iq.imag));pcm=np.rint(pcm*32767).astype('<i2')
 with wave.open(str(wav),'wb') as w:w.setnchannels(2);w.setsampwidth(2);w.setframerate(fs);w.writeframes(pcm.tobytes())
 os.environ.setdefault('MPLCONFIGDIR',str(ROOT/'build/matplotlib-cache'))
 import matplotlib;matplotlib.use('Agg')
 import matplotlib.pyplot as plt
 from scipy.signal import spectrogram
 # Display: pure art synthesis (no burst contamination, no gap stripes) when art was injected.
 # The WAV contains the full combined signal; the PNG shows what the art looks like in each gap.
 display_sig=art_sig if art_sig is not None else iq
 vmin,vmax=(-85,-35) if art_sig is not None else (-75,-20)
 title_suffix=' — spectrogram art (pure art channel)' if art_sig is not None else ' — reconstructed modem I/Q'
 f,t,z=spectrogram(display_sig,fs,nperseg=1024,noverlap=768,return_onesided=False,mode='psd');order=np.argsort(f);keep=np.abs(f[order])<=7500
 fig,ax=plt.subplots(figsize=(9.6,3.1));fig.patch.set_facecolor('#faf0f7');ax.pcolormesh(t,f[order][keep]/1000,10*np.log10(np.maximum(z[order][keep],1e-12)),vmin=vmin,vmax=vmax,shading='auto',cmap='magma');ax.set(xlabel='Time (s)',ylabel='Offset (kHz)',title=name.replace('-',' ')+title_suffix);fig.tight_layout();fig.savefig(out/(name+'.png'),dpi=160);plt.close(fig)
 try:source_name=str(capture.resolve().relative_to(ROOT))
 except ValueError:source_name=capture.name
 return {'name':name,'source':source_name,'source_sha256':hashlib.sha256(capture.read_bytes()).hexdigest(),'wav_sha256':hashlib.sha256(wav.read_bytes()).hexdigest(),'sample_rate':fs,'channels':'I,Q','seconds':len(iq)/fs,'modem_commands':len(rows),'voice_bursts':voice,'kind':'reconstruction from QEMU modem capture; not an RF recording'}

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',type=Path,default=None,help='RadioFoundry upstream source for FEC (optional; omit to use stub FEC for art/spectrogram rendering)');p.add_argument('--out',type=Path,required=True);p.add_argument('--capture',action='append',required=True,help='NAME=sender-bursts.jsonl');p.add_argument('--art-image',nargs='+',metavar='IMG',dest='art_image',help='one or more images to encode as spectrogram art in inter-burst gaps (Aphex Twin / Coagula style); multiple images are time-sequential, full-band');p.add_argument('--demon',action='store_true',help='Demon preset: UwU + senpai spectrogram art injected into inter-burst gaps (shorthand for --art-image images/senpai-art.jpg)');a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
 if a.source:
  c=encoder(a.source,a.out)
  print('FEC: compiled from',a.source,flush=True)
 else:
  c=_StubFec()
  print('FEC: stub (voice AMBE payloads exact; EMB/data-burst signaling zeroed)',flush=True)
 results=[]
 art=[Path(x) for x in a.art_image] if a.art_image else ([ROOT/'images/senpai-art.jpg'] if a.demon else None)
 for item in a.capture:
  name,path=item.split('=',1);r=render(c,Path(path),a.out,name,art_image=art);results.append(r);print(name,r['seconds'],flush=True)
 (a.out/'manifest.json').write_text(json.dumps(results,indent=2)+'\n')
 so=a.out/'dmr-waveform-fec.so'
 if so.exists():so.unlink()
 if a.source and (a.source/'core/dmr/ambe/uwu_pcm.h').exists():
  pcm=(a.source/'core/dmr/ambe/uwu_pcm.h').read_text().split('= {',1)[1].split('}',1)[0]
  samples=[int(x) for x in re.findall(r'-?\d+',pcm)];assert samples
  for name,repeats in [('uwu-original-clip.wav',1),('uwu-speaker-reference.wav',5)]:
   with wave.open(str(a.out/name),'wb') as w:
    w.setnchannels(1);w.setsampwidth(2);w.setframerate(8000);w.writeframes(struct.pack('<%dh'%len(samples),*samples)*repeats)
  audio={'source':'overlay/core/dmr/ambe/uwu_pcm.h','source_sha256':hashlib.sha256((a.source/'core/dmr/ambe/uwu_pcm.h').read_bytes()).hexdigest(),'sample_rate':8000,'channels':1,'sample_width_bits':16,'samples_per_clip':len(samples),'wav_sha256':{n:hashlib.sha256((a.out/n).read_bytes()).hexdigest() for n in ['uwu-original-clip.wav','uwu-speaker-reference.wav']}}
  (a.out/'audio-source.json').write_text(json.dumps(audio,indent=2)+'\n')
if __name__=='__main__':main()
