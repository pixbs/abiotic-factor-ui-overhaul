import os, re, glob, collections, json, sys
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PAT = re.compile(r"->(FInterpTo|FInterpTo_Constant|FInterpEaseInOut|RInterpTo|VInterpTo|Vector2DInterpTo|Vector2DInterpTo_Constant|CInterpTo|Lerp|LinearColorLerp|LinearColorLerpUsingHSV|Ease|EaseFunction|VLerp|RLerp|FixedTurn|SetTimerByEvent|SetTimerByFunctionName|K2_SetTimer|K2_SetTimerDelegate|Delay|RetriggerableDelay|GetWorldDeltaSeconds|GetTimeSeconds|GetRealTimeSeconds|GetAudioTimeSeconds|SetRenderTransform|SetRenderTranslation|SetRenderScale|SetRenderTransformAngle|SetRenderShear|SetRenderOpacity|SetRenderTransformPivot|SetScalarParameterValue|SetVectorParameterValue|GetDynamicMaterial|CreateDynamicMaterialInstance|SetPercent|SetColorAndOpacity|SetBrushTintColor|SetDesiredSizeOverride|PlaySound2D|PlaySound|SpawnSound2D|SetPosition|SetOffsets|SetRenderTransformAngle|SetAngle|SetScrollOffset|ScrollWidgetIntoView|Sin|Cos|DegSin|DegCos)$", re.M)
widgets = {os.path.relpath(p, os.path.join(ROOT, "ui_source")).replace("\\", "/")[:-10] for p in glob.glob(os.path.join(ROOT, "ui_source", "**", "*.class.t3d"), recursive=True)}
tot = collections.Counter(); per = {}
for w in sorted(widgets):
    p = os.path.join(ROOT, "ui_logic", "cfg", w + ".txt")
    if not os.path.exists(p): continue
    txt = open(p, encoding="utf-8", errors="replace").read()
    funcs = re.findall(r"^FunctionExport (\S+)", txt, re.M)
    c = collections.Counter(m.group(1) for m in PAT.finditer(txt))
    if c:
        per[w] = {"calls": dict(c), "tick": [f for f in funcs if f in ("Tick", "OnPaint") or f.startswith("Tick")]}
        tot.update(c)
json.dump(per, open(sys.argv[1], "w"), indent=1)
print(tot.most_common())
print(len(per))
print([w for w, v in per.items() if v["tick"]])
