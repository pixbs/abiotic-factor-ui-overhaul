"""
Export Abiotic Factor textures straight from the game's packed files to PNG.

    python -I tools/extract_textures.py <regex> <out_dir> [--list] [--flat]

<regex> is matched (case-insensitive) against the asset path, e.g.
    "Textures/GUI/"            every GUI texture
    "ButtonIcons/"             key / gamepad button icons
    "itemslot"                 anything with "itemslot" in its path
--list  only print what would be exported (path, size, format)
--flat  write all PNGs into <out_dir> without recreating the game's folders

Game folder: env AF_PAKS. Read-only: nothing in the game folder is changed. Needs only Python + numpy.
Works because this game's containers are neither compressed nor encrypted.
Supported pixel formats: DXT1, DXT5, BC4, BC5, B8G8R8A8, G8 (BC7/BC6H/float
textures are reported and skipped).
"""
import os
import re
import struct
import sys
import zlib

import numpy as np

GAME_PAKS = os.environ.get("AF_PAKS", r"C:\Program Files (x86)\Steam\steamapps\common\AbioticFactor\AbioticFactor\Content\Paks")


class Container:
    """One IoStore container (.utoc directory + .ucas data)."""

    def __init__(self, prefix):
        self.prefix = prefix
        d = self.d = open(prefix + ".utoc", "rb").read()
        hsz, n, nblk, _e, ncm, cmlen, self.bsize, _dirsz, _np = struct.unpack_from("<9I", d, 20)
        (seeds,) = struct.unpack_from("<I", d, 0x54)
        (nohash,) = struct.unpack_from("<I", d, 0x60)
        p = hsz
        p += 12 * n
        self.offs = p
        p += 10 * n
        p += 4 * seeds + 4 * nohash
        self.blks = p
        p += 12 * nblk
        p += ncm * cmlen
        self.paths = {}
        self._read_directory(p)
        self._ucas = None

    def _read_directory(self, p):
        d = self.d

        def fstr(q):
            (l,) = struct.unpack_from("<i", d, q)
            q += 4
            if l >= 0:
                s = d[q:q + l - 1].decode("utf8", "replace") if l else ""
                q += l
            else:
                s = d[q:q - 2 * l - 2].decode("utf-16-le")
                q += -2 * l
            return s, q

        _mount, q = fstr(p)
        (nd,) = struct.unpack_from("<I", d, q); q += 4
        dirs = [struct.unpack_from("<4I", d, q + 16 * i) for i in range(nd)]; q += 16 * nd
        (nf,) = struct.unpack_from("<I", d, q); q += 4
        files = [struct.unpack_from("<3I", d, q + 12 * i) for i in range(nf)]; q += 12 * nf
        (ns,) = struct.unpack_from("<I", d, q); q += 4
        strs = []
        for _ in range(ns):
            s, q = fstr(q)
            strs.append(s)
        none = 0xFFFFFFFF
        stack = [(0, "")]
        while stack:
            di, prefix = stack.pop()
            while di != none:
                name, child, sib, ff = dirs[di]
                pre = prefix + (strs[name] + "/" if name != none else "")
                f = ff
                while f != none:
                    fn, nxt, ud = files[f]
                    self.paths[pre + strs[fn]] = ud
                    f = nxt
                if child != none:
                    stack.append((child, pre))
                di = sib

    def read(self, path):
        idx = self.paths[path]
        d = self.d
        o = int.from_bytes(d[self.offs + 10 * idx: self.offs + 10 * idx + 5], "big")
        l = int.from_bytes(d[self.offs + 10 * idx + 5: self.offs + 10 * idx + 10], "big")
        if self._ucas is None:
            self._ucas = open(self.prefix + ".ucas", "rb")
        out = b""
        b = o // self.bsize
        while len(out) < l:
            e = d[self.blks + 12 * b: self.blks + 12 * b + 12]
            po = int.from_bytes(e[0:5], "little")
            cs = int.from_bytes(e[5:8], "little")
            if e[11] != 0:
                raise ValueError("compressed block (not supported)")
            self._ucas.seek(po)
            out += self._ucas.read(cs)
            b += 1
        return out[:l]


# --------------------------------------------------------------------------
# Texture asset parsing
# --------------------------------------------------------------------------
BLOCK_BYTES = {"PF_DXT1": 8, "PF_DXT5": 16, "PF_BC4": 8, "PF_BC5": 16, "PF_BC7": 16, "PF_BC6H": 16}
PIXEL_BYTES = {"PF_B8G8R8A8": 4, "PF_G8": 1}


