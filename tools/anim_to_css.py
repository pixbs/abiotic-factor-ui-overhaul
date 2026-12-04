"""
Turn one UMG widget animation (from ui_anim/<widget>.json, made by tools/extract_animations.py)
into exact CSS: one registered custom property + one @keyframes per animated channel, so every
channel keeps its own key times and its own easing, then one rule per bound element that composes
the channels into real CSS properties.

    python -I tools/anim_to_css.py <widget asset | ui_anim json> <animation> [--speed 1.5] [--reverse]
           [--start 0] [--selector '[data-w="{widget}"]'] [--check]

    from anim_to_css import animation_css
    css = animation_css("/Game/Blueprints/Widgets/Inventory/W_HealthEntry", "ShowDescription", speed=1.5)

Engine rules reproduced (UE 5.4.4; files under engine_src/Engine/Source/Runtime/):
  * key time -> seconds: frame / TickResolution (60000/1 here). UMG plays from the playback range
    start to DiscreteSize(PlaybackRange) ticks (UMG/Private/Animation/UMGSequencePlayer.cpp
    InitSequencePlayer, Tick).
  * cubic segment = Bezier P0=v1, P1=v1+Leave1*dt/3, P2=v2-Arrive2*dt/3, P3=v2 with dt in ticks and
    alpha linear in time (MovieScene/Private/Channels/MovieSceneInterpolation.cpp
    FCubicInterpolation; Engine/Public/Curves/CurveEvaluation.h BezierInterp). Because alpha is
    linear in time, the segment is exactly CSS cubic-bezier(1/3, y1, 2/3, y2) with
    y1=(P1-P0)/(P3-P0), y2=(P2-P0)/(P3-P0). A segment whose end values are equal but which is
    not flat is split in two (de Casteljau keeps x linear), so it is still exact.
  * linear key -> linear; a linear key followed by a cubic key is evaluated as cubic
    (Sequencer.LinearCubicInterpolation = 1; MovieSceneCurveChannelImpl.cpp:565);
    constant key -> value held until the next key (steps(1, jump-end)).
  * before the first / after the last key: RCCE_Constant extrapolation = first / last key value
    (MovieSceneCurveChannelImpl.cpp EvaluateExtrapolation); one key = constant; no key + no default =
    channel not animated (ImportEntityImpl adds only channels with data).
  * a section is evaluated only while the current frame lies in its range
    (MovieScene/Public/Evaluation/MovieScenePlayback.h GetEvaluationFieldTime). Outside it the
    property keeps its last value (completion mode KeepState for widget animations, see
    UI_ANIMATIONS.md). Before the section start the CSS uses var(--<channel>-base) (the widget's own
    value, which the caller must set); after the section end it holds the section-end value. The
    engine holds the value of the last *rendered* frame inside the section, which depends on the
    frame rate; the CSS uses the exact boundary value.
  * reverse play = CSS animation-direction: reverse (the same curve traversed backwards, which is what
    UUMGSequencePlayer does: cursor starts at the last valid frame and decreases).
  * render transform = Scale, then Shear, then Rotation (degrees), then Translation, about the
    render-transform pivot (UMG/Public/Slate/WidgetTransform.h ToSlateRenderTransform;
    Core/Public/Math/TransformCalculus2D.h FromShearAngles: shear = tan(angle), clamped to +-89 deg)
    == CSS transform: translate() rotate() skew() scale() (rightmost applied first).
  * colours are linear: composed as color(srgb-linear r g b / a), exact.
"""
import argparse
import json
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


# ----------------------------------------------------------------------------------------------
# Engine-exact evaluation of one channel (python port, used for the CSS and for --check)
# ----------------------------------------------------------------------------------------------
def segment_controls(k1, k2):
    """Control values (P0..P3) and mode of the segment from key k1 to key k2."""
    dt = k2["frame"] - k1["frame"]
    mode = k1["interp"]
    if mode == "RCIM_Linear" and k2["interp"] == "RCIM_Cubic":
        mode = "RCIM_Cubic"
    if mode == "RCIM_Cubic":
        if (k1["tangent_weight_mode"] in ("RCTWM_WeightedBoth", "RCTWM_WeightedLeave") or
                k2["tangent_weight_mode"] in ("RCTWM_WeightedBoth", "RCTWM_WeightedArrive")):
            return "weighted", None
        p0, p3 = k1["value"], k2["value"]
        p1 = p0 + k1["leave_tangent_per_tick"] * dt / 3.0
        p2 = p3 - k2["arrive_tangent_per_tick"] * dt / 3.0
        return "cubic", (p0, p1, p2, p3)
    if mode == "RCIM_Linear":
        return "linear", (k1["value"], k2["value"])
    return "constant", (k1["value"], k2["value"])


