import os, re, collections, sys
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
def read_text(p):
    raw = open(p, "rb").read()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16")
    return raw.decode("utf-8", "replace")
classes = collections.Counter(); props = collections.Counter(); files = 0; anims = 0
propnames = collections.Counter()
for dp, dn, fn in os.walk(os.path.join(ROOT, "ui_source")):
    for f in fn:
        if not f.endswith(".class.t3d"): continue
        t = read_text(os.path.join(dp, f))
        n = len(re.findall(r"Begin Object Class=/Script/UMG.WidgetAnimation ", t))
        if n: files += 1; anims += n
        for m in re.finditer(r"Begin Object Class=(/Script/[\w.]+) Name=\"[^\"]+\" ExportPath=\"[^']+'[^']*_INST\.", t):
            classes[m.group(1)] += 1
        for m in re.finditer(r"PropertyBinding=\(PropertyName=\"([^\"]+)\",PropertyPath=\"([^\"]+)\"", t):
            propnames[m.group(2)] += 1
print(files, anims)
for k, v in classes.most_common(): print(v, k)
for k, v in propnames.most_common(): print(v, k)
