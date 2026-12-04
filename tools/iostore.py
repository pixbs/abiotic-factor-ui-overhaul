import struct, sys, os, re
PAK = os.path.join(os.environ.get("AF_PAKS", r"C:\Program Files (x86)\Steam\steamapps\common\AbioticFactor\AbioticFactor\Content\Paks"), "pakchunk0-Windows")
d = open(PAK + ".utoc", "rb").read()
(ver,) = struct.unpack_from("<B", d, 16)
hsz, n, nblk, blksz_e, ncm, cmlen, bsize, dirsz, nparts = struct.unpack_from("<9I", d, 20)
seeds, = struct.unpack_from("<I", d, 0x54)
nohash, = struct.unpack_from("<I", d, 0x60)
p = hsz
ids = p; p += 12 * n
offs = p; p += 10 * n
p += 4 * seeds + 4 * nohash
blks = p; p += 12 * nblk
p += ncm * cmlen
dirp = p
def fstr(b, p):
    (l,) = struct.unpack_from("<i", b, p); p += 4
    if l >= 0:
        s = b[p:p + l - 1].decode("utf8", "replace") if l else ""; p += l
    else:
        s = b[p:p - 2 * l - 2].decode("utf-16-le"); p += -2 * l
    return s, p
mount, q = fstr(d, dirp)
(nd,) = struct.unpack_from("<I", d, q); q += 4
dirs = [struct.unpack_from("<4I", d, q + 16 * i) for i in range(nd)]; q += 16 * nd
(nf,) = struct.unpack_from("<I", d, q); q += 4
files = [struct.unpack_from("<3I", d, q + 12 * i) for i in range(nf)]; q += 12 * nf
(ns,) = struct.unpack_from("<I", d, q); q += 4
strs = []
for i in range(ns):
    s, q = fstr(d, q); strs.append(s)
NONE = 0xFFFFFFFF
paths = {}
def walk(di, prefix):
    while di != NONE:
        name, child, sib, ff = dirs[di]
        pre = prefix + (strs[name] + "/" if name != NONE else "")
        f = ff
        while f != NONE:
            fn, nxt, ud = files[f]
            paths[pre + strs[fn]] = ud
            f = nxt
        walk(child, pre)
        di = sib
sys.setrecursionlimit(10000)
walk(0, "")
def read(idx):
    o = int.from_bytes(d[offs + 10 * idx: offs + 10 * idx + 5], "big")
    l = int.from_bytes(d[offs + 10 * idx + 5: offs + 10 * idx + 10], "big")
    out = b""
    b = o // bsize
    with open(PAK + ".ucas", "rb") as f:
        while len(out) < l:
            e = d[blks + 12 * b: blks + 12 * b + 12]
            po = int.from_bytes(e[0:5], "little"); cs = int.from_bytes(e[5:8], "little"); us = int.from_bytes(e[8:11], "little")
            assert e[11] == 0, "compressed"
            f.seek(po); out += f.read(cs); b += 1
    return out[:l]
def names(buf):
    i = buf.find(struct.pack("<Q", 0xC1640000), 0, 400)
    if i < 0: return []
    cnt, nbytes = struct.unpack_from("<II", buf, i - 8)
    p = i + 8 + 8 * cnt
    lens = []
    for k in range(cnt):
        h = struct.unpack_from(">H", buf, p + 2 * k)[0]; lens.append(h)
    p += 2 * cnt
    res = []
    for h in lens:
        if h & 0x8000:
            l = h & 0x7FFF; res.append(buf[p:p + 2 * l].decode("utf-16-le")); p += 2 * l
        else:
            res.append(buf[p:p + h].decode("latin1")); p += h
    return res
if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "find":
        rx = re.compile(sys.argv[2], re.I)
        for k in sorted(paths):
            if rx.search(k) and k.endswith(".uasset"): print(k)
    elif cmd == "names":
        for pat in sys.argv[2:]:
            rx = re.compile(pat, re.I)
            for k in sorted(paths):
                if rx.search(k):
                    print("=====", k)
                    print("\n".join(names(read(paths[k]))))
    elif cmd == "dump":
        rx = re.compile(sys.argv[2], re.I)
        for k in sorted(paths):
            if rx.search(k):
                open(os.path.join(sys.argv[3], os.path.basename(k)), "wb").write(read(paths[k])); print(k)