def bezier(p, a):
    p0, p1, p2, p3 = p
    l = lambda x, y, t: x + (y - x) * t
    p01, p12, p23 = l(p0, p1, a), l(p1, p2, a), l(p2, p3, a)
    return l(l(p01, p12, a), l(p12, p23, a), a)


def eval_channel(ch, frame):
    keys = ch["keys"]
    if not keys:
        return ch["default_value"] if ch.get("has_default_value") else None
    if "interp" in keys[0] and keys[0]["interp"].startswith("step"):  # byte channel
        v = keys[0]["value"]
        for k in keys:
            if k["frame"] <= frame:
                v = k["value"]
        return v
    if len(keys) == 1 or frame <= keys[0]["frame"]:
        return keys[0]["value"]
    if frame >= keys[-1]["frame"]:
        return keys[-1]["value"]
    for k1, k2 in zip(keys, keys[1:]):
        if k1["frame"] <= frame < k2["frame"]:
            mode, p = segment_controls(k1, k2)
            a = (frame - k1["frame"]) / float(k2["frame"] - k1["frame"])
            if mode == "cubic":
                return bezier(p, a)
            if mode == "linear":
                return p[0] + (p[1] - p[0]) * a
            if mode == "constant":
                return p[0]
            raise NotImplementedError("weighted tangents")
    return keys[-1]["value"]


def in_range(rng, f):
    lo_ok = f >= rng["lower"] if rng["lower_type"] == "Inclusive" else f > rng["lower"] if rng["lower_type"] == "Exclusive" else True
    hi_ok = f <= rng["upper"] if rng["upper_type"] == "Inclusive" else f < rng["upper"] if rng["upper_type"] == "Exclusive" else True
    return lo_ok and hi_ok


# ----------------------------------------------------------------------------------------------
# Channel -> CSS keyframes
# ----------------------------------------------------------------------------------------------
def sub_bezier(p, a0, a1):
    """Control points of the part of a Bezier between parameters a0 < a1 (de Casteljau)."""
    def split(q, t):
        l = lambda x, y: x + (y - x) * t
        q01, q12, q23 = l(q[0], q[1]), l(q[1], q[2]), l(q[2], q[3])
        q012, q123 = l(q01, q12), l(q12, q23)
        m = l(q012, q123)
        return (q[0], q01, q012, m), (m, q123, q23, q[3])
    if a0 > 0:
        p = split(p, a0)[1]
        a1 = (a1 - a0) / (1 - a0)
    if a1 < 1:
        p = split(p, a1)[0]
    return p


def fmt(x):
    s = ("%.9f" % x).rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def cubic_pieces(p, t0, t1):
    """Exact CSS pieces for a Bezier with linear time between t0 and t1: [(t_start, value, timing)]."""
    p0, p1, p2, p3 = p
    if abs(p3 - p0) > 1e-12:
        return [(t0, p0, "cubic-bezier(0.333333, %s, 0.666667, %s)" % (fmt((p1 - p0) / (p3 - p0)), fmt((p2 - p0) / (p3 - p0))))]
    if abs(p1 - p0) < 1e-12 and abs(p2 - p0) < 1e-12:
        return [(t0, p0, "linear")]
    for a in (0.5, 1.0 / 3.0, 0.25):
        m = bezier(p, a)
        if abs(m - p0) > 1e-9:
            tm = t0 + (t1 - t0) * a
            return cubic_pieces(sub_bezier(p, 0, a), t0, tm) + cubic_pieces(sub_bezier(p, a, 1), tm, t1)
    raise ValueError("cannot split segment")


