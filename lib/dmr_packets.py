"""DM32 confirmed-data headers, blocks and firmware-compatible checksums."""
import dmr_fec as C

def _bits_msb(data, nbits):
    out = []
    for i in range(nbits):
        b = data[i >> 3]
        out.append((b >> (7 - (i & 7))) & 1)
    return out

def crc9(crc, bits):
    for d in bits:
        c8 = (crc >> 8) & 1
        crc = (crc << 1) & 0x1FF
        if c8 ^ d:
            crc ^= 0x059
    return crc

def crc32_fw(crc, bits):
    for d in bits:
        c31 = (crc >> 31) & 1
        crc = (crc << 1) & 0xFFFFFFFF
        if c31 ^ d:
            crc ^= 0x04C11DB7
    return crc

def payload_crc32(content: bytes) -> int:
    """Firmware CRC32: swap octets in each word, pad even, process MSB first."""
    length = len(content)
    padded = (length + 1) & ~1                      # round up to even, pad with a 0 octet
    crc = 0
    for i in range(padded):
        idx = i ^ 1                                 # swap octets within each 16-bit word
        byte = content[idx] if idx < length else 0
        crc = (crc ^ ((byte << 24) & 0xFFFFFFFF)) & 0xFFFFFFFF
        for _ in range(8):
            crc = ((crc << 1) ^ 0x04C11DB7) & 0xFFFFFFFF if (crc & 0x80000000) else (crc << 1) & 0xFFFFFFFF
    return crc

def block_crc9(data10: bytes, dbsn: int) -> int:
    assert len(data10) == 10
    raw = crc9(0, _bits_msb(data10, 80))          # 80 data bits first
    raw = crc9(raw, _bits_msb(bytes([(dbsn << 1) & 0xFF]), 7))   # then 7 DBSN bits
    return (raw ^ 0x1FF ^ 0xF0) & 0x1FF

def make_confirmed_block(data10: bytes, dbsn: int) -> bytes:
    crc = block_crc9(data10, dbsn)
    b0 = ((dbsn << 1) | (crc >> 8)) & 0xFF
    b1 = crc & 0xFF
    return bytes([b0, b1]) + data10

def build_payload_P(content: bytes) -> bytes:
    # content already includes P[0]=0, P[5..8]=27 7e 27 7e, GPRMC, ... ; pad so
    # (len(content)+4) is a multiple of 10.
    pad = (-(len(content) + 4)) % 10
    content = content + b'\x00' * pad
    crc = payload_crc32(content)
    return content + crc.to_bytes(4, 'little')

def split_blocks(P: bytes):
    assert len(P) % 10 == 0, "payload P must be a multiple of 10"
    return [P[i:i + 10] for i in range(0, len(P), 10)]

def _id3(n):
    return bytes([(n >> 16) & 0xFF, (n >> 8) & 0xFF, n & 0xFF])

def build_confirmed_header(nblocks, dst_id, src_id, group=True, sap=3, first_try=True, send_seq=0):
    h = bytearray(10)
    dpf = 0b0011                                   # confirmed data
    h[0] = ((1 if group else 0) << 7) | (1 << 6) | dpf   # GI | A(=1 confirmed) | 0 | 0 | DPF
    h[1] = ((sap & 0xF) << 4) | 0x0                # SAP=3 -> 0x30, pad nibble 0
    h[2:5] = _id3(dst_id)
    h[5:8] = _id3(src_id)
    # h[8] bit7 = F (first-try): 1 on the first transmission, 0 on a selective retry of the same
    # send_seq (the reassembler then keeps blocks already filled and only fills the missing ones).
    h[8] = ((1 if first_try else 0) << 7) | (nblocks & 0x7F)
    h[9] = (send_seq & 0x07) << 4                  # sendSeq = (h[9] >> 4) & 7 in parseHeader
    crc = C.crc16_ccitt(bytes(h), init=0x0000, mask=0x3333)
    return bytes(h) + bytes([(crc >> 8) & 0xFF, crc & 0xFF])
