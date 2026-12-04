"""
Runs INSIDE the Abiotic Factor Mod Editor (Unreal's Python), started headless by run_ue_export_character.ps1.
Read-only. Same as tools/ue_export_skills.py but exports ONLY what the character-creation screens need and writes
_result_character.json (so it does not touch files other agents wrote).

  <Name>.json             data tables as the engine decodes them, rows in table order
  <Name>.defaults.t3d     Unreal's text export of the class default object of a blueprint class
"""
import json
import os
import traceback

import unreal

OUT = os.environ["ABF_CHAR_OUT"]
os.makedirs(OUT, exist_ok=True)
result = {}

DT = "/Game/Blueprints/DataTables/"
CU = DT + "Customization/"
TABLES = {
    "DT_SandboxOptions": DT + "DT_SandboxOptions",
    "DT_UIPopups": DT + "DT_UIPopups",
    "DT_CustomizationPresets": CU + "DT_CustomizationPresets",
    "DT_TextureVariants": CU + "DT_TextureVariants",
}
for n in ("Beards", "Belt", "FannyPacks", "HairColor", "HairStyle", "Head", "HeadAccessory", "IDCard", "Labcoats", "LowerBody",
          "Makeup", "ShirtColor", "Shoes", "Tie", "UpperBody", "Watch"):
    TABLES["DT_Customization_" + n] = CU + "DT_Customization_" + n
CLASSES = {
    "Abiotic_CustomizationSave": "/Game/Blueprints/Saves/Abiotic_CustomizationSave.Abiotic_CustomizationSave_C",
    "Abiotic_PlayerCharacter": "/Game/Blueprints/Characters/Abiotic_PlayerCharacter.Abiotic_PlayerCharacter_C",
    "HumanCustomizationComponent": "/Game/Blueprints/Characters/HumanCustomizationComponent.HumanCustomizationComponent_C",
}
for x in [x for x in os.environ.get("ABF_CHAR_TABLES", "").split(";") if x]:
    n, p = x.split("=")
    TABLES[n] = p
for x in [x for x in os.environ.get("ABF_CHAR_CLASSES", "").split(";") if x]:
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
    target = os.path.join(OUT, name + ".json")
    if os.path.exists(target):   # shared folder: never rewrite what is already there
        result[name] = "exists, kept"
        continue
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
                open(target, "w", encoding="utf-8").write(text)
                entry["json"] = len(text)
        except Exception:
            entry["json"] = "ERROR " + traceback.format_exc()
        try:
            entry["row_names"] = [str(x) for x in lib.get_data_table_row_names(dt)]
        except Exception:
            entry["row_names"] = "ERROR " + traceback.format_exc()
        result[name] = entry
    except Exception:
        result[name] = "ERROR " + traceback.format_exc()

for name, path in CLASSES.items():
    target = os.path.join(OUT, name + ".defaults.t3d")
    if os.path.exists(target):
        result[name] = "exists, kept"
        continue
    try:
        cls = unreal.load_object(None, path)
        entry = {"loaded": bool(cls)}
        if cls:
            entry["defaults"] = export_t3d(unreal.get_default_object(cls), target)
        result[name] = entry
    except Exception:
        result[name] = "ERROR " + traceback.format_exc()

json.dump(result, open(os.path.join(OUT, "_result_character.json"), "w", encoding="utf-8"), indent=1)

# ---- materials (the material graph as Unreal's text export; the generator draws a brush that names a material only when its graph is simple)
MATERIALS = {"M_icon_selected_glow": "/Game/Textures/GUI/M_icon_selected_glow"}
for x in [x for x in os.environ.get("ABF_CHAR_MATERIALS", "").split(";") if x]:
    n, p = x.split("=")
    MATERIALS[n] = p
mres = {}
for name, path in MATERIALS.items():
    target = os.path.join(os.path.dirname(OUT), "_data", "_material_" + name + ".t3d") if False else os.path.join(OUT, "_material_" + name + ".t3d")
    if os.path.exists(target):
        mres[name] = "exists, kept"
        continue
    try:
        obj = unreal.load_asset(path)
        mres[name] = {"loaded": bool(obj), "t3d": export_t3d(obj, target) if obj else False}
    except Exception:
        mres[name] = "ERROR " + traceback.format_exc()
result["_materials"] = mres
json.dump(result, open(os.path.join(OUT, "_result_character.json"), "w", encoding="utf-8"), indent=1)
