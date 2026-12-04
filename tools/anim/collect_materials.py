"""
List every material / material instance / material function the UI references:
brush ResourceObjects and other properties in ui_source/**/*.t3d, and object constants in the
widget logic listings (ui_logic/cfg/<widget>.txt). Writes ui_anim/_materials/_list.txt (input
for ue_export_materials.py) and _referenced_by.json.
"""
import glob
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
OUT = os.path.join(ROOT, "ui_anim", "_materials")


def rt(p):
    raw = open(p, "rb").read()
    return raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("utf-8", "replace")


def rel(p, base):
    return os.path.relpath(p, base).replace(os.sep, "/")


def main():
    refs = {}
    src = os.path.join(ROOT, "ui_source")
    for p in glob.glob(os.path.join(src, "**", "*.t3d"), recursive=True):
        t = rt(p)
        for m in re.finditer(r"/Script/Engine\.(?:Material|MaterialInstanceConstant|MaterialInstanceDynamic|MaterialFunction)'\"?(/Game/[^'\"]+)\"?'", t):
            refs.setdefault(m.group(1), set()).add("ui_source/" + rel(p, src))
    cfg = os.path.join(ROOT, "ui_logic", "cfg")
    for p in glob.glob(os.path.join(cfg, "**", "*.txt"), recursive=True):
        r = rel(p, cfg)
        if not os.path.exists(os.path.join(src, r[:-4] + ".class.t3d")):
            continue
        t = open(p, encoding="utf-8", errors="replace").read()
        for m in re.finditer(r"import (/Game/\S*/(?:M|MI|MF)_[A-Za-z0-9_]+)->([A-Za-z0-9_]+)", t):
            refs.setdefault(m.group(1) + "." + m.group(2), set()).add("ui_logic/cfg/" + r)
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "_referenced_by.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump({k: sorted(v) for k, v in sorted(refs.items())}, fh, indent=1)
    with open(os.path.join(OUT, "_list.txt"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(sorted(refs)))
    print(len(refs))


if __name__ == "__main__":
    main()
