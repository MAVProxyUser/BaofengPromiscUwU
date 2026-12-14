"""Decode the bounded, read-only .049 receiver audio observation."""
import struct

def decode_pcm(data, cfg):
    if cfg.get('encoding') != 'mulaw':
        assert cfg['sample_bytes'] == 2
        return data
    samples = []
    for value in data:
        u = (~value) & 255
        magnitude = (((u & 15) << 3) + 132) << ((u >> 4) & 7)
        samples.append(132 - magnitude if u & 128 else magnitude - 132)
    return struct.pack('<' + 'h' * len(samples), *samples)
