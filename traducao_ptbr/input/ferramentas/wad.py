# -*- coding: utf-8 -*-
"""Parser e rebuilder byte-a-byte para arquivos .wad_ps3 de GoW 1 e GoW 2."""
import hashlib
import os
import struct
import sys


class WadChunk:
    __slots__ = ('tag', 'flags', 'size', 'name_raw', 'payload', 'header_only', 'pad_bytes')

    def __init__(self, tag, flags, size, name_raw, payload, header_only=False, pad_bytes=b''):
        self.tag = tag
        self.flags = flags
        self.size = size
        self.name_raw = name_raw  # 24 bytes exatos
        self.payload = payload
        self.header_only = header_only
        self.pad_bytes = pad_bytes

    @property
    def name(self):
        return self.name_raw.split(b'\x00', 1)[0].decode('latin1', errors='replace')

    def set_payload(self, new_payload):
        if self.header_only:
            raise ValueError(f'Chunk {self.name!r} e header_only')
        self.payload = bytes(new_payload)
        self.size = len(self.payload)
        self.pad_bytes = b''  # re-calculado com zeros ao serializar


def is_header_only_tag(tag, game):
    if game == 1:
        return tag == 0x18
    elif game == 2:
        return tag == 0x00
    raise ValueError(f'game invalido: {game}')


def parse_wad(data, game):
    pos = 0
    n = len(data)
    chunks = []
    while pos + 32 <= n:
        tag, flags, size = struct.unpack_from('<HHI', data, pos)
        name_raw = data[pos + 8:pos + 32]
        if is_header_only_tag(tag, game):
            chunks.append(WadChunk(tag, flags, size, name_raw, b'', header_only=True))
            pos += 32
        else:
            end_pay = pos + 32 + size
            if end_pay > n:
                raise ValueError(f'Chunk OOB @ 0x{pos:x}: tag=0x{tag:x} size=0x{size:x} > len=0x{n:x}')
            step = (32 + size + 15) & ~15
            payload = data[pos + 32:end_pay]
            pad_bytes = data[end_pay:pos + step]
            chunks.append(WadChunk(tag, flags, size, name_raw, payload, header_only=False, pad_bytes=pad_bytes))
            pos += step
    rem = n - pos
    if rem != 0:
        raise ValueError(f'WAD parse incompleto: pos=0x{pos:x}, len=0x{n:x}, rem={rem}')
    return chunks


def build_wad(chunks, game):
    out = bytearray()
    for ch in chunks:
        if ch.header_only:
            out.extend(struct.pack('<HHI', ch.tag, ch.flags, ch.size))
            out.extend(ch.name_raw)
        else:
            sz = len(ch.payload)
            out.extend(struct.pack('<HHI', ch.tag, ch.flags, sz))
            out.extend(ch.name_raw)
            out.extend(ch.payload)
            pad_len = ((32 + sz + 15) & ~15) - (32 + sz)
            if pad_len:
                if len(ch.pad_bytes) == pad_len:
                    out.extend(ch.pad_bytes)
                else:
                    out.extend(b'\x00' * pad_len)
    return bytes(out)


def find_chunk_index(chunks, name, occurrence=0, min_size=0):
    seen = 0
    for i, ch in enumerate(chunks):
        if ch.name == name and (ch.header_only or len(ch.payload) >= min_size):
            if seen == occurrence:
                return i
            seen += 1
    raise KeyError(f'Chunk nao encontrado: {name!r} (occ={occurrence})')


def test_roundtrip():
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    orig = os.path.join(base, 'originais')
    cases = [
        (1, 'gow1/wad/r_perm.wad_ps3'),
        (1, 'gow1/wad/r_shell.wad_ps3'),
        (2, 'gow2/wad/r_perma.wad_ps3'),
        (2, 'gow2/wad/r_shella.wad_ps3'),
    ]
    for game, rel in cases:
        path = os.path.join(orig, rel.replace('/', os.sep))
        with open(path, 'rb') as f:
            raw = f.read()
        chunks = parse_wad(raw, game)
        rebuilt = build_wad(chunks, game)
        h1 = hashlib.sha256(raw).hexdigest()
        h2 = hashlib.sha256(rebuilt).hexdigest()
        ok = (raw == rebuilt)
        print(f'Round-trip {rel}: chunks={len(chunks)} match={ok} sha256={h1[:16]}...')
        if not ok:
            raise AssertionError(f'Round-trip FALHOU em {rel}: {h1} != {h2}')
    print('TODOS OS 4 WADS PASSARAM ROUND-TRIP BYTE-A-BYTE!')


if __name__ == '__main__':
    if '--test' in sys.argv:
        test_roundtrip()
