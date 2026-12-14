#!/usr/bin/env python3
"""Plot the independently decoded RF discriminator and packet comparison."""
import argparse,json,os
from pathlib import Path
import numpy as np
from scipy.io import wavfile
from scipy.signal import spectrogram
os.environ.setdefault('MPLCONFIGDIR',str(Path(__file__).resolve().parents[1]/'build/matplotlib-cache'))
import matplotlib;matplotlib.use('Agg')
import matplotlib.pyplot as plt
p=argparse.ArgumentParser(description=__doc__);p.add_argument('decode',type=Path);p.add_argument('--out',type=Path,required=True);a=p.parse_args();j=json.loads((a.decode/'packet-comparison.json').read_text());fs,x=wavfile.read(a.decode/'discriminator.wav');x=x.astype(float)/5;f,t,z=spectrogram(x,fs,nperseg=512,noverlap=384)
fig,ax=plt.subplots(figsize=(9.6,3.1));fig.patch.set_facecolor('#faf0f7');keep=f<=6000;ax.pcolormesh(t,f[keep]/1000,10*np.log10(np.maximum(z[keep],1e-9)),shading='auto',cmap='magma');ax.set(xlabel='Time in captured transmission (s)',ylabel='Discriminator frequency (kHz)',title=f"Independent HackRF Groan capture — {j['confirmed_blocks']}/83 data blocks match");fig.tight_layout();a.out.parent.mkdir(parents=True,exist_ok=True);fig.savefig(a.out,dpi=160);plt.close(fig)
