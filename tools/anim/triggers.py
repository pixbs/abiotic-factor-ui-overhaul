"""
Find every place where blueprint bytecode (ui_logic/cfg/**/*.txt, kismet-analyzer listings) drives a
UMG widget animation, resolve which event / function reaches it, decode the call arguments, and
write

    ui_anim/_triggers.json             every call site (all listings)
    ui_anim/<widget>.json              "triggers" added to each animation (in place)

Run through `python -I tools/extract_animations.py --triggers` or directly.

Argument order of the engine functions (UMG/Public/Blueprint/UserWidget.h):
  PlayAnimation(InAnimation, StartAtTime, NumLoopsToPlay, PlayMode, PlaybackSpeed, bRestoreState)
  PlayAnimationTimeRange(InAnimation, StartAtTime, EndAtTime, NumLoopsToPlay, PlayMode, PlaybackSpeed, bRestoreState)
  PlayAnimationForward / PlayAnimationReverse(InAnimation, PlaybackSpeed, bRestoreState)
  StopAnimation / PauseAnimation / ReverseAnimation / IsAnimationPlaying / GetAnimationCurrentTime(InAnimation)
  SetAnimationCurrentTime(InAnimation, InTime); SetPlaybackSpeed(InAnimation, PlaybackSpeed);
  SetNumLoopsToPlay(InAnimation, NumLoopsToPlay)
  UWidgetAnimationPlayCallbackProxy::CreatePlayAnimationProxyObject(Result, Widget, InAnimation,
      StartAtTime, NumLoopsToPlay, PlayMode, PlaybackSpeed)  (UMG/Public/Animation/WidgetAnimationPlayCallbackProxy.h:20)
  EUMGSequencePlayMode: 0 Forward, 1 Reverse, 2 PingPong (UMG/Public/Animation/UMGSequencePlayMode.h)
"""
import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
CFG = os.path.join(ROOT, "ui_logic", "cfg")
ANIM = os.path.join(ROOT, "ui_anim")
sys.path.insert(0, os.path.dirname(HERE))
import extract_animations as ea  # noqa: E402

ARGS = {
    "PlayAnimation": ["InAnimation", "StartAtTime", "NumLoopsToPlay", "PlayMode", "PlaybackSpeed", "bRestoreState"],
    "PlayAnimationTimeRange": ["InAnimation", "StartAtTime", "EndAtTime", "NumLoopsToPlay", "PlayMode", "PlaybackSpeed", "bRestoreState"],
    "PlayAnimationForward": ["InAnimation", "PlaybackSpeed", "bRestoreState"],
    "PlayAnimationReverse": ["InAnimation", "PlaybackSpeed", "bRestoreState"],
    "QueuePlayAnimation": ["InAnimation", "StartAtTime", "NumLoopsToPlay", "PlayMode", "PlaybackSpeed", "bRestoreState"],
    "StopAnimation": ["InAnimation"], "PauseAnimation": ["InAnimation"], "ReverseAnimation": ["InAnimation"],
    "IsAnimationPlaying": ["InAnimation"], "GetAnimationCurrentTime": ["InAnimation"],
    "IsAnimationPlayingForward": ["InAnimation"],
    "SetAnimationCurrentTime": ["InAnimation", "InTime"], "SetPlaybackSpeed": ["InAnimation", "PlaybackSpeed"],
    "SetNumLoopsToPlay": ["InAnimation", "NumLoopsToPlay"],
    "StopAllAnimations": [],
    "BindToAnimationStarted": ["Animation", "Delegate"], "BindToAnimationFinished": ["Animation", "Delegate"],
    "BindToAnimationEvent": ["Animation", "Delegate", "AnimationEvent", "UserTag"],
    "UnbindAllFromAnimationStarted": ["Animation"], "UnbindAllFromAnimationFinished": ["Animation"],
    "CreatePlayAnimationProxyObject": ["Result", "Widget", "InAnimation", "StartAtTime", "NumLoopsToPlay", "PlayMode", "PlaybackSpeed"],
    "CreatePlayAnimationTimeRangeProxyObject": ["Result", "Widget", "InAnimation", "StartAtTime", "EndAtTime", "NumLoopsToPlay", "PlayMode", "PlaybackSpeed"],
    "GetEndTime": [], "GetStartTime": [],
    # game library helper (Blueprints/Libraries/AbioticFunctionLibrary.txt FunctionExport TryPlayWidgetAnimation)
    # Body (listing lines of FunctionExport TryPlayWidgetAnimation): Play && !IsAnimationPlaying ->
    # PlayAnimation(Animation, 0.0, NumLoops 0 (= endless), PlayMode, 1.0, bRestoreState true);
    # !Play && IsAnimationPlaying -> StopAnimation(Animation).
    "TryPlayWidgetAnimation": ["Play", "Animation", "PlayMode", "__WorldContext"],
}
PLAY_MODE = {"0": "Forward", "1": "Reverse", "2": "PingPong"}
LINE = re.compile(r"^(\d+): (\s*)(.*)$")