def channel_keyframes(ch, rng, start, end):
    """Keyframes [(frame, value or None(=base), timing)] covering [start, end] for one channel."""
    keys = ch["keys"]
    lo = max(start, rng["lower"] if rng["lower_type"] != "Open" else start)
    hi = min(end, rng["upper"] if rng["upper_type"] != "Open" else end)
    out = []
    if lo > start:
        out.append((start, None, "steps(1, jump-end)"))
    stepped = keys and keys[0]["interp"].startswith("step")
    # breakpoints inside [lo, hi]
    times = sorted({lo, hi} | {k["frame"] for k in keys if lo < k["frame"] < hi})
    for a, b in zip(times, times[1:]):
        if stepped:
            out.append((a, eval_channel(ch, a), "steps(1, jump-end)"))
            continue
        seg = None
        for k1, k2 in zip(keys, keys[1:]):
            if k1["frame"] <= a and b <= k2["frame"]:
                seg = (k1, k2)
        if seg is None:  # outside the keys: constant extrapolation
            out.append((a, eval_channel(ch, a), "linear"))
            continue
        mode, p = segment_controls(*seg)
        span = float(seg[1]["frame"] - seg[0]["frame"])
        a0, a1 = (a - seg[0]["frame"]) / span, (b - seg[0]["frame"]) / span
        if mode == "cubic":
            out += cubic_pieces(sub_bezier(p, a0, a1), a, b)
        elif mode == "linear":
            out.append((a, eval_channel(ch, a), "linear"))
        elif mode == "constant":
            out.append((a, eval_channel(ch, a), "steps(1, jump-end)"))
        else:
            raise NotImplementedError("weighted tangents: sample this segment")
    out.append((hi, eval_channel(ch, hi), "linear"))
    if hi < end:
        out.append((end, eval_channel(ch, hi), "linear"))
    return out


# ----------------------------------------------------------------------------------------------
# Animation -> CSS
# ----------------------------------------------------------------------------------------------
VIS = {0: ("visible", "auto", "inherit"), 1: ("visible", "none", "none"), 2: ("hidden", "none", "inherit"),
       3: ("visible", "none", "inherit"), 4: ("visible", "none", "inherit")}


def load(widget):
    if widget.endswith(".json"):
        return json.load(open(widget, encoding="utf-8"))
    rel = widget[len("/Game/"):] if widget.startswith("/Game/") else widget
    return json.load(open(os.path.join(ROOT, "ui_anim", rel + ".json"), encoding="utf-8"))


def slug(s):
    return re.sub(r"[^A-Za-z0-9_-]", "-", s)


def animation_css(widget, anim_name, speed=1.0, reverse=False, start_at=0.0, selector='[data-w="{widget}"]', loops=1):
    data = load(widget)
    anim = next(a for a in data["animations"] if a["name"] == anim_name or a["variable"] == anim_name)
    tick = anim["tick_resolution"][0] / float(anim["tick_resolution"][1])
    pr = anim["playback_range"]
    start = pr["lower"] if pr["lower_type"] == "Inclusive" else pr["lower"] + 1
    dur = anim["duration_ticks"]
    end = start + dur
    seconds = dur / tick / speed
    props, frames, rules = [], [], {}
    for t in anim["tracks"]:
        for s in t.get("sections", []):
            for cname, ch in s["channels"].items():
                if not ch["has_data"]:
                    continue
                var = "--%s-%s-%s-%s" % (slug(anim["name"]), slug(t["widget"] or "root"), slug(t["slot"] or t["property_path"]), slug(cname))
                kf = channel_keyframes(ch, s["range"], start, end)
                name = "k" + var[1:]
                lines = []
                for f, v, timing in kf:
                    pct = 100.0 * (f - start) / dur
                    val = "var(%s-base)" % var if v is None else fmt(v)
                    lines.append("  %s%% { %s: %s; animation-timing-function: %s; }" % (fmt(pct), var, val, timing))
                frames.append("@keyframes %s {\n%s\n}" % (name, "\n".join(lines)))
                props.append("@property %s { syntax: '<number>'; inherits: false; initial-value: 0; }" % var)
                el = selector.format(widget=t["widget"] or "", slot=t["slot"] or "")
                r = rules.setdefault(el, {"anims": [], "vars": {}, "track": t})
                r["anims"].append("%s %.6gs linear %s%s both %s" % (
                    name, seconds, "-%.6gs " % (start_at / speed) if start_at else "", "infinite" if loops == 0 else loops,
                    "reverse" if reverse else "normal"))
                r["vars"].setdefault(t["property_path"], {})[cname] = var
    css = ["/* %s : %s  (%.4f s at speed %g%s; tick %g/s; generated by tools/anim_to_css.py from %s) */"
           % (data["widget"], anim["name"], seconds, speed, ", reverse" if reverse else "", tick, data["source"])]
    css += props + frames
    for el, r in rules.items():
        decl = ["animation: %s;" % ", ".join(r["anims"])]
        for path, v in r["vars"].items():
            g = lambda c, d: "var(%s)" % v[c] if c in v else d
            if path == "RenderOpacity":
                decl.append("opacity: %s;" % g("value", "1"))
            elif path == "RenderTransform":
                decl.append("transform: translate(calc(%s * 1px), calc(%s * 1px)) rotate(calc(%s * 1deg)) "
                            "skew(calc(clamp(-89, %s, 89) * 1deg), calc(clamp(-89, %s, 89) * 1deg)) scale(%s, %s);  "
                            "/* pivot: transform-origin = the widget RenderTransformPivot (engine default 50%% 50%%); components this animation does not key keep the widget own RenderTransform value (engine defaults shown) */"
                            % (g("Translation.X", "0"), g("Translation.Y", "0"), g("Angle", "0"),
                               g("Shear.X", "0"), g("Shear.Y", "0"), g("Scale.X", "1"), g("Scale.Y", "1")))
            elif path.startswith("LayoutData.Offsets"):
                decl.append("/* canvas slot offsets (Left, Top, Right, Bottom) in slate units; map them with the "
                            "generator's canvas rule for this slot's anchors: %s */" % ", ".join("%s=var(%s)" % kv for kv in v.items()))
            elif path in ("ColorAndOpacity", "BackgroundColor", "FillColorAndOpacity") or path.endswith("ColorAndOpacity"):
                decl.append("--%s: color(srgb-linear %s %s %s / %s);  /* %s (linear colour, apply to the element's tint) */"
                            % (slug(path), g("R", "1"), g("G", "1"), g("B", "1"), g("A", "1"), path))
            elif path == "Visibility":
                decl.append("/* ESlateVisibility per key: 0 Visible, 1 Collapsed (display:none), 2 Hidden (visibility:hidden), "
                            "3 HitTestInvisible, 4 SelfHitTestInvisible: map var(%s) with a style query or script */" % v["value"])
            else:
                decl.append("/* %s: %s */" % (path, ", ".join("%s=var(%s)" % kv for kv in v.items())))
        css.append("%s {\n  %s\n}" % (el, "\n  ".join(decl)))
    return "\n".join(css)


