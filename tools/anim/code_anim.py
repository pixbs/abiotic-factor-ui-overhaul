"""
Catalogue animation done in blueprint code (not UWidgetAnimation) in every widget listing:
interpolation (FInterpTo, Lerp, ...), per-frame property writes reached from Tick, timers
(K2_SetTimerDelegate), Delay / RetriggerableDelay, material parameter writes.

    python -I tools/anim/code_anim.py      -> ui_anim/_code_driven.json

Argument names are from Engine/Classes/Kismet/KismetMathLibrary.h / KismetSystemLibrary.h (5.4.4,
read with `git show 5.4.4-release:<path>`) and UMG/Public/Components/Widget.h.
"""
import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import triggers as tr  # noqa: E402

SIG = {
    "FInterpTo": ["Current", "Target", "DeltaTime", "InterpSpeed"],
    "FInterpTo_Constant": ["Current", "Target", "DeltaTime", "InterpSpeed"],
    "RInterpTo": ["Current", "Target", "DeltaTime", "InterpSpeed"],
    "VInterpTo": ["Current", "Target", "DeltaTime", "InterpSpeed"],
    "Vector2DInterpTo": ["Current", "Target", "DeltaTime", "InterpSpeed"],
    "CInterpTo": ["Current", "Target", "DeltaTime", "InterpSpeed"],
    "FInterpEaseInOut": ["A", "B", "Alpha", "Exponent"],
    "Ease": ["A", "B", "Alpha", "EasingFunc", "BlendExp", "Steps"],
    "Lerp": ["A", "B", "Alpha"], "VLerp": ["A", "B", "Alpha"], "RLerp": ["A", "B", "Alpha", "bShortestPath"],
    "LinearColorLerp": ["A", "B", "Alpha"], "LinearColorLerpUsingHSV": ["A", "B", "Alpha"],
    "K2_SetTimerDelegate": ["Event", "Time", "bLooping", "bMaxOncePerFrame", "InitialStartDelay", "InitialStartDelayVariance"],
    "K2_SetTimer": ["Object", "FunctionName", "Time", "bLooping", "bMaxOncePerFrame", "InitialStartDelay", "InitialStartDelayVariance"],
    "K2_ClearAndInvalidateTimerHandle": ["WorldContext", "Handle"],
    "Delay": ["WorldContext", "Duration", "LatentInfo"],
    "RetriggerableDelay": ["WorldContext", "Duration", "LatentInfo"],
    "GetWorldDeltaSeconds": ["WorldContext"],
    "GetTimeSeconds": ["WorldContext"], "GetRealTimeSeconds": ["WorldContext"],
    "SetRenderOpacity": ["InOpacity"], "SetRenderScale": ["Scale"], "SetRenderTranslation": ["Translation"],
    "SetRenderTransformAngle": ["Angle"], "SetRenderShear": ["Shear"], "SetRenderTransform": ["InTransform"],
    "SetRenderTransformPivot": ["Pivot"],
    "SetScalarParameterValue": ["ParameterName", "Value"], "SetVectorParameterValue": ["ParameterName", "Value"],
    "SetPercent": ["InPercent"], "SetPosition": ["InPosition"], "SetScrollOffset": ["NewScrollOffset"],
    "SetColorAndOpacity": ["InColorAndOpacity"], "SetBrushTintColor": ["TintColor"],
    "Sin": ["A"], "Cos": ["A"], "DegSin": ["A"], "DegCos": ["A"],
}
INTERP = {"FInterpTo", "FInterpTo_Constant", "RInterpTo", "VInterpTo", "Vector2DInterpTo", "CInterpTo",
          "FInterpEaseInOut", "Ease", "Lerp", "VLerp", "RLerp", "LinearColorLerp", "LinearColorLerpUsingHSV", "Sin", "Cos", "DegSin", "DegCos"}
TIME = {"K2_SetTimerDelegate", "K2_SetTimer", "Delay", "RetriggerableDelay", "GetWorldDeltaSeconds", "GetTimeSeconds", "GetRealTimeSeconds"}


def analyse(path, rel):
    funcs = tr.parse_listing(path)
    locs = tr.collect_locals(funcs)
    reach = tr.reach_map(funcs)
    calls = tr.callers(funcs)
    uber_calls = {}
    for fname, f in funcs.items():
        if fname.startswith("ExecuteUbergraph_"):
            for off, b in f["blocks"].items():
                for s in b["stmts"]:
                    for n, _ in tr.walk(s):
                        cn = tr.call_name(n.text)
                        if cn and cn in funcs:
                            uber_calls.setdefault((fname, cn), set()).update(reach.get((fname, off), set()))
    delegates = tr.load_delegates(os.path.join(ROOT, "ui_source", rel + ".class.t3d"))
    out = []
    for fname, f in funcs.items():
        ctx = {"locals": locs.get(fname, {})}
        for off, b in sorted(f["blocks"].items()):
            lets = []
            for st in b["stmts"]:
                lt = tr.let_target(st)
                if lt:
                    lets.append((st.off, lt[0], lt[1]))
            ctx["block_lets"] = lets
            for s in b["stmts"]:
                ctx["before"] = s.off
                for n, parent in tr.walk(s):
                    cn = tr.call_name(n.text)
                    if not cn or cn not in SIG:
                        continue
                    entries = reach.get((fname, off), set()) if fname.startswith("ExecuteUbergraph_") else {fname}
                    roots = set()
                    for e in entries:
                        roots.update(tr.entry_chain(e, calls, uber_calls))
                    per_frame = any(r in ("Tick", "OnPaint") or r.startswith("Tick") for r in roots | entries)
                    kind = "interp" if cn in INTERP else "time" if cn in TIME else "property"
                    if kind == "property" and not per_frame:
                        continue  # one-shot property writes are layout state, not animation
                    target = tr.render(parent.kids[0], ctx) if parent is not None and parent.text.startswith("EX_Context") and parent.kids and parent.kids[-1] is n else "self"
                    args = [tr.render(k, ctx) for k in n.kids]
                    out.append({
                        "function": fname, "block": off, "offset": n.off, "call": cn, "kind": kind,
                        "target": target, "args": dict(zip(SIG[cn], args)) if len(args) <= len(SIG[cn]) else {"args": args},
                        "per_frame": per_frame,
                        "reached_from": sorted(tr.readable_event(e, delegates) for e in entries),
                        "root_entries": sorted(tr.readable_event(e, delegates) for e in roots),
                    })
    return out


def main():
    widgets = sorted(os.path.relpath(p, os.path.join(ROOT, "ui_source")).replace("\\", "/")[:-len(".class.t3d")]
                     for p in glob.glob(os.path.join(ROOT, "ui_source", "**", "*.class.t3d"), recursive=True))
    res = {}
    for w in widgets:
        p = os.path.join(ROOT, "ui_logic", "cfg", w + ".txt")
        if not os.path.exists(p):
            continue
        sites = analyse(p, w)
        if sites:
            res["/Game/" + w] = {"listing": "ui_logic/cfg/" + w + ".txt", "sites": sites}
    summary = {"widgets": len(res),
               "interp_sites": sum(1 for v in res.values() for s in v["sites"] if s["kind"] == "interp"),
               "timer_delay_sites": sum(1 for v in res.values() for s in v["sites"] if s["kind"] == "time"),
               "per_frame_sites": sum(1 for v in res.values() for s in v["sites"] if s["per_frame"])}
    with open(os.path.join(ROOT, "ui_anim", "_code_driven.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump({"summary": summary, "widgets": res}, fh, indent=1)
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
