# -*- coding: utf-8 -*-
"""Decoder/encoder PS3 GTF (fmt 0x85 A8R8G8B8 Morton-swizzled + mipmaps) e writer PNG puro."""
import struct
import zlib


def _morton_index(x, y, w, h):
    """Indice linear no layout Morton (Z-order) PS3 RSX para textura w x h (potencias de 2)."""
    idx = 0
    bit = 1
    shift = 0
    x_rem = w
    y_rem = h
    while x_rem > 1 or y_rem > 1:
        if x_rem > 1:
            if x & bit:
                idx |= (1 << shift)
            shift += 1
            x_rem >>= 1
        if y_rem > 1:
            if y & bit:
                idx |= (1 << shift)
            shift += 1
            y_rem >>= 1
        bit <<= 1
    return idx


def _build_morton_table(w, h):
    """Retorna lista de tamanho w*h mapeando (y*w + x) -> indice swizzled."""
    tbl = [0] * (w * h)
    # Pre-calcula contribuicoes de x e y para velocidade
    w_bits = w.bit_length() - 1
    h_bits = h.bit_length() - 1
    common = min(w_bits, h_bits)
    x_map = [0] * w
    for x in range(w):
        v = 0
        for b in range(common):
            if x & (1 << b):
                v |= 1 << (2 * b)
        if w_bits > common:
            v |= (x >> common) << (2 * common)
        x_map[x] = v
    y_map = [0] * h
    for y in range(h):
        v = 0
        for b in range(common):
            if y & (1 << b):
                v |= 1 << (2 * b + 1)
        if h_bits > common:
            v |= (y >> common) << (2 * common)
        y_map[y] = v
    for y in range(h):
        ym = y_map[y]
        row = y * w
        for x in range(w):
            tbl[row + x] = ym | x_map[x]
    return tbl


def unswizzle_argb8(data, w, h):
    """Converte buffer swizzled PS3 A8R8G8B8 (big-endian ARGB) para RGBA linear (w*h*4 bytes)."""
    tbl = _build_morton_table(w, h)
    out = bytearray(w * h * 4)
    for lin_i, swz_i in enumerate(tbl):
        s = swz_i * 4
        d = lin_i * 4
        # PS3 A8R8G8B8 -> RGBA
        out[d] = data[s + 1]      # R
        out[d + 1] = data[s + 2]  # G
        out[d + 2] = data[s + 3]  # B
        out[d + 3] = data[s]      # A
    return out


def swizzle_argb8(rgba, w, h):
    """Converte buffer RGBA linear (w*h*4 bytes) para PS3 A8R8G8B8 swizzled."""
    tbl = _build_morton_table(w, h)
    out = bytearray(w * h * 4)
    for lin_i, swz_i in enumerate(tbl):
        s = lin_i * 4
        d = swz_i * 4
        out[d] = rgba[s + 3]      # A
        out[d + 1] = rgba[s]      # R
        out[d + 2] = rgba[s + 1]  # G
        out[d + 3] = rgba[s + 2]  # B
    return bytes(out)


