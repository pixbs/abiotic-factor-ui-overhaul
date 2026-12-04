"""Lists .t3d properties of a widget that ui_layouts/<path>.json does not contain.
  python -I tools/lint_unconsumed.py Blueprints/Widgets/Inventory/W_PlayerInventory_Main
"""
import re, sys, json, os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")
def read_text(path):
    raw = open(path, "rb").read()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"): return raw.decode("utf-16")
    return raw.decode("utf-8", "replace")
asset = sys.argv[1]
t = read_text(ROOT + "/ui_source/" + asset + ".class.t3d")
stack = []; out = {}
for line in t.splitlines():
    s = line.strip()
    m = re.match(r'Begin Object (?:Class=(\S+) )?Name="([^"]+)"', s)
    if m: stack.append(m.group(2)); continue
    if s == "End Object": stack and stack.pop(); continue
    if stack:
        m = re.match(r'([A-Za-z_][A-Za-z0-9_ ]*)=', s)
        if m: out.setdefault(stack[-1], set()).add(m.group(1))
j = json.load(open(ROOT + "/ui_layouts/" + asset + ".json", encoding="utf-8"))
snake = lambda k: re.sub(r'(?<!^)(?=[A-Z])', '_', k).lower().replace('b_', '').replace('__', '_')
res = {}
for e in j["elements"]:
    have = set(e["props"].keys()) | set((e.get("slot") or {}).keys())
    for k in out.get(e["name"], ()):
        sk = snake(k)
        if not any(sk == h or sk.replace('_', '') == h.replace('_', '') for h in have):
            res.setdefault(k, []).append(e["name"])
for k, v in sorted(res.items()):
    print("%-28s %3d  %s" % (k, len(v), ", ".join(v[:4])))
