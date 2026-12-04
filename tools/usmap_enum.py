"""Prints the values of a C++ enum from ui_logic/Mappings.usmap, in order (index = the byte the bytecode compares with).

  python -I tools/usmap_enum.py EInventoryMode [EBuffSeverity ...]
"""
import os
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read_enums(path):
    b = open(path, "rb").read()
    magic, version = struct.unpack_from("<HB", b, 0)
    assert magic == 0x30C4, "not a usmap file"
    p = 3
    if version >= 1:                       # PackageVersioning
        (has,) = struct.unpack_from("<i", b, p)
        p += 4
        if has:
            p += 8                         # FPackageFileVersion
            (n,) = struct.unpack_from("<i", b, p)
            p += 4 + n * 20                # custom versions
            p += 4                         # net CL
    method, csize, dsize = struct.unpack_from("<BII", b, p)
    p += 9
    assert method == 0, "compressed usmap (method %d): decompress first" % method
    d = b[p:p + dsize]
    p = 0
    (count,) = struct.unpack_from("<I", d, p)
    p += 4
    names = []
    for _ in range(count):
        n = d[p]
        p += 1
        if version >= 2 and n == 255:      # LongFName
            (n,) = struct.unpack_from("<H", d, p)
            p += 2
        names.append(d[p:p + n].decode("utf8", "replace"))
        p += n
    (count,) = struct.unpack_from("<I", d, p)
    p += 4
    enums = {}
    for _ in range(count):
        (name,) = struct.unpack_from("<I", d, p)
        p += 4
        if version >= 3:                   # LargeEnums
            (n,) = struct.unpack_from("<H", d, p)
            p += 2
        else:
            n = d[p]
            p += 1
        enums[names[name]] = [names[i] for i in struct.unpack_from("<%dI" % n, d, p)]
        p += 4 * n
    return enums


if __name__ == "__main__":
    enums = read_enums(os.path.join(ROOT, "ui_logic", "Mappings.usmap"))
    for want in sys.argv[1:]:
        print(want, ":", ", ".join("%d %s" % (i, v) for i, v in enumerate(enums.get(want, ["<not found>"]))))
