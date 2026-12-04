"""
Runs INSIDE the Abiotic Factor Mod Editor (started headless by run_export.ps1). Read-only on the game and the editor.
Exports only the tables / classes named in the environment (ABF_SKILLS_TABLES = "Name=/Game/path;...", ABF_SKILLS_CLASSES):
  <Name>.json           data table as the engine decodes it (UDataTableFunctionLibrary.export_data_table_to_json_string), rows in table order
  <Name>.defaults.t3d   Unreal's text export of the class default object
  _result.json          what worked, what failed
"""
import json
import os
import traceback

import unreal

OUT = os.environ["ABF_SKILLS_OUT"]
os.makedirs(OUT, exist_ok=True)
result = {}
TABLES, CLASSES = {}, {}
for x in [x for x in os.environ.get("ABF_SKILLS_TABLES", "").split(";") if x]:
    n, p = x.split("=")
    TABLES[n] = p
for x in [x for x in os.environ.get("ABF_SKILLS_CLASSES", "").split(";") if x]:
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
            entry["rows"] = len(lib.get_data_table_row_names(dt))
        except Exception:
            entry["rows"] = "ERROR " + traceback.format_exc()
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

json.dump(result, open(os.path.join(OUT, "_result.json"), "w", encoding="utf-8"), indent=1)
