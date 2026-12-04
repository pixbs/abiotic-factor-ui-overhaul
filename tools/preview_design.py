"""Builds preview/index.html from a generated artboard, pointing at local texture / font files.
    python -I tools/preview_design.py <artboard.dc.html>
Serve the preview folder (see .claude/launch.json) to look at it in a browser."""
import json, os, re, shutil, sys
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
s = open(sys.argv[1], encoding="utf-8").read()
m = json.load(open(os.path.join(root, "tools", "design_assets.json")))
out = os.path.join(root, "preview")
os.makedirs(os.path.join(out, "a"), exist_ok=True)
for local, url in m.items():
    name = url.rsplit("/", 1)[-1] + os.path.splitext(local)[1].replace(".ufont", ".ttf")
    shutil.copy(local, os.path.join(out, "a", name))
    s = s.replace(url, "a/" + name)
style = re.search(r"<helmet>\s*<style>(.*?)</style>", s, re.S).group(1)
body = s[s.index("</helmet>") + 9:s.index("</x-dc>")]
open(os.path.join(out, "index.html"), "w", encoding="utf-8").write(
    '<!doctype html><html><head><meta charset="utf-8"><style>%s</style></head><body>%s</body></html>' % (style, body))