class Node:
    __slots__ = ("off", "depth", "text", "kids")

    def __init__(self, off, depth, text):
        self.off, self.depth, self.text, self.kids = off, depth, text, []


def parse_listing(path):
    """-> {function: {"blocks": {offset: {"succ": [...], "stmts": [Node]}}, "order": [...]}}"""
    funcs = {}
    cur = blk = None
    stack = []
    for raw in open(path, encoding="utf-8", errors="replace"):
        line = raw.rstrip("\n")
        if line.startswith("FunctionExport "):
            cur = funcs.setdefault(line.split(" ", 1)[1].strip(), {"blocks": {}})
            blk = None
            continue
        m = re.match(r"^=== Block @ (\d+) ===", line)
        if m and cur is not None:
            blk = cur["blocks"].setdefault(int(m.group(1)), {"succ": [], "stmts": []})
            stack = []
            continue
        if line.startswith("    Successors:") and blk is not None:
            for s in line.split(":", 1)[1].split(","):
                s = s.strip()
                if not s:
                    continue
                m2 = re.match(r"^(\S+?):(\d+) \((Function|Latent)\)$", s)
                if m2:
                    blk["succ"].append(("call" if m2.group(3) == "Function" else "latent", m2.group(1), int(m2.group(2))))
                    continue
                m2 = re.match(r"^(\d+)(?: \((\w+)\))?$", s)
                if m2:
                    blk["succ"].append(("jump", int(m2.group(1)), m2.group(2) or ""))
            continue
        m = LINE.match(line)
        if m and blk is not None:
            depth = len(m.group(2)) // 4
            n = Node(int(m.group(1)), depth, m.group(3))
            while stack and stack[-1].depth >= depth:
                stack.pop()
            if stack:
                stack[-1].kids.append(n)
            else:
                blk["stmts"].append(n)
            stack.append(n)
    return funcs


def call_name(text):
    m = re.match(r"^EX_\w*(?:Function|CallMath)\s+(?:import\s+)?(\S+)$", text)
    if not m:
        return None
    return m.group(1).split("->")[-1]


def render(n, ctx, depth=0):
    t = n.text
    if depth > 14:
        return "..."
    m = re.match(r"^EX_(Instance|Local|LocalOut|Default)Variable \[(.+)\]$", t)
    if m:
        name = m.group(2)
        if m.group(1) in ("Local", "LocalOut") and ctx is not None:
            rhs = ctx["locals"].get(name)
            if rhs is not None and len(rhs) > 1 and ctx.get("block_lets"):
                near = [r for (o, nm, r) in ctx["block_lets"] if nm == name and o < ctx.get("before", 1 << 30)]
                rhs = near[-1:] or rhs
            if rhs is not None and len(rhs) == 1 and depth < 12:
                return render(rhs[0], ctx, depth + 1)
            return "local:" + name
        return name
    m = re.match(r"^EX_(Float|Double|Int|Byte|Int64|UInt64)Const (\S+)$", t)
    if m:
        return m.group(2)
    if t in ("EX_True", "EX_False"):
        return "true" if t == "EX_True" else "false"
    if t.startswith("EX_DelegateTo "):
        return "event:" + t.split(" ", 1)[1]
    if t == "EX_Self":
        return "self"
    if t == "EX_NoObject":
        return "None"
    if t.startswith("EX_PrimitiveCast") or t.startswith("EX_InterfaceContext"):
        return render(n.kids[0], ctx, depth + 1) if n.kids else t
    if t.startswith("EX_Context"):
        if len(n.kids) >= 2:
            return render(n.kids[0], ctx, depth + 1) + "." + render(n.kids[1], ctx, depth + 1)
    if t.startswith("EX_StructMemberContext"):
        return t
    if t == "EX_SwitchValue":
        parts = []
        for k in n.kids[1:]:
            if k.text.startswith("case ") and len(k.kids) >= 2:
                parts.append("%s=>%s" % (render(k.kids[0], ctx, depth + 1), render(k.kids[1], ctx, depth + 1)))
            elif k.text.startswith("default") and k.kids:
                parts.append("default=>%s" % render(k.kids[0], ctx, depth + 1))
        sel = render(n.kids[0], ctx, depth + 1) if n.kids else "?"
        return "switch(%s; %s)" % (sel, " | ".join(parts))
    cn = call_name(t)
    if cn:
        return "%s(%s)" % (cn, ", ".join(render(k, ctx, depth + 1) for k in n.kids))
    if t.startswith("EX_") and " " in t:
        return t.split(" ", 1)[1]
    return t


