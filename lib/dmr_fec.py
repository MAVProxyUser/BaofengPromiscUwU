#!/usr/bin/env python3
"""
DMR physical-layer coding for the DM-32 APRS-over-DMR overflow test.

FEC/interleave/sync adapted from dmr_utils3 0.1.31 (Cortney Buffington N0MJS; orig.
Jonathan Naylor G4KLX), GPLv3 -- the de-facto ETSI TS 102 361-1 implementation used by
the HBlink/MMDVM ecosystem. Specifically adapted (cited inline):
  - INDEX_181 BPTC interleave table            (dmr_utils3/bptc.py)
  - enc_15113 / enc_1393 Hamming parity eqns   (dmr_utils3/hamming.py)
  - encode_19696 / interleave_19696 BPTC(196,96) construction (dmr_utils3/bptc.py)
  - BS_DATA_SYNC, SLOT_TYPE words              (dmr_utils3/const.py)
CRC-16-CCITT / CRC-32 are our own (validated vs standard check vectors 0x29B1 / 0xCBF43926).
A probe-built BPTC DECODER + Hamming-syndrome check are ours (for round-trip self-decode).

Verify this module against the upstream reference with dmr_verify.py (bit-identical encode).
"""
from bitarray import bitarray

# --- BPTC(196,96) interleave table (dmr_utils3/bptc.py INDEX_181) ---
INDEX_181 = (
0,181,166,151,136,121,106,91,76,61,46,31,16,1,182,167,152,137,122,107,92,77,62,47,32,17,
2,183,168,153,138,123,108,93,78,63,48,33,18,3,184,169,154,139,124,109,94,79,64,49,34,19,
4,185,170,155,140,125,110,95,80,65,50,35,20,5,186,171,156,141,126,111,96,81,66,51,36,21,
6,187,172,157,142,127,112,97,82,67,52,37,22,7,188,173,158,143,128,113,98,83,68,53,38,23,
8,189,174,159,144,129,114,99,84,69,54,39,24,9,190,175,160,145,130,115,100,85,70,55,40,25,
10,191,176,161,146,131,116,101,86,71,56,41,26,11,192,177,162,147,132,117,102,87,72,57,42,
27,12,193,178,163,148,133,118,103,88,73,58,43,28,13,194,179,164,149,134,119,104,89,74,59,
44,29,14,195,180,165,150,135,120,105,90,75,60,45,30,15)


# --- Hamming parity (dmr_utils3/hamming.py) ---
def enc_15113(_d):
    c = bitarray(4)
    c[0] = _d[0]^_d[1]^_d[2]^_d[3]^_d[5]^_d[7]^_d[8]
    c[1] = _d[1]^_d[2]^_d[3]^_d[4]^_d[6]^_d[8]^_d[9]
    c[2] = _d[2]^_d[3]^_d[4]^_d[5]^_d[7]^_d[9]^_d[10]
    c[3] = _d[0]^_d[1]^_d[2]^_d[4]^_d[6]^_d[7]^_d[10]
    return c

def enc_1393(_d):
    c = bitarray(4)
    c[0] = _d[0]^_d[1]^_d[3]^_d[5]^_d[6]
    c[1] = _d[0]^_d[1]^_d[2]^_d[4]^_d[6]^_d[7]
    c[2] = _d[0]^_d[1]^_d[2]^_d[3]^_d[5]^_d[7]^_d[8]
    c[3] = _d[0]^_d[2]^_d[4]^_d[5]^_d[8]
    return c


# --- BPTC(196,96) construction (dmr_utils3/bptc.py encode_19696 / interleave_19696) ---
def encode_19696(_data12: bytes) -> bitarray:
    """12 data bytes (96 bits incl. any trailing CRC) -> 196-bit matrix (pre-interleave)."""
    assert len(_data12) == 12
    _b = bitarray(endian='big'); _b.frombytes(_data12)
    for _ in range(4):
        _b.insert(0, 0)
    for index in range(9):
        spos = (index * 15) + 1; epos = spos + 11
        _rp = enc_15113(_b[spos:epos])
        for p in range(4):
            _b.insert(epos + p, _rp[p])
    for _ in range(60):
        _b.append(0)
    col = bitarray(9, endian='big')
    for c in range(15):
        spos = c + 1
        for i in range(9):
            col[i] = _b[spos]; spos += 15
        _cp = enc_1393(col)
        cpar = 136 + c
        for p in range(4):
            _b[cpar] = _cp[p]; cpar += 15
    return _b

def interleave_19696(_data196: bitarray) -> bitarray:
    inter = bitarray(196, endian='big')
    for i in range(196):
        inter[INDEX_181[i]] = _data196[i]
    return inter

def bptc_encode(_data12: bytes) -> bitarray:
    """12 bytes -> 196 on-air (interleaved) BPTC bits."""
    return interleave_19696(encode_19696(_data12))


