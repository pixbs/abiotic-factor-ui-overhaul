"""
Extract every UMG widget animation (UWidgetAnimation + its UMovieScene) from the game's own
T3D exports in ui_source/**/*.class.t3d and write

    ui_anim/<widget path>.json   one file per widget blueprint that has animations
    ui_anim/_index.json          summary of all animations (+ counts)

    python -I tools/extract_animations.py [--triggers]

Lossless with respect to the export: every key of every channel is written with its frame
number (tick resolution), seconds, display-rate frame, value, interpolation mode, tangent mode,
tangents (per tick and per second), tangent weights and weight mode, plus channel extrapolation
and default values, section range, easing, completion mode, the widget binding and the raw
property strings of every MovieScene object.

How omitted values are filled (ExportText writes only what differs from the default):
  * array elements of struct type (FMovieSceneFloatValue, FFrameNumber, ...) are diffed against
    the struct's own constructor defaults: CoreUObject/Private/UObject/PropertyArray.cpp
    FArrayProperty::ExportTextInnerItem (lines 852-898). So `()` = Value 0, RCIM_Cubic,
    RCTM_Auto, tangents 0, weights 0, RCTWM_WeightedNone (MovieScene/Public/Channels/
    MovieSceneFloatChannel.h FMovieSceneFloatValue(), MovieSceneCurveChannelCommon.h
    FMovieSceneTangentData()).
  * other properties are diffed against the archetype (class default object):
    channel PreInfinityExtrap / PostInfinityExtrap = RCCE_Constant, DefaultValue 0,
    bHasDefaultValue False (FMovieSceneFloatChannel()); channel / movie scene TickResolution =
    FFrameRate() = 60000/1 (Core/Public/Misc/FrameRate.h); DisplayRate denominator 1;
    section EvalOptions.CompletionMode = ProjectDefault (section constructors), resolved through
    UMovieSceneSequence::DefaultCompletionMode which for UWidgetAnimation is KeepState (see
    UI_ANIMATIONS.md, "Completion mode").

Trigger analysis (which blueprint code plays each animation) is added by
tools/anim/triggers.py when --triggers is given (needs ui_logic/cfg/**).
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = os.path.join(ROOT, "ui_source")
OUT = os.path.join(ROOT, "ui_anim")

DEFAULT_TICK = (60000, 1)


def read_text(path):
    raw = open(path, "rb").read()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16")
    return raw.decode("utf-8", "replace")


# ----------------------------------------------------------------------------------------------
# T3D value parser
# ----------------------------------------------------------------------------------------------
class ValueParser:
    """Parses Unreal ExportText values: (A=1,B=(..)), ((),(..)) arrays, "strings",
    Class'path' references, bare tokens such as Inclusive:0:Exclusive:21001."""

    IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(\(\d+\))?=")

    def __init__(self, s):
        self.s, self.i = s, 0

    def parse(self):
        v = self.value()
        return v

    def peek(self):
        return self.s[self.i] if self.i < len(self.s) else ""

    def value(self):
        c = self.peek()
        if c == "(":
            return self.group()
        if c == '"':
            return self.string()
        return self.token()

    def string(self):
        assert self.s[self.i] == '"'
        self.i += 1
        out = []
        while self.i < len(self.s):
            c = self.s[self.i]
            if c == "\\" and self.i + 1 < len(self.s):
                out.append(self.s[self.i + 1]); self.i += 2; continue
            if c == '"':
                self.i += 1; break
            out.append(c); self.i += 1
        return "".join(out)

    def token(self):
        start = self.i
        depth = 0
        while self.i < len(self.s):
            c = self.s[self.i]
            if c == "'":
                j = self.s.find("'", self.i + 1)
                self.i = len(self.s) if j < 0 else j + 1
                continue
            if c == '"':
                self.string(); continue
            if c == "(":
                depth += 1
            elif c == ")":
                if depth == 0:
                    break
                depth -= 1
            elif c == "," and depth == 0:
                break
            self.i += 1
        return self.s[start:self.i]

    def group(self):
        assert self.s[self.i] == "("
        self.i += 1
        if self.peek() == ")":
            self.i += 1
            return {}  # empty struct / default element
        m = self.IDENT.match(self.s, self.i)
        if m:  # struct
            d = {}
            while True:
                m = self.IDENT.match(self.s, self.i)
                if not m:
                    raise ValueError("bad struct at %d: %r" % (self.i, self.s[self.i:self.i + 40]))
                key = m.group(0)[:-1]
                self.i = m.end()
                d[key] = self.value()
                c = self.peek()
                self.i += 1
                if c == ")":
                    return d
                if c != ",":
                    raise ValueError("expected , or ) at %d in %r" % (self.i, self.s[:80]))
        items = []
        while True:
            items.append(self.value())
            c = self.peek()
            self.i += 1
            if c == ")":
                return items
            if c != ",":
                raise ValueError("expected , or ) at %d in %r" % (self.i, self.s[:80]))


def parse_value(s):
    try:
        return ValueParser(s).parse()
    except Exception:
        return s


# ----------------------------------------------------------------------------------------------
# T3D object parser
# ----------------------------------------------------------------------------------------------
BEGIN = re.compile(r'^\s*Begin Object(?: Class=(\S+))? Name="([^"]+)"(?: Archetype="[^"]*")? ExportPath="([^"]+)"')
END = re.compile(r"^\s*End Object\s*$")
PROP = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)(?:\((\d+)\))?=(.*)$")


def parse_t3d(text):
    """Returns {export_path: {"class", "name", "path", "props": {name: raw or {index: raw}}}}.
    Both passes of the export (declaration with Class=, values without) are merged."""
    objs = {}
    stack = []
    for line in text.splitlines():
        m = BEGIN.match(line)
        if m:
            cls, name, ep = m.groups()
            path = ep.split("'", 1)[1].rstrip("'") if "'" in ep else ep
            o = objs.setdefault(path, {"class": None, "name": name, "path": path, "props": {}})
            if cls:
                o["class"] = cls
            stack.append(o)
            continue
        if END.match(line):
            if stack:
                stack.pop()
            continue
        if not stack:
            continue
        m = PROP.match(line)
        if m:
            key, idx, val = m.groups()
            props = stack[-1]["props"]
            if idx is None:
                props[key] = val
            else:
                props.setdefault(key, {})
                if isinstance(props[key], dict):
                    props[key][int(idx)] = val
    return objs


def children(objs, path):
    pre = path + "."
    return [o for p, o in objs.items() if p.startswith(pre) and "." not in p[len(pre):]]


def ref_name(raw):
    """"/Script/UMG.MovieSceneMarginTrack'MovieSceneMarginTrack_3'" -> MovieSceneMarginTrack_3"""
    if raw is None:
        return None
    m = re.search(r"'([^']*)'", raw)
    return (m.group(1) if m else raw).split(".")[-1].split(":")[-1]


def frame_rate(v, default=DEFAULT_TICK):
    if not isinstance(v, dict):
        return default
    return (int(v.get("Numerator", default[0])), int(v.get("Denominator", default[1] if "Numerator" not in v else 1)))


def parse_range(raw):
    """'Inclusive:0:Exclusive:21001' -> dict"""
    if not raw:
        return None
    parts = raw.split(":")
    out = {"raw": raw}
    if len(parts) == 4:
        out.update(lower_type=parts[0], lower=int(parts[1]), upper_type=parts[2], upper=int(parts[3]))
    return out


# ----------------------------------------------------------------------------------------------
# Channels
# ----------------------------------------------------------------------------------------------
FLOAT_CHANNELS = {
    "MovieSceneFloatSection": [("FloatCurve", None, "value")],
    "MovieScene2DTransformSection": [
        ("Translation", 0, "Translation.X"), ("Translation", 1, "Translation.Y"),
        ("Rotation", None, "Angle"),
        ("Scale", 0, "Scale.X"), ("Scale", 1, "Scale.Y"),
        ("Shear", 0, "Shear.X"), ("Shear", 1, "Shear.Y")],
    "MovieSceneMarginSection": [("LeftCurve", None, "Left"), ("TopCurve", None, "Top"),
                                ("RightCurve", None, "Right"), ("BottomCurve", None, "Bottom")],
    "MovieSceneColorSection": [("RedCurve", None, "R"), ("GreenCurve", None, "G"),
                               ("BlueCurve", None, "B"), ("AlphaCurve", None, "A")],
}
BYTE_CHANNELS = {"MovieSceneByteSection": [("ByteCurve", None, "value")]}


def num(v, default=0.0):
    if v in (None, "", {}):
        return default
    try:
        return float(v)
    except (TypeError, ValueError):
        return v


def frame_number(v):
    if isinstance(v, dict):
        return int(v.get("Value", 0))
    return int(v) if v not in (None, "") else 0


def float_channel(raw, tick, display):
    ch = parse_value(raw) if isinstance(raw, str) else {}
    if not isinstance(ch, dict):
        ch = {}
    times = ch.get("Times", [])
    values = ch.get("Values", [])
    if isinstance(times, dict):
        times = [times]
    if isinstance(values, dict):
        values = [values]
    keys = []
    tps = tick[0] / tick[1]
    for i, t in enumerate(times):
        fv = values[i] if i < len(values) else {}
        fv = fv if isinstance(fv, dict) else {}
        tan = fv.get("Tangent", {}) if isinstance(fv.get("Tangent", {}), dict) else {}
        f = frame_number(t)
        at = num(tan.get("ArriveTangent"))
        lt = num(tan.get("LeaveTangent"))
        keys.append({
            "frame": f,
            "seconds": f / tps,
            "display_frame": f * display[0] * tick[1] / (display[1] * tick[0]),
            "value": num(fv.get("Value")),
            "interp": fv.get("InterpMode", "RCIM_Cubic"),
            "tangent_mode": fv.get("TangentMode", "RCTM_Auto"),
            "arrive_tangent_per_tick": at,
            "leave_tangent_per_tick": lt,
            "arrive_tangent_per_second": at * tps if isinstance(at, float) else at,
            "leave_tangent_per_second": lt * tps if isinstance(lt, float) else lt,
            "arrive_tangent_weight": num(tan.get("ArriveTangentWeight")),
            "leave_tangent_weight": num(tan.get("LeaveTangentWeight")),
            "tangent_weight_mode": tan.get("TangentWeightMode", "RCTWM_WeightedNone"),
        })
    has_default = str(ch.get("bHasDefaultValue", "False")) == "True"
    return {
        "pre_infinity_extrap": ch.get("PreInfinityExtrap", "RCCE_Constant"),
        "post_infinity_extrap": ch.get("PostInfinityExtrap", "RCCE_Constant"),
        "default_value": num(ch.get("DefaultValue")),
        "has_default_value": has_default,
        "tick_resolution": list(frame_rate(ch.get("TickResolution"), tick)),
        "has_data": bool(keys) or has_default,
        "keys": keys,
        "raw": raw,
    }


def byte_channel(raw, tick, display):
    ch = parse_value(raw) if isinstance(raw, str) else {}
    if not isinstance(ch, dict):
        ch = {}
    times = ch.get("Times", [])
    values = ch.get("Values", [])
    if isinstance(times, dict):
        times = [times]
    if not isinstance(values, list):
        values = [values]
    enum = ch.get("Enum")
    enum_name = re.search(r"'([^']*)'", enum).group(1).split(".")[-1] if enum and "'" in enum else enum
    tps = tick[0] / tick[1]
    keys = []
    for i, t in enumerate(times):
        f = frame_number(t)
        v = values[i] if i < len(values) else 0
        v = int(v) if v not in ("", None, {}) else 0
        keys.append({"frame": f, "seconds": f / tps,
                     "display_frame": f * display[0] * tick[1] / (display[1] * tick[0]),
                     "value": v, "value_name": enum_value_name(enum_name, v),
                     "interp": "step (FMovieSceneByteChannel::Evaluate: value of last key at or before time)"})
    has_default = str(ch.get("bHasDefaultValue", "False")) == "True"
    return {"enum": enum_name, "default_value": int(ch.get("DefaultValue", 0) or 0),
            "has_default_value": has_default, "has_data": bool(keys) or has_default,
            "keys": keys, "raw": raw}


# ESlateVisibility (UMG/Public/Components/SlateWrapperTypes.h): order of declaration
ENUMS = {"ESlateVisibility": ["Visible", "Collapsed", "Hidden", "HitTestInvisible", "SelfHitTestInvisible"]}


def enum_value_name(enum, v):
    names = ENUMS.get(enum or "")
    return names[v] if names and 0 <= v < len(names) else None


# ----------------------------------------------------------------------------------------------
# Animation model
# ----------------------------------------------------------------------------------------------
def describe_property(path, track_class, slot):
    p = path or ""
    if track_class.endswith("MovieScene2DTransformTrack"):
        return "render transform (FWidgetTransform: translation, angle, scale, shear)"
    if p == "RenderOpacity":
        return "render opacity"
    if p.startswith("LayoutData.Offsets"):
        return "canvas slot offsets (Left, Top, Right, Bottom)"
    if p.endswith("ColorAndOpacity"):
        return "colour and opacity (%s)" % p
    if p == "Visibility":
        return "visibility (ESlateVisibility)"
    return p


def widget_tree_names(objs):
    names = {}
    for p, o in objs.items():
        if ":WidgetTree." in p:
            names[o["name"]] = o["class"]
    return names


def extract_file(path):
    text = read_text(path)
    if "/Script/UMG.WidgetAnimation" not in text:
        return None
    objs = parse_t3d(text)
    tree = widget_tree_names(objs)
    rel = os.path.relpath(path, SRC).replace("\\", "/")[:-len(".class.t3d")]
    asset = "/Game/" + rel
    anims = []
    for apath, a in objs.items():
        if a["class"] != "/Script/UMG.WidgetAnimation":
            continue
        props = a["props"]
        ms_name = ref_name(props.get("MovieScene"))
        ms = objs.get(apath + "." + ms_name) if ms_name else None
        if ms is None:
            continue
        mp = ms["props"]
        tick = frame_rate(parse_value(mp["TickResolution"])) if "TickResolution" in mp else DEFAULT_TICK
        display = frame_rate(parse_value(mp.get("DisplayRate", "")), DEFAULT_TICK)
        pr = parse_range(mp.get("PlaybackRange"))
        tps = tick[0] / tick[1]
        # Duration exactly as UUMGSequencePlayer::InitSequencePlayer: DiscreteSize(PlaybackRange)
        duration_ticks = None
        if pr and "lower" in pr:
            lo = pr["lower"] if pr["lower_type"] == "Inclusive" else pr["lower"] + 1
            hi = pr["upper"] if pr["upper_type"] == "Exclusive" else pr["upper"] + 1
            duration_ticks = hi - lo
        possess = {}
        for v in (mp.get("Possessables") or {}).values():
            d = parse_value(v)
            if isinstance(d, dict):
                possess[d.get("Guid")] = d
        bindings_rt = {}
        for v in (props.get("AnimationBindings") or {}).values():
            d = parse_value(v)
            if isinstance(d, dict):
                bindings_rt.setdefault(d.get("AnimationGuid"), []).append(d)
        tracks = []
        obj_bindings = [parse_value(v) for k, v in sorted((mp.get("ObjectBindings") or {}).items())]
        for ob in obj_bindings:
            if not isinstance(ob, dict):
                continue
            guid = ob.get("ObjectGuid")
            trefs = ob.get("Tracks", [])
            if isinstance(trefs, str):
                trefs = [trefs]
            rts = bindings_rt.get(guid, [])
            for tref in trefs:
                tname = ref_name(tref)
                t = objs.get(ms["path"] + "." + tname)
                if t is None:
                    tracks.append({"error": "track object not found: %s" % tref})
                    continue
                tracks.append(build_track(objs, t, guid, ob, possess.get(guid), rts, tree, tick, display, tps))
        # root ("master") tracks of the movie scene, if any
        for k in ("Tracks", "MasterTracks"):
            for v in (mp.get(k) or {}).values() if isinstance(mp.get(k), dict) else []:
                t = objs.get(ms["path"] + "." + ref_name(v))
                if t:
                    tracks.append(build_track(objs, t, None, None, None, [], tree, tick, display, tps))
        name = parse_value(props.get("DisplayLabel", '""')) or a["name"].replace("_INST", "")
        anims.append({
            "name": name,
            "object": a["name"],
            "variable": a["name"][:-5] if a["name"].endswith("_INST") else a["name"],
            "tick_resolution": list(tick),
            "display_rate": list(display),
            "playback_range": pr,
            "duration_ticks": duration_ticks,
            "duration_seconds": duration_ticks / tps if duration_ticks is not None else None,
            "duration_display_frames": duration_ticks * display[0] * tick[1] / (display[1] * tick[0]) if duration_ticks is not None else None,
            "evaluation_type": mp.get("EvaluationType", "WithSubFrames"),
            "clock_source": mp.get("ClockSource", "Tick"),
            "default_completion_mode": props.get("DefaultCompletionMode", "KeepState"),
            "tracks": tracks,
            "animation_bindings": [b for bl in bindings_rt.values() for b in bl],
            "possessables": list(possess.values()),
            "raw_movie_scene_props": mp,
            "raw_animation_props": props,
        })
    anims.sort(key=lambda x: x["name"])
    return {"widget": asset, "source": "ui_source/" + rel + ".class.t3d", "animations": anims}


def build_track(objs, t, guid, ob, possessable, rts, tree, tick, display, tps):
    tp = t["props"]
    pb = parse_value(tp.get("PropertyBinding", "")) if tp.get("PropertyBinding") else {}
    pb = pb if isinstance(pb, dict) else {}
    cls = t["class"] or ""
    sections = []
    secrefs = tp.get("Sections") or {}
    for k in sorted(secrefs):
        s = objs.get(t["path"] + "." + ref_name(secrefs[k]))
        if s is None:
            continue
        sp = s["props"]
        scls = (s["class"] or "").split(".")[-1]
        easing = parse_value(sp.get("Easing", "")) if sp.get("Easing") else {}
        easing = easing if isinstance(easing, dict) else {}
        ease_objs = {}
        for which in ("EaseIn", "EaseOut"):
            o = objs.get(s["path"] + "." + which + "Function")
            if o:
                ease_objs[which] = {"class": o["class"], "props": o["props"]}
        ease_in = int(easing.get("ManualEaseInDuration", 0) or 0) if str(easing.get("bManualEaseIn")) == "True" else int(easing.get("AutoEaseInDuration", 0) or 0)
        ease_out = int(easing.get("ManualEaseOutDuration", 0) or 0) if str(easing.get("bManualEaseOut")) == "True" else int(easing.get("AutoEaseOutDuration", 0) or 0)
        channels = {}
        for prop, idx, label in FLOAT_CHANNELS.get(scls, []):
            raw = sp.get(prop)
            if isinstance(raw, dict):
                raw = raw.get(idx)
            channels[label] = float_channel(raw, tick, display)
        for prop, idx, label in BYTE_CHANNELS.get(scls, []):
            channels[label] = byte_channel(sp.get(prop), tick, display)
        eval_opts = parse_value(sp["EvalOptions"]) if "EvalOptions" in sp else {}
        cm = eval_opts.get("CompletionMode", "ProjectDefault") if isinstance(eval_opts, dict) else "ProjectDefault"
        # Omitted SectionRange = archetype value: UMovieSceneSection constructor sets
        # TRange<FFrameNumber>(0) = [0, 0] inclusive (MovieScene/Private/MovieSceneSection.cpp:41,
        # Core/Public/Math/Range.h:68); FMovieSceneFrameRange is WithIdenticalViaEquality.
        rng = parse_range(sp.get("SectionRange")) or dict(parse_range("Inclusive:0:Inclusive:0"), omitted_in_export=True)
        if "lower" in rng:
            rng["lower_seconds"], rng["upper_seconds"] = rng["lower"] / tps, rng["upper"] / tps
        sections.append({
            "object": s["name"], "class": s["class"],
            "range": rng,
            "completion_mode": cm,
            "effective_completion_mode": "KeepState" if cm == "ProjectDefault" else cm,
            "blend_type": sp.get("BlendType", "Absolute"),
            "ease_in_ticks": ease_in, "ease_out_ticks": ease_out,
            "easing_functions": ease_objs,
            "transform_mask": sp.get("TransformMask"),
            "channels": channels,
            "raw_props": sp,
        })
    rt = rts[0] if rts else {}
    widget = rt.get("WidgetName") if rt else None
    slot = rt.get("SlotWidgetName") if rt else None
    return {
        "object": t["name"], "class": cls,
        "property_name": pb.get("PropertyName"), "property_path": pb.get("PropertyPath"),
        "property": describe_property(pb.get("PropertyPath"), cls, slot),
        "binding_guid": guid,
        "widget": widget,
        "slot": slot,
        "is_root_widget": str(rt.get("bIsRootWidget", "False")) == "True" if rt else None,
        "widget_class": tree.get(widget),
        "widget_in_tree": (widget in tree) or (str(rt.get("bIsRootWidget", "False")) == "True") if rt else False,
        "possessable_name": possessable.get("Name") if possessable else None,
        "editor_binding_name": ob.get("BindingName") if ob else None,
        "all_runtime_bindings": rts,
        "sections": sections,
        "raw_props": {k: v for k, v in tp.items() if k not in ("EvaluationField",)},
    }


def main():
    os.makedirs(OUT, exist_ok=True)
    index = {"widgets": [], "counts": {}}
    nw = na = nt = nk = 0
    for dp, dn, fn in os.walk(SRC):
        dn.sort()
        for f in sorted(fn):
            if not f.endswith(".class.t3d"):
                continue
            data = extract_file(os.path.join(dp, f))
            if not data or not data["animations"]:
                continue
            rel = data["widget"][len("/Game/"):]
            out = os.path.join(OUT, rel + ".json")
            os.makedirs(os.path.dirname(out), exist_ok=True)
            nw += 1
            entry = {"widget": data["widget"], "file": "ui_anim/" + rel + ".json", "animations": []}
            for a in data["animations"]:
                na += 1
                keys = sum(len(c["keys"]) for t in a["tracks"] for s in t.get("sections", []) for c in s["channels"].values())
                nt += len(a["tracks"])
                nk += keys
                entry["animations"].append({
                    "name": a["name"], "duration_seconds": a["duration_seconds"],
                    "display_rate": a["display_rate"], "tracks": len(a["tracks"]), "keys": keys,
                    "targets": sorted({"%s%s: %s" % (t.get("widget"), ("[" + t["slot"] + "]") if t.get("slot") else "", t.get("property_path"))
                                       for t in a["tracks"]}),
                })
            with open(out, "w", encoding="utf-8", newline="\n") as fh:
                json.dump(data, fh, indent=1)
            index["widgets"].append(entry)
    index["counts"] = {"widgets_with_animations": nw, "animations": na, "tracks": nt, "keys": nk}
    with open(os.path.join(OUT, "_index.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(index, fh, indent=1)
    print(json.dumps(index["counts"]))
    if "--triggers" in sys.argv:
        sys.path.insert(0, os.path.join(HERE, "anim"))
        import triggers  # noqa
        triggers.main()


if __name__ == "__main__":
    main()
