"""Integer-rate DMR C4FM modulation; 417 samples per symbol."""
import numpy as np
SYMRATE=4800.0
SPS_INT=417

def rrc(beta, sps, span):
    n = np.arange(-span*sps, span*sps+1, dtype=float); t = n/sps; h = np.zeros_like(t)
    for i, ti in enumerate(t):
        if abs(ti) < 1e-8: h[i] = 1-beta+4*beta/np.pi
        elif beta > 0 and abs(abs(ti)-1/(4*beta)) < 1e-6:
            h[i] = (beta/np.sqrt(2))*((1+2/np.pi)*np.sin(np.pi/(4*beta))+(1-2/np.pi)*np.cos(np.pi/(4*beta)))
        else:
            num = np.sin(np.pi*ti*(1-beta))+4*beta*ti*np.cos(np.pi*ti*(1+beta))
            den = np.pi*ti*(1-(4*beta*ti)**2); h[i] = num/den
    return h/np.sqrt(np.sum(h**2))

def devs_to_iq_c4fm(devs, sps=SPS_INT, shape="rrc", alpha=0.2, bt=0.5, span=8, foffset_hz=0.0):
    """DMR C4FM: integer sps so impulse spacing is exact. shape='rrc' (default) root-raised-cosine
    alpha=0.2 - the ETSI C4FM pulse, so TX(RRC) x RX(RRC) = raised cosine = ISI-free at the radio's
    matched filter (what a real DMR demod expects; a Gaussian does not pair with it). shape='gauss'
    keeps the earlier rect-hold + BT Gaussian. foffset_hz adds a carrier offset (the bench HackRF
    reads best a few hundred Hz high). Returns (iq, fs)."""
    fs = SYMRATE*sps
    if shape == "rrc":
        imp = np.zeros(len(devs)*sps); imp[::sps] = np.asarray(devs, dtype=float)   # exact spacing
        h = rrc(alpha, sps, span)
        h = h/h[len(h)//2]                                   # centre tap=1 -> symbol centre == deviation (Nyquist)
        freq = np.convolve(imp, h, mode="same")              # instantaneous frequency (Hz), RRC-shaped
    else:
        freq = np.repeat(np.asarray(devs, dtype=float), sps)
        t = np.arange(-4*sps, 4*sps+1)/sps
        sigma = np.sqrt(np.log(2))/(2*np.pi*bt)
        g = np.exp(-t**2/(2*sigma**2)); g /= g.sum()
        freq = np.convolve(freq, g, mode="same")
    freq = freq + float(foffset_hz)                          # optional carrier offset
    return np.exp(1j*2*np.pi*np.cumsum(freq)/fs), int(fs)
