"""
Runs INSIDE the Abiotic Factor Mod Editor (Unreal's Python). Started headless by
tools/dump_widgets.ps1.

Writes Unreal's OWN text export (T3D, the format the engine uses for copy/paste)
of every widget blueprint the game ships. This is the complete definition, not a
selection: every property that differs from the class default, for every element,
every slot, every style / brush / font, plus bindings and animations.

    <out>/<asset path>.class.t3d      the widget blueprint class: WidgetTree with all
                                      elements and slots, bindings, animations, functions list
    <out>/<asset path>.defaults.t3d   default values of the blueprint's own variables
    <out>/_engine_defaults/<Class>.t3d  default values of each engine widget / slot class
                                        used (what a property is when the export omits it)
    <out>/_export_index.json

Read-only on the game and the editor.
Environment: ABF_EXPORT_OUT (required), ABF_DUMP_FILTER (optional regex).
"""
import json
import os
import re
import traceback

import unreal

OUT = os.environ["ABF_EXPORT_OUT"]
FILTER = os.environ.get("ABF_DUMP_FILTER", "")


def export(obj, filename):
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
    os.makedirs(OUT, exist_ok=True)
    registry = unreal.AssetRegistryHelpers.get_asset_registry()
    rx = re.compile(FILTER, re.I) if FILTER else None
    targets = []
    for data in registry.get_all_assets():
        if str(data.asset_class_path.asset_name) not in ("WidgetBlueprintGeneratedClass", "WidgetBlueprint"):
            continue
        package = str(data.package_name)
        if not package.startswith("/Game/") or (rx and not rx.search(package)):
            continue
        name = str(data.asset_name)
        targets.append((package, name if name.endswith("_C") else name + "_C"))
    targets.sort()

    index, failed = [], []
    owners = set()
    for package, class_name in targets:
        try:
            cls = unreal.load_object(None, "%s.%s" % (package, class_name))
            if not cls:
                failed.append({"asset": package, "error": "class did not load"})
                continue
            base = os.path.join(OUT, package[len("/Game/"):].replace("/", os.sep))
            ok_class = export(cls, base + ".class.t3d")
            ok_defaults = export(unreal.get_default_object(cls), base + ".defaults.t3d")
            owners.add("%s.%s" % (package, class_name))
            index.append({"asset": package, "class": ok_class, "defaults": ok_defaults})
        except Exception:
            failed.append({"asset": package, "error": traceback.format_exc()})

    # Defaults of every engine class that appears as an element or a slot.
    native = {}
    for cls_type in (unreal.Widget, unreal.PanelSlot):
        for obj in unreal.ObjectIterator(cls_type):
            try:
                path = obj.get_path_name()
                marker = path.find(":WidgetTree.")
                if marker < 0 or path[:marker] not in owners:
                    continue
                cls = obj.get_class()
                cls_path = cls.get_path_name()
                if cls_path.startswith("/Script/"):
                    native[cls_path] = cls
            except Exception:
                continue
    exported_native = []
    for cls_path in sorted(native):
        try:
            name = cls_path.rsplit(".", 1)[-1]
            if export(unreal.get_default_object(native[cls_path]), os.path.join(OUT, "_engine_defaults", name + ".t3d")):
                exported_native.append(cls_path)
        except Exception:
            failed.append({"asset": cls_path, "error": traceback.format_exc()})

    with open(os.path.join(OUT, "_export_index.json"), "w", encoding="utf-8") as f:
        json.dump({"engine": unreal.SystemLibrary.get_engine_version(), "widgets": index,
                   "engine_defaults": exported_native, "failed": failed}, f, indent=1)


try:
    main()
except Exception:
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "_error.txt"), "w", encoding="utf-8") as f:
        f.write(traceback.format_exc())
    raise