# ----------------------------------------------------------------------------------------------
# Self-check: simulate the CSS keyframes and compare with the engine evaluator
# ----------------------------------------------------------------------------------------------
def css_value(kf, frame, base=0.0):
    for (f0, v0, timing), (f1, v1, _) in zip(kf, kf[1:]):
        if f0 <= frame <= f1:
            v0 = base if v0 is None else v0
            v1 = base if v1 is None else v1
            u = 0 if f1 == f0 else (frame - f0) / float(f1 - f0)
            if timing == "linear":
                y = u
            elif timing.startswith("steps"):
                y = 1.0 if u >= 1 else 0.0
            else:
                y1, y2 = [float(x) for x in re.findall(r"cubic-bezier\(0\.333333, ([-\d.e]+), 0\.666667, ([-\d.e]+)\)", timing)[0]]
                y = bezier((0.0, y1, y2, 1.0), u)  # x(s) = s exactly for x1=1/3, x2=2/3
            return v0 + (v1 - v0) * y
    return kf[-1][1]


def check(widget, anim_name, samples=2000):
    data = load(widget)
    anim = next(a for a in data["animations"] if a["name"] == anim_name or a["variable"] == anim_name)
    pr = anim["playback_range"]
    start = pr["lower"] if pr["lower_type"] == "Inclusive" else pr["lower"] + 1
    end = start + anim["duration_ticks"]
    worst = 0.0
    for t in anim["tracks"]:
        for s in t.get("sections", []):
            for cname, ch in s["channels"].items():
                if not ch["has_data"]:
                    continue
                kf = channel_keyframes(ch, s["range"], start, end)
                last = None
                for i in range(samples + 1):
                    f = start + (end - start) * i / float(samples)
                    if in_range(s["range"], f):
                        last = eval_channel(ch, f)
                        ref = last
                    elif f < s["range"]["lower"]:
                        ref = 0.0  # base
                    else:
                        ref = eval_channel(ch, min(f, s["range"]["upper"]))
                    worst = max(worst, abs(css_value(kf, f) - ref))
    return worst


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("widget")
    ap.add_argument("animation")
    ap.add_argument("--speed", type=float, default=1.0)
    ap.add_argument("--reverse", action="store_true")
    ap.add_argument("--start", type=float, default=0.0)
    ap.add_argument("--loops", type=int, default=1)
    ap.add_argument("--selector", default='[data-w="{widget}"]')
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    print(animation_css(a.widget, a.animation, a.speed, a.reverse, a.start, a.selector, a.loops))
    if a.check:
        print("/* max |CSS - engine| over 2000 samples per channel: %.3g */" % check(a.widget, a.animation))


if __name__ == "__main__":
    main()
