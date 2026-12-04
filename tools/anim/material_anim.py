"""
Summarise the exported UI materials (ui_anim/_materials/**/*.t3d, made by run_ue_export_materials.ps1):
per material its expressions with their non-default properties, the input links between them, the
parameters, and whether the graph is time-driven (MaterialExpressionTime / Panner / Rotator /
FlipBook function / Sine...). Writes ui_anim/_materials/_summary.json.

    python -I tools/anim/material_anim.py [material name to print]
"""
import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.dirname(HERE))
import extract_animations as ea  # noqa: E402

MAT = os.path.join(ROOT, "ui_anim", "_materials")
TIME_EXPR = {"Time", "Panner", "Rotator", "RealTime", "Sine", "Cosine", "Frac", "Fmod"}


def summarise(path):
    objs = ea.parse_t3d(ea.read_text(path))
    root = None
    exprs = {}
    for p, o in objs.items():
        cls = (o["class"] or "").split(".")[-1]
        if cls in ("Material", "MaterialFunction", "MaterialInstanceConstant", "MaterialFunctionInstance") and ":" not in p:
            root = o
        elif cls.startswith("MaterialExpression"):
            exprs[o["name"]] = {"class": cls[len("MaterialExpression"):], "props": o["props"]}
    time_driven = sorted({e["class"] for e in exprs.values() if e["class"] in TIME_EXPR})
    funcs = sorted({re.search(r"'([^']+)'", e["props"].get("MaterialFunction", "''")).group(1)
                    for e in exprs.values() if e["class"] == "MaterialFunctionCall" and "'" in e["props"].get("MaterialFunction", "")})
    params = {e["props"].get("ParameterName", n): {"class": e["class"], "default": e["props"].get("DefaultValue", e["props"].get("Texture"))}
              for n, e in exprs.items() if "Parameter" in e["class"]}
    rp = root["props"] if root else {}
    return {
        "class": (root["class"] or "").split(".")[-1] if root else None,
        "material_domain": rp.get("MaterialDomain"), "blend_mode": rp.get("BlendMode"),
        "parent": rp.get("Parent"),
        "scalar_parameter_values": rp.get("ScalarParameterValues"),
        "vector_parameter_values": rp.get("VectorParameterValues"),
        "texture_parameter_values": rp.get("TextureParameterValues"),
        "time_expressions": time_driven, "functions": funcs, "parameters": params,
        "expressions": exprs,
    }


def main():
    out = {}
    for p in sorted(glob.glob(os.path.join(MAT, "**", "*.t3d"), recursive=True)):
        key = os.path.relpath(p, MAT).replace(os.sep, "/")[:-4]
        out[key] = summarise(p)
    # time-driven through a function call
    for k, v in out.items():
        via = []
        for f in v["functions"]:
            fk = f.split(".")[0]
            fk = fk[len("/Game/"):] if fk.startswith("/Game/") else "_" + fk.strip("/")
            if out.get(fk, {}).get("time_expressions"):
                via.append(f)
        v["time_via_functions"] = via
    with open(os.path.join(MAT, "_summary.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(out, fh, indent=1)
    if len(sys.argv) > 1:
        for k, v in out.items():
            if k.endswith(sys.argv[1]):
                for n, e in sorted(v["expressions"].items()):
                    print(n, e["class"], {a: b for a, b in e["props"].items() if a not in ("MaterialExpressionGuid", "MaterialExpressionEditorX", "MaterialExpressionEditorY", "Material", "Function")})
                print({a: b for a, b in v.items() if a != "expressions"})


if __name__ == "__main__":
    main()