def let_target(st):
    """(local name, rhs node) for EX_Let* and EX_BindDelegate statements, else None."""
    if st.text.startswith("EX_Let") and len(st.kids) >= 2:
        m = re.match(r"^EX_Local(?:Out)?Variable \[(.+)\]$", st.kids[0].text)
        if m:
            return m.group(1), st.kids[-1]
    if st.text.startswith("EX_BindDelegate ") and st.kids:
        m = re.match(r"^EX_Local(?:Out)?Variable \[(.+)\]$", st.kids[0].text)
        if m:
            return m.group(1), Node(st.off, 0, "EX_DelegateTo " + st.text.split(" ", 1)[1])
    return None


def collect_locals(funcs):
    """local variable -> list of RHS nodes, per function (Let statements)."""
    out = {}
    for fname, f in funcs.items():
        loc = {}
        for b in f["blocks"].values():
            for s in b["stmts"]:
                lt = let_target(s)
                if lt:
                    loc.setdefault(lt[0], []).append(lt[1])
        out[fname] = loc
    return out


def walk(n):
    yield n, None
    for k in n.kids:
        for x, p in walk(k):
            yield x, (p if p is not None else n)


def find_calls(stmt):
    """yield (call node, context object node or None)."""
    def rec(n, parent):
        cn = call_name(n.text)
        if cn and cn in ARGS and ("/Script/UMG->" in n.text or cn == "TryPlayWidgetAnimation"):
            ctxobj = parent.kids[0] if parent is not None and parent.text.startswith("EX_Context") and parent.kids and parent.kids[1] is n else None
            yield n, ctxobj, cn
        for k in n.kids:
            yield from rec(k, n)
    yield from rec(stmt, None)


def ubergraph_entries(funcs):
    """offset in ubergraph -> list of event functions that jump there"""
    ent = {}
    for fname, f in funcs.items():
        for b in f["blocks"].values():
            for s in b["succ"]:
                if s[0] == "call":
                    ent.setdefault((s[1], s[2]), set()).add(fname)
    return ent


def reach_map(funcs):
    """(function, block) -> set of entry labels (function names; for ubergraphs the event functions)."""
    ent = ubergraph_entries(funcs)
    result = {}
    for fname, f in funcs.items():
        starts = []
        if fname.startswith("ExecuteUbergraph_"):
            for (uf, off), evs in ent.items():
                if uf == fname:
                    starts += [(off, ev) for ev in evs]
        else:
            if 0 in f["blocks"]:
                starts.append((0, fname))
        for off, label in starts:
            seen, todo = set(), [(off, False)]
            if "index" not in f:
                # kismet-analyzer sometimes prints the code of a jump target inline in another block;
                # map every top-level statement offset to the block that lists it
                f["index"] = {st.off: bo for bo, bb in f["blocks"].items() for st in bb["stmts"]}
            while todo:
                o, latent = todo.pop()
                if o not in f["blocks"]:
                    o = f["index"].get(o, o)
                if (o, latent) in seen or o not in f["blocks"]:
                    continue
                seen.add((o, latent))
                result.setdefault((fname, o), set()).add(label + (" (after latent Delay)" if latent else ""))
                for s in f["blocks"][o]["succ"]:
                    if s[0] == "jump":
                        todo.append((s[1], latent))
                    elif s[0] == "latent" and s[1] == fname:
                        # resume point of Delay / RetriggerableDelay / other latent actions
                        todo.append((s[2], True))
    return result


def callers(funcs):
    """function name -> set of functions in this listing that call it"""
    out = {}
    for fname, f in funcs.items():
        for b in f["blocks"].values():
            for s in b["stmts"]:
                for n, _ in walk(s):
                    cn = call_name(n.text)
                    if cn and cn in funcs and cn != fname:
                        out.setdefault(cn, set()).add(fname)
    return out


