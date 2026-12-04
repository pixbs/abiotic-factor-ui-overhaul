"""
Extract loose files (fonts etc.) from the game's legacy .pak (pak version 8-11, unencrypted). Game folder: env AF_PAKS.

    python -I tools/pak_extract.py <regex> <out_dir> [--list] [--tree]

--tree  keep the pak's folders (default: flat, same-named files overwrite each other)
"""
import os, re, struct, sys, zlib

PAK = os.path.join(os.environ.get("AF_PAKS", r"C:\Program Files (x86)\Steam\steamapps\common\AbioticFactor\AbioticFactor\Content\Paks"), "pakchunk0-Windows.pak")

def fstr(b, p):
    (l,) = struct.unpack_from("<i", b, p); p += 4
    if l >= 0:
        s = b[p:p + l - 1].decode("utf8", "replace") if l else ""; p += l
    else:
        s = b[p:p - 2 * l - 2].decode("utf-16-le"); p += -2 * l
    return s, p

def read_index(f):
    f.seek(0, 2); size = f.tell()
    for footer in (221, 222, 225, 189, 205):
        f.seek(size - footer); tail = f.read(footer)
        pos = tail.find(struct.pack("<I", 0x5A6F12E1))
        if pos >= 0:
            version, index_offset, index_size = struct.unpack_from("<IQQ", tail, pos + 4)
            break
    else:
        raise SystemExit("pak footer not found")
    f.seek(index_offset); idx = f.read(index_size)
    mount, p = fstr(idx, 0)
    (count,) = struct.unpack_from("<I", idx, p); p += 4
    p += 8  # path hash seed
    (has_phi,) = struct.unpack_from("<I", idx, p); p += 4
    if has_phi: p += 8 + 8 + 20
    (has_fdi,) = struct.unpack_from("<I", idx, p); p += 4
    fdi_off, fdi_size = struct.unpack_from("<QQ", idx, p); p += 16 + 20
    (enc_size,) = struct.unpack_from("<I", idx, p); p += 4
    encoded = idx[p:p + enc_size]
    f.seek(fdi_off); fdi = f.read(fdi_size)
    files = {}
    (ndirs,) = struct.unpack_from("<I", fdi, 0); q = 4
    for _ in range(ndirs):
        d, q = fstr(fdi, q)
        (nf,) = struct.unpack_from("<I", fdi, q); q += 4
        for _ in range(nf):
            name, q = fstr(fdi, q)
            (off,) = struct.unpack_from("<i", fdi, q); q += 4
            files[(d + name).lstrip("/")] = off
    return version, mount, encoded, files

def decode_entry(enc, off):
    (flags,) = struct.unpack_from("<I", enc, off); p = off + 4
    block_size = flags & 0x3f
    nblocks = (flags >> 6) & 0xffff
    encrypted = (flags >> 22) & 1
    method = (flags >> 23) & 0x3f
    size32 = (flags >> 29) & 1; usize32 = (flags >> 30) & 1; off32 = (flags >> 31) & 1
    if block_size == 0x3f:
        (block_size,) = struct.unpack_from("<I", enc, p); p += 4
    else:
        block_size <<= 11
    def rd(is32):
        nonlocal p
        if is32:
            (v,) = struct.unpack_from("<I", enc, p); p += 4
        else:
            (v,) = struct.unpack_from("<Q", enc, p); p += 8
        return v
    offset = rd(off32); usize = rd(usize32)
    csize = rd(size32) if method else usize
    return offset, csize, usize, method, encrypted, nblocks

def main(argv):
    flags = {a for a in argv if a.startswith("--")}; args = [a for a in argv if not a.startswith("--")]
    rx = re.compile(args[0], re.I)
    with open(PAK, "rb") as f:
        version, mount, enc, files = read_index(f)
        print("pak version", version, "mount", mount, len(files), "files")
        for name in sorted(files):
            if not rx.search(name): continue
            if files[name] < 0: print("skip (not encoded)", name); continue
            offset, csize, usize, method, encrypted, nblocks = decode_entry(enc, files[name])
            print("%10d %s%s" % (usize, name, " [compressed]" if method else ""))
            if "--list" in flags: continue
            if method or encrypted: print("   not extracted (compressed/encrypted)"); continue
            # each file is preceded by a copy of its header: offset(8) size(8) usize(8) method(4) sha1(20) [blocks] flags(1) blocksize(4)
            f.seek(offset + 8 + 8 + 8 + 4 + 20 + 1 + 4)
            data = f.read(usize)
            out = os.path.join(args[1], name if "--tree" in flags else os.path.basename(name))
            os.makedirs(os.path.dirname(out), exist_ok=True)
            open(out, "wb").write(data)

if __name__ == "__main__":
    main(sys.argv[1:])
