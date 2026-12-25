# -*- coding: utf-8 -*-
"""Extrai os 4 WADs originais de GoW 1 e GoW 2 da ISO PS3 (somente leitura)."""
import hashlib
import json
import os
import struct
import zlib

ISO_PATH = os.environ.get('GOWC_ISO_PATH') or r'C:\Games\God of War Collection (USA, Asia) (v01.00).iso'
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ORIG_DIR = os.path.join(BASE_DIR, 'originais')

EXPECTED_SIZES = {
    'gow1/wad/r_perm.wad_ps3': 17934336,
    'gow1/wad/r_shell.wad_ps3': 37038384,
    'gow2/wad/r_perma.wad_ps3': 20169344,
    'gow2/wad/r_shella.wad_ps3': 23940160,
}

TARGETS = [
    ('/PS3_GAME/USRDIR/GOW1/EXEC/GOW1.PSARC', '/wad/r_perm.wad_ps3', 'gow1/wad/r_perm.wad_ps3'),
    ('/PS3_GAME/USRDIR/GOW1/EXEC/GOW1.PSARC', '/wad/r_shell.wad_ps3', 'gow1/wad/r_shell.wad_ps3'),
    ('/PS3_GAME/USRDIR/GOW2/EXEC/GOW2.PSARC', '/wad/r_perma.wad_ps3', 'gow2/wad/r_perma.wad_ps3'),
    ('/PS3_GAME/USRDIR/GOW2/EXEC/GOW2.PSARC', '/wad/r_shella.wad_ps3', 'gow2/wad/r_shella.wad_ps3'),
]


def get_extents(f, target):
    f.seek(16 * 2048)
    pvd = f.read(2048)
    if pvd[1:6] != b'CD001':
        raise ValueError(f'PVD invalido na ISO: {pvd[1:6]!r}')
    root = pvd[156:190]
    root_lba = struct.unpack('<I', root[2:6])[0]
    root_len = struct.unpack('<I', root[10:14])[0]
    exts = []

    def walk(lba, length, prefix=''):
        f.seek(lba * 2048)
        data = f.read(length)
        pos = 0
        while pos < len(data):
            rlen = data[pos]
            if rlen == 0:
                pos = ((pos // 2048) + 1) * 2048
                continue
            rec = data[pos:pos + rlen]
            flba = struct.unpack('<I', rec[2:6])[0]
            flen = struct.unpack('<I', rec[10:14])[0]
            flags = rec[25]
            nlen = rec[32]
            name = rec[33:33 + nlen].decode('latin1')
            pos += rlen
            if name in ('\x00', '\x01'):
                continue
            name = name.split(';')[0]
            full = f'{prefix}/{name}'
            if flags & 2:
                walk(flba, flen, full)
            elif full == target:
                exts.append((flba * 2048, flen))

    walk(root_lba, root_len)
    if not exts:
        raise FileNotFoundError(f'Nao encontrado na ISO: {target}')
    return exts


class MultiExtentReader:
    def __init__(self, f, exts):
        self.f = f
        self.exts = exts

    def read_at(self, offset, size):
        out = bytearray()
        cur = 0
        for start, length in self.exts:
            if offset < cur + length and len(out) < size:
                local_off = max(0, offset - cur)
                take = min(length - local_off, size - len(out))
                self.f.seek(start + local_off)
                out.extend(self.f.read(take))
            cur += length
        return bytes(out)


class PSARC:
    def __init__(self, f, iso_path):
        self.r = MultiExtentReader(f, get_extents(f, iso_path))
        hdr = self.r.read_at(0, 32)
        magic, vmaj, vmin, comp, toc_len, entry_sz, num_entries, blk_sz, flags = struct.unpack('>4sHH4sIIIII', hdr)
        if magic != b'PSAR':
            raise ValueError(f'PSARC invalido: {magic!r}')
        self.blk_sz = blk_sz
        toc = self.r.read_at(32, toc_len - 32)
        self.entries = []
        for i in range(num_entries):
            e = toc[i * entry_sz:(i + 1) * entry_sz]
            zidx = struct.unpack('>I', e[16:20])[0]
            usz = int.from_bytes(e[20:25], 'big')
            off = int.from_bytes(e[25:30], 'big')
            self.entries.append((zidx, usz, off))
        bw = 2 if blk_sz <= 65536 else 3
        self.bsizes = []
        p_b = num_entries * entry_sz
        while p_b + bw <= len(toc):
            self.bsizes.append(int.from_bytes(toc[p_b:p_b + bw], 'big'))
            p_b += bw
        manifest = self.extract(0).decode('utf-8', errors='replace').splitlines()
        self.files = {name: i + 1 for i, name in enumerate(manifest)}

    def extract(self, idx):
        zidx, usz, off = self.entries[idx]
        if usz == 0:
            return b''
        out = bytearray()
        cur = off
        zi = zidx
        while len(out) < usz:
            csz = self.bsizes[zi]
            zi += 1
            if csz == 0:
                raw = self.r.read_at(cur, min(self.blk_sz, usz - len(out)))
                cur += len(raw)
                out.extend(raw)
            else:
                raw = self.r.read_at(cur, csz)
                cur += csz
                if len(raw) >= 2 and raw[0] == 0x78 and raw[1] in (0x01, 0x5e, 0x9c, 0xda):
                    out.extend(zlib.decompress(raw))
                else:
                    out.extend(raw)
        return bytes(out)


def main():
    os.makedirs(ORIG_DIR, exist_ok=True)
    hashes = {}
    psarcs = {}
    with open(ISO_PATH, 'rb') as f:
        for psarc_path, inner_path, rel_out in TARGETS:
            if psarc_path not in psarcs:
                psarcs[psarc_path] = PSARC(f, psarc_path)
            ps = psarcs[psarc_path]
            data = ps.extract(ps.files[inner_path])
            exp = EXPECTED_SIZES[rel_out]
            if len(data) != exp:
                raise ValueError(f'{rel_out}: tamanho {len(data)} != esperado {exp}')
            out_path = os.path.join(ORIG_DIR, rel_out.replace('/', os.sep))
            os.makedirs(os.path.dirname(out_path), exist_ok=True)
            with open(out_path, 'wb') as wf:
                wf.write(data)
            sha = hashlib.sha256(data).hexdigest()
            hashes[rel_out] = {'size': len(data), 'sha256': sha}
            print(f'OK {rel_out}: {len(data)} bytes  sha256={sha}')

    manifest_path = os.path.join(ORIG_DIR, 'sha256_originais.json')
    with open(manifest_path, 'w', encoding='utf-8') as mf:
        json.dump(hashes, mf, indent=2, sort_keys=True)
    print(f'Salvo: {manifest_path}')


if __name__ == '__main__':
    main()