def mip_bytes(fmt, w, h):
    if fmt in BLOCK_BYTES:
        return max(1, (w + 3) // 4) * max(1, (h + 3) // 4) * BLOCK_BYTES[fmt]
    if fmt in PIXEL_BYTES:
        return w * h * PIXEL_BYTES[fmt]
    return None


class NotATexture(Exception):
    pass


def parse_texture(asset):
    """Returns (format, width, height, mips) where mips = [(w, h, size, inline_bytes or None)]."""
    hits = list(re.finditer(rb"([\x04-\x20])\x00\x00\x00(PF_[A-Za-z0-9_]+)\x00", asset))
    if not hits:
        raise NotATexture("no pixel format")
    m = hits[-1]
    fmt = m.group(2).decode()
    if m.group(1)[0] != len(fmt) + 1:
        raise NotATexture("bad pixel format string")
    start = m.start()
    width, height, packed = struct.unpack_from("<3I", asset, start - 12)
    p = m.end()
    if packed & (1 << 30):  # optional extra data (ExtData, NumMipsInTail)
        p += 8
    first_mip, num_mips = struct.unpack_from("<2i", asset, p)
    p += 8
    if not (0 < width <= 16384 and 0 < height <= 16384 and 0 < num_mips <= 15):
        raise NotATexture("implausible header %dx%d, %d mips" % (width, height, num_mips))
    if mip_bytes(fmt, width, height) is None:
        return fmt, width, height, None
    mips = []
    for i in range(num_mips):
        w, h = max(1, width >> i), max(1, height >> i)
        size = mip_bytes(fmt, w, h)
        p += 4  # index into the package's bulk data table
        dims = struct.pack("<2i", w, h)
        if asset[p:p + 8] == dims:          # payload lives in the .ubulk / .uptnl file
            mips.append((w, h, size, None))
            p += 12
        elif asset[p + size:p + size + 8] == dims:  # payload stored right here
            mips.append((w, h, size, asset[p:p + size]))
            p += size + 12
        else:
            raise NotATexture("cannot follow mip %d" % i)
    return fmt, width, height, mips


def best_mip(path, mips, main, optional):
    """Returns (w, h, bytes) of the largest mip whose data can be found."""
    external = [i for i, mip in enumerate(mips) if mip[3] is None]
    if external:
        sizes = [mips[i][2] for i in external]
        bulk_path = path[:-7] + ".ubulk"
        opt_path = path[:-7] + ".uptnl"
        bulk = main.read(bulk_path) if bulk_path in main.paths else b""
        # The largest mips may sit in the optional container; the rest fill the .ubulk exactly.
        split = None
        for k in range(len(sizes) + 1):
            if sum(sizes[k:]) == len(bulk):
                split = k
                break
        if split is not None:
            if split > 0 and optional is not None:
                for cand in (opt_path, bulk_path):
                    if cand in optional.paths:
                        opt = optional.read(cand)
                        if len(opt) == sum(sizes[:split]):
                            w, h, size, _ = mips[external[0]]
                            return w, h, opt[:size]
            if split < len(sizes):
                w, h, size, _ = mips[external[split]]
                return w, h, bulk[:size]
    for w, h, size, data in mips:
        if data is not None:
            return w, h, data
    raise NotATexture("no mip data found")


# --------------------------------------------------------------------------
# Decoders (numpy, whole image at once)
# --------------------------------------------------------------------------
def _blocks(data, w, h, nbytes):
    bw, bh = max(1, (w + 3) // 4), max(1, (h + 3) // 4)
    return np.frombuffer(data, dtype=np.uint8, count=bw * bh * nbytes).reshape(bh, bw, nbytes), bw, bh


def _expand565(c):
    r = (c >> 11) & 31
    g = (c >> 5) & 63
    b = c & 31
    return np.stack([(r << 3) | (r >> 2), (g << 2) | (g >> 4), (b << 3) | (b >> 2)], axis=-1).astype(np.int32)


def _color_block(blk, dxt1):
    """blk: (bh, bw, 8) -> rgba (bh, bw, 16, 4) uint8 for the 16 texels of each block."""
    c0 = blk[..., 0].astype(np.uint16) | (blk[..., 1].astype(np.uint16) << 8)
    c1 = blk[..., 2].astype(np.uint16) | (blk[..., 3].astype(np.uint16) << 8)
    idx = (blk[..., 4].astype(np.uint32) | (blk[..., 5].astype(np.uint32) << 8)
           | (blk[..., 6].astype(np.uint32) << 16) | (blk[..., 7].astype(np.uint32) << 24))
    p0, p1 = _expand565(c0), _expand565(c1)
    four = np.ones(c0.shape, dtype=bool) if not dxt1 else (c0 > c1)
    f = four[..., None]
    p2 = np.where(f, (2 * p0 + p1) // 3, (p0 + p1) // 2)
    p3 = np.where(f, (p0 + 2 * p1) // 3, 0)
    a3 = np.where(four, 255, 0)
    pal = np.zeros(c0.shape + (4, 4), dtype=np.uint8)
    pal[..., 0, :3], pal[..., 1, :3], pal[..., 2, :3], pal[..., 3, :3] = p0, p1, p2, p3
    pal[..., 0, 3] = pal[..., 1, 3] = pal[..., 2, 3] = 255
    pal[..., 3, 3] = a3
    shifts = (np.arange(16, dtype=np.uint32) * 2)
    sel = ((idx[..., None] >> shifts) & 3).astype(np.intp)          # (bh, bw, 16)
    return np.take_along_axis(pal, sel[..., None].repeat(4, axis=-1), axis=-2)


def _alpha_block(blk):
    """blk: (bh, bw, 8) -> (bh, bw, 16) uint8 (BC4 / DXT5 alpha)."""
    a0 = blk[..., 0].astype(np.int32)
    a1 = blk[..., 1].astype(np.int32)
    bits = np.zeros(a0.shape, dtype=np.uint64)
    for i in range(6):
        bits |= blk[..., 2 + i].astype(np.uint64) << np.uint64(8 * i)
    pal = np.zeros(a0.shape + (8,), dtype=np.int32)
    pal[..., 0], pal[..., 1] = a0, a1
    big = a0 > a1
    for i in range(1, 7):
        pal[..., 1 + i] = np.where(big, ((7 - i) * a0 + i * a1) // 7,
                                   ((5 - i) * a0 + i * a1) // 5 if i < 5 else (0 if i == 5 else 255))
    shifts = (np.arange(16, dtype=np.uint64) * np.uint64(3))
    sel = ((bits[..., None] >> shifts) & np.uint64(7)).astype(np.intp)
    return np.take_along_axis(pal, sel, axis=-1).astype(np.uint8)


def _assemble(texels, bw, bh, w, h):
    """texels: (bh, bw, 16, C) -> (h, w, C)."""
    c = texels.shape[-1]
    img = texels.reshape(bh, bw, 4, 4, c).transpose(0, 2, 1, 3, 4).reshape(bh * 4, bw * 4, c)
    return img[:h, :w]


def decode(fmt, w, h, data):
    """Returns an (h, w, 4) uint8 RGBA array."""
    if fmt == "PF_B8G8R8A8":
        a = np.frombuffer(data, dtype=np.uint8, count=w * h * 4).reshape(h, w, 4)
        return a[..., [2, 1, 0, 3]].copy()
    if fmt == "PF_G8":
        g = np.frombuffer(data, dtype=np.uint8, count=w * h).reshape(h, w)
        return np.stack([g, g, g, np.full_like(g, 255)], axis=-1)
    if fmt == "PF_DXT1":
        blk, bw, bh = _blocks(data, w, h, 8)
        return _assemble(_color_block(blk, True), bw, bh, w, h)
    if fmt == "PF_DXT5":
        blk, bw, bh = _blocks(data, w, h, 16)
        rgba = _color_block(blk[..., 8:], False).copy()
        rgba[..., 3] = _alpha_block(blk[..., :8])
        return _assemble(rgba, bw, bh, w, h)
    if fmt == "PF_BC4":
        blk, bw, bh = _blocks(data, w, h, 8)
        g = _alpha_block(blk)
        return _assemble(np.stack([g, g, g, np.full_like(g, 255)], axis=-1), bw, bh, w, h)
    if fmt == "PF_BC5":
        blk, bw, bh = _blocks(data, w, h, 16)
        r, g = _alpha_block(blk[..., :8]), _alpha_block(blk[..., 8:])
        return _assemble(np.stack([r, g, np.full_like(r, 255), np.full_like(r, 255)], axis=-1), bw, bh, w, h)
    raise NotATexture("format %s not supported" % fmt)


def write_png(path, rgba):
    h, w, _ = rgba.shape
    raw = np.concatenate([np.zeros((h, 1), dtype=np.uint8), rgba.reshape(h, w * 4)], axis=1).tobytes()

    def chunk(tag, body):
        return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "wb") as f:
        f.write(png)


def main(argv):
    flags = {a for a in argv if a.startswith("--")}
    args = [a for a in argv if not a.startswith("--")]
    if len(args) < 2 and "--list" not in flags or not args:
        print(__doc__)
        return 2
    rx = re.compile(args[0], re.I)
    out_dir = args[1] if len(args) > 1 else None
    main_c = Container(os.path.join(GAME_PAKS, "pakchunk0-Windows"))
    optional = None
    try:
        optional = Container(os.path.join(GAME_PAKS, "pakchunk0optional-Windows"))
    except Exception as e:  # the optional container only holds the largest mips of big textures
        print("note: optional container not readable (%s)" % e)

    done, skipped = 0, {}
    for path in sorted(main_c.paths):
        if not path.endswith(".uasset") or not rx.search(path):
            continue
        try:
            fmt, width, height, mips = parse_texture(main_c.read(path))
        except NotATexture:
            continue  # not a texture asset
        if mips is None:
            skipped[fmt] = skipped.get(fmt, 0) + 1
            continue
        if "--list" in flags:
            print("%-9s %5dx%-5d %s" % (fmt[3:], width, height, path))
            done += 1
            continue
        try:
            w, h, data = best_mip(path, mips, main_c, optional)
            rgba = decode(fmt, w, h, data)
        except Exception as e:
            skipped[str(e)] = skipped.get(str(e), 0) + 1
            continue
        rel = os.path.basename(path) if "--flat" in flags else path.split("/Content/", 1)[-1]
        write_png(os.path.join(out_dir, rel[:-7] + ".png"), rgba)
        done += 1
    print("%d texture(s) %s" % (done, "listed" if "--list" in flags else "exported to " + str(out_dir)))
    for reason, count in sorted(skipped.items()):
        print("skipped %d: %s" % (count, reason))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