def entry_chain(fn, calls, reach_entries, depth=0, seen=None):
    """Return list of root entry points (events / functions not called locally) for a function."""
    seen = seen or set()
    if fn in seen or depth > 8:
        return []
    seen.add(fn)
    up = calls.get(fn, set())
    if not up:
        return [fn]
    out = []
    for c in sorted(up):
        if c.startswith("ExecuteUbergraph_"):
            # find which events reach the blocks of the ubergraph that call fn: approximated by all
            # entries of the ubergraph blocks containing the call (resolved by the caller of this helper)
            out += sorted(reach_entries.get((c, fn), {c}))
        else:
            out += entry_chain(c, calls, reach_entries, depth + 1, seen)
    return sorted(set(out))


def readable_event(name, delegates):
    d = delegates.get(name)
    if d:
        return "%s.%s" % (d["ComponentPropertyName"], d["DelegatePropertyName"])
    return name


def load_delegates(t3d_path):
    out = {}
    if not os.path.exists(t3d_path):
        return out
    txt = ea.read_text(t3d_path)
    for m in re.finditer(r"ComponentDelegateBindings\(\d+\)=(\(.*\))", txt):
        d = ea.parse_value(m.group(1))
        if isinstance(d, dict) and d.get("FunctionNameToBind"):
            out[d["FunctionNameToBind"]] = d
    return out


def analyse_listing(path):
    rel = os.path.relpath(path, CFG).replace("\\", "/")[:-4]
    funcs = parse_listing(path)
    locs = collect_locals(funcs)
    reach = reach_map(funcs)
    calls = callers(funcs)
    # ubergraph blocks calling a function -> events reaching it
    uber_calls = {}
    for fname, f in funcs.items():
        if not fname.startswith("ExecuteUbergraph_"):
            continue
        for off, b in f["blocks"].items():
            for s in b["stmts"]:
                for n, _ in walk(s):
                    cn = call_name(n.text)
                    if cn and cn in funcs:
                        uber_calls.setdefault((fname, cn), set()).update(reach.get((fname, off), set()))
    delegates = load_delegates(os.path.join(ROOT, "ui_source", rel + ".class.t3d"))
    sites = []
    for fname, f in funcs.items():
        ctx = {"locals": locs.get(fname, {})}
        for off, b in sorted(f["blocks"].items()):
            lets = []
            for st in b["stmts"]:
                lt = let_target(st)
                if lt:
                    lets.append((st.off, lt[0], lt[1]))
            ctx["block_lets"] = lets
            for s in b["stmts"]:
                ctx["before"] = s.off
                for n, ctxobj, cn in find_calls(s):
                    names = ARGS.get(cn)
                    args = [render(k, ctx) for k in n.kids]
                    named = dict(zip(names, args)) if names else {"args": args}
                    if "PlayMode" in named:
                        named["PlayMode"] = PLAY_MODE.get(named["PlayMode"], named["PlayMode"])
                    entries = reach.get((fname, off), set()) if fname.startswith("ExecuteUbergraph_") else {fname}
                    roots = set()
                    for e in entries:
                        roots.update(entry_chain(e, calls, uber_calls))
                    anim = named.get("InAnimation") or named.get("Animation")
                    # ForEach over a literal array of animations: Array_Get(<array>, i, <item>) in this
                    # block, the array filled by EX_SetArray of instance variables in this function
                    if anim and anim.startswith("local:CallFunc_Array_Get_Item"):
                        item = anim[6:]
                        arr = None
                        for st in b["stmts"]:
                            for x, _ in walk(st):
                                if call_name(x.text) == "Array_Get" and len(x.kids) >= 3 and x.kids[2].text.endswith("[%s]" % item):
                                    arr = x.kids[0].text
                        if arr:
                            elems = []
                            for b2 in f["blocks"].values():
                                for st in b2["stmts"]:
                                    if st.text == "EX_SetArray" and st.kids and st.kids[0].text == arr:
                                        elems += [render(k, ctx) for k in st.kids[1:]]
                            if elems:
                                anim = "switch(%s; %s)" % (arr, " | ".join("%d=>%s" % (i, e) for i, e in enumerate(elems)))
                    sites.append({
                        "listing": "ui_logic/cfg/" + rel + ".txt",
                        "blueprint": "/Game/" + rel,
                        "function": fname, "block": off, "offset": n.off,
                        "call": cn,
                        "target": render(ctxobj, ctx) if ctxobj is not None else "self",
                        "animation_expr": anim,
                        "args": named,
                        "reached_from": sorted(readable_event(e, delegates) for e in entries),
                        "root_entries": sorted(readable_event(e, delegates) for e in roots),
                    })
    return sites


