"""
Runs INSIDE the Abiotic Factor Mod Editor (Unreal's Python), started headless by run_ue_export_settings.ps1.
Read-only on the game and the editor (copy of tools/ue_export_skills.py for the settings screens; own output
folder / file names so it never rewrites another agent's files).

  <Name>.json             data tables as the engine decodes them (UDataTableFunctionLibrary), rows in table order
  <Name>.defaults.t3d     Unreal's own text export of the class default object of a blueprint class
  _result_settings.json   what worked, what failed
"""
import json
import os
import traceback

import unreal

OUT = os.environ["ABF_SET_OUT"]
os.makedirs(OUT, exist_ok=True)
result = {}

TABLES = {}
CLASSES = {}
for x in [x for x in os.environ.get("ABF_SET_TABLES", "").split(";") if x]:
    n, p = x.split("=")
    TABLES[n] = p
for x in [x for x in os.environ.get("ABF_SET_CLASSES", "").split(";") if x]:
    n, p = x.split("=")
    CLASSES[n] = p


def export_t3d(obj, filename):
    task = unreal.AssetExportTask()
    task.set_editor_property("object", obj)
    task.set_editor_property("filename", filename)
    task.set_editor_property("automated", True)
    task.set_editor_property("prompt", False)
    task.set_editor_property("replace_identical", True)
    task.set_editor_property("exporter", unreal.ObjectExporterT3D())
    return bool(unreal.Exporter.run_asset_export_task(task))


for name, path in TABLES.items():
    try:
        dt = unreal.load_asset(path)
        entry = {"loaded": bool(dt)}
        lib = unreal.DataTableFunctionLibrary
        try:
            res = lib.export_data_table_to_json_string(dt)
            text = res[1] if isinstance(res, tuple) else res
            if isinstance(res, tuple) and res and isinstance(res[0], bool) and not res[0]:
                entry["json"] = "failed"
            else:
                open(os.path.join(OUT, name + ".json"), "w", encoding="utf-8").write(text)
                entry["json"] = len(text)
        except Exception:
            entry["json"] = "ERROR " + traceback.format_exc()
        try:
            entry["row_names"] = [str(x) for x in lib.get_data_table_row_names(dt)]
        except Exception:
            entry["row_names"] = "ERROR " + traceback.format_exc()
        try:
            entry["row_struct"] = str(dt.get_editor_property("row_struct"))
        except Exception:
            entry["row_struct"] = "ERROR " + traceback.format_exc()
        result[name] = entry
    except Exception:
        result[name] = "ERROR " + traceback.format_exc()

for name, path in CLASSES.items():
    try:
        cls = unreal.load_object(None, path)
        entry = {"loaded": bool(cls)}
        if cls:
            entry["defaults"] = export_t3d(unreal.get_default_object(cls), os.path.join(OUT, name + ".defaults.t3d"))
        result[name] = entry
    except Exception:
        result[name] = "ERROR " + traceback.format_exc()

# default values of C++ structs (what a row holds for every property the table does not list)
STRUCTS = [x for x in os.environ.get("ABF_SET_STRUCTS", "").split(";") if x]
for name in STRUCTS:
    try:
        obj = getattr(unreal, name)()
        entry = {}
        for prop in dir(obj):
            if prop.startswith("_") or callable(getattr(obj, prop, None)):
                continue
            try:
                entry[prop] = str(getattr(obj, prop))
            except Exception as error:
                entry[prop] = "ERROR %r" % error
        result["struct_" + name] = entry
    except Exception:
        result["struct_" + name] = "ERROR " + traceback.format_exc()

json.dump(result, open(os.path.join(OUT, "_result_settings.json"), "w", encoding="utf-8"), indent=1)
