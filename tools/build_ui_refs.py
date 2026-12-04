"""
Indexes every asset the game's UI definitions refer to, and exports the textures.

    python -I tools/build_ui_refs.py

Reads ui_source/*.t3d (Unreal's own export, made by tools/ue_export_widgets.py) and writes:
    ui_source/_references.json   asset path -> { class, used_by: [widgets] }, grouped by kind
    extracted/...                PNG of every referenced texture not exported yet

Read-only on the game files.
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = os.path.join(ROOT, "ui_source")
OUT = os.path.join(ROOT, "extracted")

sys.path.insert(0, HERE)
import extract_textures as et  # noqa: E402

REF = re.compile(r"\"?(/Script/[A-Za-z0-9_]+\.[A-Za-z0-9_]+)'(/(?:Game|Engine)/[^'\":]+)'")


def main():
    refs = {}
    for folder, _dirs, files in os.walk(SRC):
        for name in files:
            if not name.endswith(".class.t3d"):
                continue
            path = os.path.join(folder, name)
            widget = "/Game/" + os.path.relpath(path, SRC).replace(os.sep, "/")[:-len(".class.t3d")]
            raw = open(path, "rb").read()
            text = raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("utf-8", "replace")
            for cls, asset in REF.findall(text):
                package = asset.split(".")[0]
                if package == widget:
                    continue
                entry = refs.setdefault(asset, {"class": cls.rsplit(".", 1)[-1], "used_by": set()})
                entry["used_by"].add(widget)

    by_kind = {}
    for asset, entry in refs.items():
        by_kind.setdefault(entry["class"], {})[asset] = sorted(entry["used_by"])
    json.dump({k: by_kind[k] for k in sorted(by_kind)}, open(os.path.join(SRC, "_references.json"), "w", encoding="utf-8"), indent=1)
    print("referenced assets by kind:", {k: len(v) for k, v in sorted(by_kind.items(), key=lambda kv: -len(kv[1]))})

    main_c = et.Container(os.path.join(et.GAME_PAKS, "pakchunk0-Windows"))
    optional = None
    try:
        optional = et.Container(os.path.join(et.GAME_PAKS, "pakchunk0optional-Windows"))
    except Exception:
        pass
    done = present = missing = 0
    problems = {}
    for asset in sorted(by_kind.get("Texture2D", {})):
        package = asset.split(".")[0]
        if not package.startswith("/Game/"):
            continue
        rel = package[len("/Game/"):]
        target = os.path.join(OUT, rel.replace("/", os.sep) + ".png")
        if os.path.exists(target):
            present += 1
            continue
        path = "AbioticFactor/Content/" + rel + ".uasset"
        if path not in main_c.paths:
            missing += 1
            problems.setdefault("not in the game's files", []).append(package)
            continue
        try:
            fmt, _w, _h, mips = et.parse_texture(main_c.read(path))
            if mips is None:
                raise et.NotATexture("format %s not supported" % fmt)
            w, h, data = et.best_mip(path, mips, main_c, optional)
            et.write_png(target, et.decode(fmt, w, h, data))
            done += 1
        except Exception as e:
            problems.setdefault(str(e), []).append(package)
    print("textures: %d already exported, %d exported now, %d not found" % (present, done, missing))
    for reason, items in problems.items():
        print("  %s: %d (e.g. %s)" % (reason, len(items), items[0]))
    json.dump(problems, open(os.path.join(SRC, "_texture_problems.json"), "w", encoding="utf-8"), indent=1)


if __name__ == "__main__":
    main()
