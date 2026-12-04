"""
Runs INSIDE the Abiotic Factor Mod Editor (Unreal's Python), started headless by run_ue_export_skills.ps1.
Read-only on the game and the editor. Writes into ABF_SKILLS_OUT:

  <Name>.json             data tables as the engine decodes them (UDataTableFunctionLibrary), rows in table order
  <Name>.defaults.t3d     Unreal's own text export of the class default object of a blueprint class
                          (what a freshly created object holds before any save game / code changes it)
  _result.json            what worked, what failed
"""
import json
import os
import traceback

import unreal

OUT = os.environ["ABF_SKILLS_OUT"]
os.makedirs(OUT, exist_ok=True)
result = {}

TABLES = {
    "DT_Skills": "/Game/Blueprints/DataTables/Customization/DT_Skills",
    "DT_SkillPerks": "/Game/Blueprints/DataTables/Customization/DT_SkillPerks",
    "DT_BuffsDebuffs": "/Game/Blueprints/DataTables/BuffsDebuffs/DT_BuffsDebuffs",
}
CLASSES = {
    "Abiotic_CharacterProgressionComponent": "/Game/Blueprints/Characters/Abiotic_CharacterProgressionComponent.Abiotic_CharacterProgressionComponent_C",
    "Abiotic_GameInstance": "/Game/Blueprints/Meta/Abiotic_GameInstance.Abiotic_GameInstance_C",
    "Abiotic_PlayerState": "/Game/Blueprints/Meta/Abiotic_PlayerState.Abiotic_PlayerState_C",
}
TABLES.clear()
CLASSES.clear()   # terminals agent: export only what is asked for, never rewrite the shared tables
EXTRA_TABLES = [x for x in os.environ.get("ABF_SKILLS_TABLES", "").split(";") if x]   # name=/Game/path
EXTRA_CLASSES = [x for x in os.environ.get("ABF_SKILLS_CLASSES", "").split(";") if x]
for x in EXTRA_TABLES:
    n, p = x.split("=")
    TABLES[n] = p
for x in EXTRA_CLASSES:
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
        for fn_name, ext in (("export_data_table_to_json_string", "json"),):
            try:
                res = getattr(lib, fn_name)(dt)
                text = res[1] if isinstance(res, tuple) else res
                if isinstance(res, tuple) and res and isinstance(res[0], bool) and not res[0]:
                    entry[ext] = "failed"
                    continue
                open(os.path.join(OUT, name + "." + ext), "w", encoding="utf-8").write(text)
                entry[ext] = len(text)
            except Exception:
                entry[ext] = "ERROR " + traceback.format_exc()
        try:
            entry["row_names"] = [str(x) for x in lib.get_data_table_row_names(dt)]
        except Exception:
            entry["row_names"] = "ERROR " + traceback.format_exc()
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

json.dump(result, open(os.path.join(OUT, "_result_terminals.json"), "w", encoding="utf-8"), indent=1)

# terminals agent: arbitrary objects by path (e.g. a blueprint component template "<Class>:<Component>_GEN_VARIABLE"), env ABF_TERMINALS_OBJECTS "Name=path;..."
objs = {}
for x in [x for x in os.environ.get("ABF_TERMINALS_OBJECTS", "").split(";") if x]:
    n, p = x.split("=", 1)
    try:
        o = unreal.load_object(None, p)
        objs[n] = {"loaded": bool(o), "t3d": export_t3d(o, os.path.join(OUT, n + ".obj.t3d")) if o else False}
    except Exception:
        objs[n] = "ERROR " + traceback.format_exc()
result["objects"] = objs
json.dump(result, open(os.path.join(OUT, "_result_terminals.json"), "w", encoding="utf-8"), indent=1)

# terminals agent: default values of C++ structs (what a table row holds for every property the table does not list), env ABF_TERMINALS_STRUCTS "A;B"
for name in [x for x in os.environ.get("ABF_TERMINALS_STRUCTS", "").split(";") if x]:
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
json.dump(result, open(os.path.join(OUT, "_result_terminals.json"), "w", encoding="utf-8"), indent=1)
