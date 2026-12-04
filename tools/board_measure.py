"""Measures a design-canvas board: renders the .dc.html in headless Chrome at its preview size and writes every element's
box, colours, font and text as JSON, so a widget layout can be generated from the design instead of placed by hand.

    python -I tools/board_measure.py <board.dc.html> <out.json> [render.png]

The board's own script (its DCLogic class) is run as written; only the canvas runtime around it is replaced:
{{name}} values come from renderVals(), ref callbacks get their elements, <dc-import> becomes a box of its hint-size.
Fonts: the board's @font-face rules are pointed at fonts/texgyreadventor-*.ttf by weight.
"""
import json
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHROME = os.environ.get("CHROME", r"C:\Program Files\Google\Chrome\Application\chrome.exe")
FONTS = {"400": "texgyreadventor-regular.ttf", "700": "texgyreadventor-bold.ttf"}

PAGE = """<!doctype html><html><head><meta charset="utf-8"><style>%(style)s</style></head>
<body><div id="root" style="width:%(width)dpx;height:%(height)dpx;overflow:hidden"></div><pre id="out" style="display:none"></pre>
<script>
const TEMPLATE = %(template)s;
const SCRIPT = %(script)s;
class DCLogic {
  constructor() { this.state = {}; this.props = {}; }
  setState(s) { this.state = Object.assign({}, this.state, s); this.changed = true; }
}
const Component = new Function("DCLogic", SCRIPT + "\\nreturn Component;")(DCLogic);
const c = new Component();
c.ro = { observe() {}, unobserve() {}, disconnect() {} };
const root = document.getElementById("root");
function render() {
  const v = c.renderVals();
  root.innerHTML = TEMPLATE
    .replace(/ref="\\{\\{\\s*(\\w+)\\s*\\}\\}"/g, 'data-ref="$1"')
    .replace(/\\{\\{\\s*(\\w+)\\s*\\}\\}/g, (m, k) => v[k]);
  root.querySelectorAll("[data-ref]").forEach((el) => v[el.dataset.ref](el));
}
function num(x) { return Math.round(x * 100) / 100; }
function measure() {
  const out = [], index = new Map();
  const walk = (el, parent) => {
    const r = el.getBoundingClientRect(), s = getComputedStyle(el);
    if (s.display === "none") return;
    const i = out.length;
    index.set(el, i);
    const mask = (s.maskImage || s.webkitMaskImage || "").match(/_blob\\/([0-9a-f]{32})/);
    const item = {
      i, parent, tag: el.tagName.toLowerCase(), cls: el.className || undefined,
      x: num(r.left), y: num(r.top), w: num(r.width), h: num(r.height),
      bg: s.backgroundColor === "rgba(0, 0, 0, 0)" ? undefined : s.backgroundColor,
      color: s.color, opacity: s.opacity === "1" ? undefined : s.opacity, font: s.fontSize + " " + s.fontWeight,
      radius: s.borderTopLeftRadius === "0px" ? undefined : s.borderTopLeftRadius,
      border: s.borderTopWidth === "0px" ? undefined : s.borderTopWidth + " " + s.borderTopStyle + " " + s.borderTopColor,
      mask: mask ? mask[1] : undefined,
      import: el.dataset.import, label: el.dataset.label, importColor: el.dataset.color,
      note: el.dataset.note, ref: el.dataset.ref, aria: el.getAttribute("aria-label") || undefined,
      title: el.getAttribute("title") || undefined, css: el.getAttribute("style") || undefined,
      flow: [s.display, s.position, s.flexDirection, s.justifyContent, s.alignItems, s.alignSelf, s.columnGap, s.rowGap,
             s.flexGrow, s.flexShrink, s.flexBasis, s.paddingTop, s.paddingRight, s.paddingBottom, s.paddingLeft,
             s.marginTop, s.marginRight, s.marginBottom, s.marginLeft, s.overflow, s.gridTemplateColumns].join("|"),
      texts: [],
    };
    for (const n of el.childNodes) {
      if (n.nodeType !== 3 || !n.textContent.trim()) continue;
      const range = document.createRange();
      range.selectNodeContents(n);
      const t = range.getBoundingClientRect();
      item.texts.push({ text: n.textContent.trim(), x: num(t.left), y: num(t.top), w: num(t.width), h: num(t.height),
        size: s.fontSize, weight: s.fontWeight, line: s.lineHeight, align: s.textAlign, transform: s.textTransform === "none" ? undefined : s.textTransform });
    }
    if (!item.texts.length) delete item.texts;
    out.push(item);
    for (const ch of el.children) walk(ch, i);
  };
  for (const ch of root.children) walk(ch, -1);
  return out;
}
Promise.all([...new Set([...document.fonts].map((f) => f.weight))].map((w) => document.fonts.load(w + " 16px Adventor"))).then(() => {
  for (let k = 0; k < 12 && c.fit; k++) { render(); c.changed = false; c.fit(); if (!c.changed) break; }     // boards that size themselves
  render();
  document.getElementById("out").textContent = JSON.stringify({ vals: Object.fromEntries(Object.entries(c.renderVals()).filter(([, v]) => typeof v !== "function")), fonts: [...document.fonts].map((f) => f.family + " " + f.weight + " " + f.status), elements: measure() });
  document.title = "measured";
});
</script></body></html>"""