def downsample_rgba(rgba, w, h):
    """Gera proximo mipmap (max(1, w//2) x max(1, h//2)) com media ponderada por alpha."""
    nw = max(1, w // 2)
    nh = max(1, h // 2)
    out = bytearray(nw * nh * 4)
    for y in range(nh):
        y0 = min(y * 2, h - 1)
        y1 = min(y * 2 + 1, h - 1)
        for x in range(nw):
            x0 = min(x * 2, w - 1)
            x1 = min(x * 2 + 1, w - 1)
            coords = ((x0, y0), (x1, y0), (x0, y1), (x1, y1))
            sum_a = 0
            sum_r = 0
            sum_g = 0
            sum_b = 0
            for px, py in coords:
                i = (py * w + px) * 4
                a = rgba[i + 3]
                sum_a += a
                sum_r += rgba[i] * a
                sum_g += rgba[i + 1] * a
                sum_b += rgba[i + 2] * a
            di = (y * nw + x) * 4
            if sum_a > 0:
                out[di] = sum_r // sum_a
                out[di + 1] = sum_g // sum_a
                out[di + 2] = sum_b // sum_a
                out[di + 3] = (sum_a + 2) // 4
            else:
                out[di] = 0
                out[di + 1] = 0
                out[di + 2] = 0
                out[di + 3] = 0
    return out, nw, nh


def decode_gtf_chunk(payload):
    """Decodifica chunk WAD de textura (~...) com prefixo 07 00 07 00 + GTF v2 fmt 0x85.
    Retorna dict com header, w, h, mips, fmt, data_off, rgba (mip 0)."""
    if payload[:4] != b'\x07\x00\x07\x00':
        raise ValueError(f'Prefixo inesperado: {payload[:4].hex()}')
    gtf = payload[4:]
    ver, total_sz, ntex = struct.unpack_from('>III', gtf, 0)
    if ntex != 1:
        raise ValueError(f'Esperado 1 textura no GTF, obtido {ntex}')
    tex_id, data_off, data_sz = struct.unpack_from('>III', gtf, 12)
    fmt = gtf[24]
    mips = gtf[25]
    w, h = struct.unpack_from('>HH', gtf, 32)
    if fmt != 0x85:
        raise ValueError(f'Formato GTF nao suportado: 0x{fmt:02x} (esperado 0x85 A8R8G8B8)')
    mip0_sz = w * h * 4
    mip0_raw = gtf[data_off:data_off + mip0_sz]
    rgba = unswizzle_argb8(mip0_raw, w, h)
    return {
        'prefix': payload[:4],
        'gtf_header': bytearray(gtf[:data_off]),
        'w': w,
        'h': h,
        'mips': mips,
        'fmt': fmt,
        'data_off': data_off,
        'data_sz': data_sz,
        'total_sz': total_sz,
        'rgba': rgba,
    }


def encode_gtf_chunk(info, new_rgba, new_w=None, new_h=None, new_mips=None):
    """Recodifica chunk WAD GTF v2 fmt 0x85 com regeneracao de todos os mipmaps."""
    w = new_w if new_w is not None else info['w']
    h = new_h if new_h is not None else info['h']
    mips = new_mips if new_mips is not None else info['mips']

    mip_blobs = bytearray()
    cur_rgba = new_rgba
    cw, ch = w, h
    for m in range(mips):
        mip_blobs.extend(swizzle_argb8(cur_rgba, cw, ch))
        if m + 1 < mips:
            cur_rgba, cw, ch = downsample_rgba(cur_rgba, cw, ch)

    hdr = bytearray(info['gtf_header'])
    data_off = info['data_off']
    data_sz = len(mip_blobs)
    # Alinhar total_sz ao mesmo multiplo de 128 bytes do GTF original
    padded_data_sz = (data_sz + 127) & ~127
    total_sz = data_off + padded_data_sz
    struct.pack_into('>I', hdr, 4, total_sz)
    struct.pack_into('>I', hdr, 20, data_sz)
    hdr[25] = mips
    struct.pack_into('>HH', hdr, 32, w, h)

    pad = b'\x00' * (padded_data_sz - data_sz)
    return info['prefix'] + bytes(hdr) + bytes(mip_blobs) + pad


def write_png(path, w, h, rgba):
    """Grava arquivo PNG RGBA 8-bit em Python puro (stdlib apenas)."""
    def _chunk(ctype, cdata):
        c = ctype + cdata
        return struct.pack('>I', len(cdata)) + c + struct.pack('>I', zlib.crc32(c) & 0xffffffff)

    raw = bytearray()
    stride = w * 4
    for y in range(h):
        raw.append(0)  # filter type 0 (None)
        raw.extend(rgba[y * stride:(y + 1) * stride])
    ihdr = struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0)
    png = b'\x89PNG\r\n\x1a\n' + _chunk(b'IHDR', ihdr) + _chunk(b'IDAT', zlib.compress(bytes(raw), 6)) + _chunk(b'IEND', b'')
    with open(path, 'wb') as f:
        f.write(png)
