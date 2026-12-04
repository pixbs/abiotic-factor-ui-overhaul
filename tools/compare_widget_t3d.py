"""Compares each element's properties, parent and slot between a game widget's .class.t3d and an exported mod widget
(the editor MCP's export_t3d), to check a copy made by copy_game_tree in mod_src/build.py.

    python -I tools/compare_widget_t3d.py <ui_source/...class.t3d> <exported mod widget .t3d>
"""
import re, sys, codecs
def blocks(path):
    raw = open(path, "rb").read()
    text = raw.decode("utf-16") if raw[:2] in (codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE) else raw.decode("utf-8", "replace")
    out, stack = {}, []
    for line in text.splitlines():
        b = re.match(r"\s*Begin Object (Class=\S+ )?Name=\"([^\"]+)\"", line)
        if b: stack.append(None if b.group(1) else b.group(2)); continue
        if re.match(r"\s*End Object", line):
            if stack: stack.pop()
            continue
        if stack and stack[-1]:
            m = re.match(r"\s*([A-Za-z_]\w*(?:\(\d+\))?)=(.*)", line)
            key = "/".join(n for n in stack if n)       # a slot's name is unique in its panel only
            if m: out.setdefault(key, {})[m.group(1)] = m.group(2)
    elements = {}
    for name, props in out.items():
        if "Content" in props and "Parent" in props:
            el = re.search(r"'(?:[^':]*:WidgetTree\.)?([^'.]+)'", props["Content"]).group(1)
            elements.setdefault(el, {}).update({"slot." + k: v for k, v in props.items() if k not in ("Content", "Parent")})
            elements[el]["parent"] = re.search(r"'(?:[^':]*:WidgetTree\.)?([^'.]+)'", props["Parent"]).group(1)
    for path, props in out.items():
        name = path.rsplit("/", 1)[-1]
        if "Content" in props and "Parent" in props:
            continue
        if name in elements or "Slots(0)" in props or "Slot" in props:
            elements.setdefault(name, {}).update({k: v for k, v in props.items() if k.split("(")[0] not in ("Slot", "Slots", "bIsVariable", "DisplayLabel", "bExpandedInDesigner")})
    return elements
game, ours = blocks(sys.argv[1]), blocks(sys.argv[2])
norm = lambda v: re.sub(r"/UIOverhaulf9WcN/Widgets/W_UIO_\w+|/Game/[\w/]+/W_\w+", "X", re.sub(r"W_UIO_\w+?_C|W_\w+_C", "X", v))
n = 0
for name in sorted(set(game) | set(ours)):
    g, o = game.get(name), ours.get(name)
    if g is None or o is None:
        n += 1; print("ONLY IN %s: %s" % ("ours" if g is None else "game", name)); continue
    for k in sorted(set(g) | set(o)):
        if norm(g.get(k, "<default>")) != norm(o.get(k, "<default>")):
            n += 1; print("DIFF %s.%s\n  game: %s\n  ours: %s" % (name, k, g.get(k, "<default>")[:220], o.get(k, "<default>")[:220]))
print("compared %d elements; %d differences" % (len(set(game) & set(ours)), n))