def main():
    all_sites = []
    for path in sorted(glob.glob(os.path.join(CFG, "**", "*.txt"), recursive=True)):
        txt = open(path, encoding="utf-8", errors="replace").read()
        if not re.search(r"->(PlayAnimation|StopAnimation|ReverseAnimation|PauseAnimation|SetPlaybackSpeed|SetNumLoopsToPlay|SetAnimationCurrentTime|IsAnimationPlaying|GetAnimationCurrentTime|StopAllAnimations|BindToAnimation|CreatePlayAnimation|QueuePlayAnimation)|TryPlayWidgetAnimation", txt):
            continue
        all_sites += analyse_listing(path)

    # map animations
    anim_files = {}
    by_name = {}
    for f in glob.glob(os.path.join(ANIM, "**", "*.json"), recursive=True):
        if os.path.basename(f).startswith("_") or os.sep + "_config" in f:
            continue
        d = json.load(open(f, encoding="utf-8"))
        anim_files[d["widget"]] = (f, d)
        for a in d["animations"]:
            by_name.setdefault(a["variable"], []).append(d["widget"])
            a["triggers"] = []

    unresolved = []
    expanded = []
    for s in all_sites:
        expr = s["animation_expr"]
        if expr and expr.startswith("switch("):
            for c in re.findall(r"=>([^|)]+)", expr):
                c = c.strip()
                if c and not c.startswith(("local:", "None")):
                    s2 = dict(s, animation_expr=c, via_switch=expr)
                    expanded.append(s2)
            s["animation_expr"] = None
            s["note"] = "select node; expanded into one site per selectable animation"
        expanded.append(s)
    all_sites = expanded
    for s in all_sites:
        expr = s["animation_expr"]
        if not expr:
            continue
        if s["blueprint"].endswith("/AbioticFunctionLibrary") and expr.startswith("local:"):
            s["note"] = "inside the helper TryPlayWidgetAnimation itself; callers are listed separately"
            continue
        var = expr.split(".")[-1]
        mimp = re.search(r"import (/Game/[^ >]+)->", expr)
        owner = None
        if s["target"] == "self" and "." not in expr:
            owner = s["blueprint"] if s["blueprint"] in anim_files and var in by_name and s["blueprint"] in by_name[var] else None
        if owner is None:
            cands = by_name.get(var, [])
            # element of this widget's tree whose class owns the animation
            tree_owner = None
            obj = expr.rsplit(".", 1)[0] if "." in expr else (s["target"] if s["target"] != "self" else None)
            if obj:
                t3d = os.path.join(ROOT, "ui_source", s["blueprint"][6:] + ".class.t3d")
                if os.path.exists(t3d):
                    txt = ea.read_text(t3d)
                    m = re.search(r'Begin Object Class=(/Game/[^ ]+) Name="%s"' % re.escape(obj.split(".")[-1]), txt)
                    if m:
                        tree_owner = m.group(1).rsplit(".", 1)[0]
            if mimp and mimp.group(1) in cands:
                tree_owner = mimp.group(1)
            if tree_owner in cands:
                owner = tree_owner
            elif len(cands) == 1:
                owner = cands[0]
                s["owner_resolution"] = "unique animation name"
            elif s["blueprint"] in cands:
                owner = s["blueprint"]
        s["animation_owner"] = owner
        s["animation"] = var
        if owner is None:
            unresolved.append(s)
            continue
        f, d = anim_files[owner]
        for a in d["animations"]:
            if a["variable"] == var:
                a["triggers"].append({k: s[k] for k in ("listing", "blueprint", "function", "block", "offset", "call", "target", "args", "reached_from", "root_entries") if k in s} | ({"via_switch": s["via_switch"]} if "via_switch" in s else {}))
    for f, d in anim_files.values():
        with open(f, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(d, fh, indent=1)
    played = sum(1 for f, d in anim_files.values() for a in d["animations"]
                 if any(t["call"].startswith(("Play", "CreatePlay", "QueuePlay", "TryPlay")) for t in a["triggers"]))
    never = [(d["widget"], a["name"]) for f, d in anim_files.values() for a in d["animations"] if not a["triggers"]]
    summary = {"call_sites": len(all_sites), "unresolved_call_sites": len(unresolved),
               "animations_played_by_code": played, "animations_without_any_reference": len(never)}
    with open(os.path.join(ANIM, "_triggers.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump({"summary": summary, "never_referenced": never, "unresolved": unresolved, "sites": all_sites}, fh, indent=1)
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