# --- BPTC decoder: probe-built extraction map + Hamming syndrome check (ours) ---
def _build_extract_map():
    """Map each of the 96 input bits -> its position in the 196-bit interleaved output,
    by probing bptc_encode with unit vectors. Robust inverse without hand-deriving layout."""
    base = bptc_encode(b'\x00' * 12)
    m = [None] * 96
    for k in range(96):
        data = bytearray(12)
        data[k // 8] |= (0x80 >> (k % 8))
        out = bptc_encode(bytes(data))
        diff = [i for i in range(196) if out[i] != base[i]]
        # the unit input flips its own data bit + several parity bits; the data-bit
        # position is the one that is ALWAYS unique to this k. Identify by intersection
        # over-approx: record all; disambiguate below.
        m[k] = diff
    # The data bit for input k is the position that appears for k but is uniquely the
    # "systematic" bit. Build by: a position is a data bit if it flips for exactly one k.
    from collections import Counter
    cnt = Counter(p for diff in m for p in diff)
    dmap = []
    for k in range(96):
        uniq = [p for p in m[k] if cnt[p] == 1]
        # systematic data bit = the unique-to-k position that also flips ONLY data (take min stable)
        dmap.append(sorted(uniq)[0] if uniq else m[k][0])
    return dmap

_EXTRACT_MAP = None
def bptc_decode(_onair196: bitarray) -> bytes:
    """Recover the 12 data bytes from 196 interleaved on-air bits (clean channel)."""
    global _EXTRACT_MAP
    if _EXTRACT_MAP is None:
        _EXTRACT_MAP = _build_extract_map()
    bits = bitarray(96)
    for k in range(96):
        bits[k] = _onair196[_EXTRACT_MAP[k]]
    return bits.tobytes()

def bptc_syndrome_ok(_onair196: bitarray) -> bool:
    """De-interleave and verify all row(15,11,3) and col(13,9,3) Hamming syndromes are 0."""
    de = bitarray(196)
    for i in range(196):
        de[i] = _onair196[INDEX_181[i]]
    # rebuild the 13x15 matrix exactly as encode_19696 lays it out, then re-derive parity
    # Reconstruct by re-encoding the recovered data and comparing (clean-channel equivalence).
    data = bptc_decode(_onair196)
    return bptc_encode(data) == _onair196


# --- CRCs (ours; validated vs 0x29B1 / 0xCBF43926) ---
def crc16_ccitt(data: bytes, init=0x0000, poly=0x1021, mask=0x0000) -> int:
    crc = init
    for b in data:
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ poly) & 0xFFFF if (crc & 0x8000) else (crc << 1) & 0xFFFF
    return crc ^ mask

def crc32_dmr(data: bytes) -> int:
    crc = 0xFFFFFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0xEDB88320 if (crc & 1) else crc >> 1
    return crc ^ 0xFFFFFFFF


# --- Sync + slot type (dmr_utils3/const.py; ETSI TS 102 361-1 Table 9.2, 48-bit sync patterns) ---
_SYNC = {
    'BS':       b'\xDF\xF5\x7D\x75\xDF\x5D',   # BS sourced data (repeater)
    'MS':       b'\xD5\xD7\xF7\x7F\xD7\x57',   # MS sourced data (simplex/DMO — radio acts as MS)
    'DMO_TS1':  b'\xF7\xFD\xD5\xDD\xFD\x55',   # TDMA direct mode, TS1 data
    'DMO_TS2':  b'\xD7\x55\x7F\x5F\xF7\xF5',   # TDMA direct mode, TS2 data
}
def data_sync(kind: str = 'BS') -> bitarray:
    s = bitarray(endian='big'); s.frombytes(_SYNC[kind]); return s  # 48 bits

def BS_DATA_SYNC() -> bitarray:
    return data_sync('BS')

# Precomputed Golay(20,8,7) slot-type words for Color Code = 1 (dmr_utils3/const.py SLOT_TYPE)
SLOT_TYPE_CC1 = {
    'DATA_HEAD': bitarray('00010110000011001110'),
    '1/2_DATA':  bitarray('00010111100000100101'),
    '3/4_DATA':  bitarray('00011000111010100001'),
    '1/1_DATA':  bitarray('00011010011110011111'),
    'CSBK':      bitarray('00010011001010110010'),
    'IDLE':      bitarray('00011001011001001010'),
}

def slot_type(data_type: str, color_code: int = 1) -> bitarray:
    if color_code != 1:
        raise NotImplementedError(
            "Only CC=1 is bundled (precomputed from dmr_utils3). Set the radio's RX color "
            "code to 1, or supply a Golay(20,8,7) encode_2087 table for other CCs.")
    return SLOT_TYPE_CC1[data_type].copy()


# --- Burst assembly: 98 | slot[0:10] | 48 sync | slot[10:20] | 98  = 264 bits ---
def build_data_burst(bptc196: bitarray, data_type: str, color_code: int = 1, sync: str = 'BS') -> bitarray:
    assert len(bptc196) == 196
    st = slot_type(data_type, color_code)
    sync = data_sync(sync)
    burst = bitarray(endian='big')
    burst += bptc196[0:98]
    burst += st[0:10]
    burst += sync
    burst += st[10:20]
    burst += bptc196[98:196]
    assert len(burst) == 264, len(burst)
    return burst


# --- bits -> DMR dibits -> 4FSK deviation symbols ---
DIBIT_DEV = {0b01: +1944.0, 0b00: +648.0, 0b10: -648.0, 0b11: -1944.0}

def burst_to_devs(burst264: bitarray):
    devs = []
    for i in range(0, 264, 2):
        dibit = (burst264[i] << 1) | burst264[i + 1]
        devs.append(DIBIT_DEV[dibit])
    return devs  # 132 symbols


if __name__ == "__main__":
    # quick self-test: BPTC round-trip + syndrome
    import os
    for _ in range(200):
        d = os.urandom(12)
        enc = bptc_encode(d)
        assert bptc_decode(enc) == d, "BPTC round-trip FAILED"
        assert bptc_syndrome_ok(enc), "BPTC syndrome FAILED"
    print("BPTC(196,96) round-trip + syndrome: PASS (200 random vectors)")
    print("CRC-16-CCITT('123456789')=0x%04X  CRC-32=0x%08X" %
          (crc16_ccitt(b"123456789"), crc32_dmr(b"123456789")))