def main(board, out_path):
    s = open(board, encoding="utf-8").read()
    style = re.search(r"<helmet>\s*<style>(.*?)</style>", s, re.S).group(1)
    template = s[s.index("</helmet>") + 9:s.index("</x-dc>")]
    script = re.search(r'<script type="text/x-dc"[^>]*>(.*?)</script>', s, re.S).group(1)
    props = json.loads(re.search(r"data-props='([^']*)'", s).group(1)).get("$preview", {})
    width, height = int(props.get("width", 1920)), int(props.get("height", 1080))

    def font(m):
        weight = re.search(r"font-weight:\s*(\d+)", m.group(0)).group(1)
        path = os.path.join(ROOT, "fonts", FONTS[weight]).replace(os.sep, "/")
        return re.sub(r"url\([^)]*\)", "url('file:///%s')" % path, m.group(0))

    style = re.sub(r"@font-face\{[^}]*\}", font, style)

    def imported(m):
        attrs = dict(re.findall(r'([\w-]+)="([^"]*)"', m.group(1)))
        w, h = attrs.get("hint-size", "0px,0px").split(",")
        return '<span data-import="%s" data-label="%s" data-color="%s" style="display:inline-block;flex-shrink:0;width:%s;height:%s"></span>' % (
            attrs.get("name", ""), attrs.get("label", attrs.get("side", "")), attrs.get("color", ""), w, h)

    template = re.sub(r"<dc-import([^>]*)>\s*</dc-import>", imported, template)
    template = template.replace("100vh", "%dpx" % height)     # the board fills its preview size, not Chrome's viewport
    page = PAGE % {"style": style, "template": json.dumps(template), "script": json.dumps(script), "width": width, "height": height}
    with tempfile.TemporaryDirectory() as tmp:
        html = os.path.join(tmp, "board.html")
        open(html, "w", encoding="utf-8").write(page)
        chrome = [CHROME, "--headless=new", "--disable-gpu", "--allow-file-access-from-files", "--hide-scrollbars",
                  "--window-size=%d,%d" % (width + 200, height + 300), "--virtual-time-budget=6000"]
        url = "file:///" + html.replace(os.sep, "/")
        dom = subprocess.run(chrome + ["--dump-dom", url], capture_output=True, timeout=120).stdout.decode("utf-8", "replace")
        if len(sys.argv) > 3:      # optional picture of the render, to compare with the board by eye
            subprocess.run(chrome + ["--screenshot=" + os.path.abspath(sys.argv[3]), url], capture_output=True, timeout=120)
    m = re.search(r'<pre id="out"[^>]*>(.*?)</pre>', dom, re.S)
    if not m or not m.group(1).strip():
        sys.exit("board did not render: no measurement in the page")
    import html as html_lib
    data = json.loads(html_lib.unescape(m.group(1)))
    data["board"] = os.path.basename(board)
    data["size"] = [width, height]
    json.dump(data, open(out_path, "w", encoding="utf-8", newline="\n"), indent=1)
    print("%d elements, vals %s, fonts %s" % (len(data["elements"]), data["vals"], data["fonts"]))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
