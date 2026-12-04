"""
Markdown tables of all widget animations (from ui_anim/**.json incl. triggers) and of the code-driven
animation (ui_anim/_code_driven.json), for UI_ANIMATIONS.md.

    python -I tools/anim/make_tables.py > <file>
"""
import glob
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
ANIM = os.path.join(ROOT, "ui_anim")


def short(v):
    if isinstance(v, float):
        s = ("%.3f" % v).rstrip("0").rstrip(".")
        return "0" if s == "-0" else s
    return str(v)


def describe(a):
    parts = []
    tps = a["tick_resolution"][0] / a["tick_resolution"][1]
    for t in a["tracks"]:
        chans = []
        for s in t["sections"]:
            for cn, c in s["channels"].items():
                if not c["has_data"] or not c["keys"]:
                    continue
                vals = [k.get("value_name") or short(k["value"]) for k in c["keys"]]
                dedup = [v for i, v in enumerate(vals) if i == 0 or v != vals[i - 1]]
                t0, t1 = c["keys"][0]["seconds"], c["keys"][-1]["seconds"]
                span = "" if len(c["keys"]) == 1 else " (%s-%s s)" % (short(t0), short(t1))
                interp = {k["interp"] for k in c["keys"][:-1]}
                mode = "" if interp <= {"RCIM_Cubic"} else " [" + ",".join(sorted(i.replace("RCIM_", "").split(" ")[0] for i in interp)) + "]"
                label = "" if cn == "value" else cn + " "
                chans.append("%s%s%s%s" % (label, " → ".join(dedup), span, mode))
        if not chans:
            continue
        prop = t["property_path"] or "?"
        prop = {"RenderOpacity": "opacity", "RenderTransform": "transform", "LayoutData.Offsets": "slot offsets",
                "ColorAndOpacity": "colour", "Visibility": "visibility"}.get(prop, prop)
        parts.append("**%s** %s: %s" % (t["widget"], prop, "; ".join(chans)))
    return "<br>".join(parts) if parts else "(no tracks)"


def trig(a):
    plays, other = [], []
    for t in a.get("triggers", []):
        c = t["call"]
        ev = ", ".join(t["root_entries"][:3]) + (" …" if len(t["root_entries"]) > 3 else "")
        where = "" if t["blueprint"] == a.get("_owner") else " (from %s)" % t["blueprint"].split("/")[-1]
        if c in ("PlayAnimation", "PlayAnimationForward", "PlayAnimationReverse", "CreatePlayAnimationProxyObject", "TryPlayWidgetAnimation", "PlayAnimationTimeRange"):
            ar = t["args"]
            mode = ar.get("PlayMode", "Forward" if c != "PlayAnimationReverse" else "Reverse")
            extra = []
            sp = ar.get("PlaybackSpeed", "1")
            if c == "TryPlayWidgetAnimation":
                extra.append("endless, restore state (helper)")
                sp = "1"
            if sp not in ("1", "1.0"):
                extra.append("×" + sp)
            lp = ar.get("NumLoopsToPlay", "1")
            if lp not in ("1",):
                extra.append("loops " + ("∞" if lp == "0" else lp))
            st = ar.get("StartAtTime", "0")
            if st not in ("0", "0.0"):
                extra.append("start " + (st if len(st) < 40 else "computed"))
            if ar.get("bRestoreState") == "true":
                extra.append("restore")
            plays.append("%s%s ← %s%s" % (mode, (" " + " ".join(extra)) if extra else "", ev, where))
        elif c in ("StopAnimation", "PauseAnimation", "ReverseAnimation", "SetPlaybackSpeed", "SetAnimationCurrentTime", "SetNumLoopsToPlay"):
            other.append("%s ← %s%s" % (c.replace("Animation", ""), ev, where))
    seen, out = set(), []
    for x in plays + other:
        if x not in seen:
            seen.add(x)
            out.append(x)
    return "<br>".join(out) if out else "never played by any listing"


def main():
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    groups = {}
    for f in sorted(glob.glob(os.path.join(ANIM, "**", "*.json"), recursive=True)):
        b = os.path.basename(f)
        if b.startswith("_") or os.sep + "_" in os.path.relpath(f, ANIM):
            continue
        d = json.load(open(f, encoding="utf-8"))
        g = "/".join(d["widget"].split("/")[2:-1])
        groups.setdefault(g, []).append(d)
    for g in sorted(groups):
        print("\n### %s\n" % g)
        print("| Widget | Animation | Length | What it does (keys, from data) | Triggered by (listing) |")
        print("|---|---|---|---|---|")
        for d in groups[g]:
            for a in d["animations"]:
                a["_owner"] = d["widget"]
                print("| %s | %s | %s s | %s | %s |" % (d["widget"].split("/")[-1], a["name"], short(a["duration_seconds"]),
                                                       describe(a).replace("|", "/"), trig(a).replace("|", "/")))


if __name__ == "__main__":
    main()
