"""
Runs INSIDE the Abiotic Factor Mod Editor (Unreal's Python), started headless by
run_ue_export_materials.ps1. Read-only on the game and the editor.

Exports Unreal's own T3D text of every material / material instance listed in ABF_MAT_LIST
(one object path per line), plus - transitively - the parent of every material instance and
every material function referenced by an exported material, into ABF_MAT_OUT/<package path>.t3d.
Writes ABF_MAT_OUT/_result.json.
"""
import json
import os
import re
import traceback

import unreal

OUT = os.environ["ABF_MAT_OUT"]
LIST = os.environ["ABF_MAT_LIST"]
os.makedirs(OUT, exist_ok=True)


def export_t3d(obj, filename):
    os.makedirs(os.path.dirname(filename), exist_ok=True)
    task = unreal.AssetExportTask()
    task.set_editor_property("object", obj)
    task.set_editor_property("filename", filename)
    task.set_editor_property("automated", True)
    task.set_editor_property("prompt", False)
    task.set_editor_property("replace_identical", True)
    task.set_editor_property("exporter", unreal.ObjectExporterT3D())
    return bool(unreal.Exporter.run_asset_export_task(task))


def main():
    todo = [l.strip() for l in open(LIST, encoding="utf-8") if l.strip()]
    done, result = set(), {}
    while todo:
        path = todo.pop(0)
        if path in done:
            continue
        done.add(path)
        try:
            obj = unreal.load_object(None, path)
            if obj is None:
                result[path] = "not found"
                continue
            pkg = path.split(".")[0]
            sub = pkg[len("/Game/"):] if pkg.startswith("/Game/") else "_" + pkg.strip("/")
            fn = os.path.join(OUT, sub.replace("/", os.sep) + ".t3d")
            ok = export_t3d(obj, fn)
            info = {"class": obj.get_class().get_name(), "exported": ok, "file": fn}
            if isinstance(obj, unreal.MaterialInstance):
                parent = obj.get_editor_property("parent")
                if parent:
                    info["parent"] = parent.get_path_name()
                    todo.append(parent.get_path_name())
            if ok and os.path.exists(fn):
                raw = open(fn, "rb").read()
                txt = raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("utf-8", "replace")
                for m in re.finditer(r"/Script/Engine\.(?:MaterialFunction|MaterialFunctionInstance|Material|MaterialInstanceConstant)'\"?(/Game/[^'\"]+|/Engine/[^'\"]+)\"?'", txt):
                    if m.group(1) not in done:
                        todo.append(m.group(1))
            result[path] = info
        except Exception:
            result[path] = traceback.format_exc()
    with open(os.path.join(OUT, "_result.json"), "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=1)


main()
