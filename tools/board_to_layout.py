"""Turns a measured board (tools/board_measure.py) into the layout the mod's build script reads.

    python -I tools/board_to_layout.py <measured.json> <out layout.json> [assets.json]

Kept: boxes, icons, texts, item slots and noted areas (data-note), with their board position in the 1920x1080 inventory canvas.
Dropped: the board's sample content (item pictures, counts and bars inside slots, the character picture).
assets.json maps an icon's blob id to a game asset path; an icon without one is written with "asset": null.
"""
import json
import re
import sys

GROUPS = {"header": "Header", "footer": "Footer"}
SECTIONS = ["Player", "Backpack", "Container"]


def rgba(css, opacity=1.0):
    n = [float(x) for x in re.findall(r"[\d.]+", css)]
    return [int(n[0]), int(n[1]), int(n[2]), round((n[3] if len(n) > 3 else 1.0) * opacity, 3)]


def main(measured, out, assets_path=None):
    d = json.load(open(measured, encoding="utf-8"))
    assets = json.load(open(assets_path, encoding="utf-8")) if assets_path else {}
    els = d["elements"]
    slot_size = d["vals"].get("slot")
    section_of, group_of, in_slot = {}, {}, set()
    sections = [e["i"] for e in els if e["tag"] == "section"]
    parents = {e["parent"] for e in els if e["tag"] != "br"}
    items, counts = [], {}

    def name(group, kind):
        counts[(group, kind)] = counts.get((group, kind), 0) + 1
        return "%s_%s_%d" % (group, kind, counts[(group, kind)])

    for e in els:
        p = e["parent"]
        group = group_of.get(p, "Root")
        if e["tag"] in GROUPS:
            group = GROUPS[e["tag"]]
        elif e["i"] in sections:
            group = SECTIONS[sections.index(e["i"])]
        group_of[e["i"]] = group
        if p in in_slot:
            in_slot.add(e["i"])                      # sample content of a slot
            continue
        if e["tag"] in ("img", "br") or e["w"] <= 0 or e["h"] <= 0:
            continue
        box = {"x": e["x"], "y": e["y"], "w": e["w"], "h": e["h"]}
        classes = (e.get("cls") or "").split()
        corner = next((int(c[3:]) for c in classes if re.fullmatch(r"px-\d+", c)), 0)
        opacity = float(e.get("opacity") or 1)
        is_slot = "px-10" in classes and abs(e["w"] - e["h"]) < 0.5 and e["w"] >= 60 and e.get("bg")
        if e.get("import"):
            items.append(dict(box, kind="key", name=name(group, "Key"), group=group, component=e["import"], label=e.get("label"),
                              color=rgba(e["importColor"]) if e.get("importColor", "").startswith("rgb") else e.get("importColor")))
            continue
        if is_slot:
            in_slot.add(e["i"])
            items.append(dict(box, kind="slot", name=name(group, "Slot"), group=group, color=rgba(e["bg"], opacity), corner=corner,
                              border=e.get("border")))
            continue
        if e.get("mask") and e.get("bg"):
            items.append(dict(box, kind="icon", name=name(group, "Icon"), group=group, color=rgba(e["bg"], opacity),
                              blob=e["mask"], asset=assets.get(e["mask"]), cls=[c for c in classes if c.startswith("m-")]))
        elif e.get("bg"):
            items.append(dict(box, kind="box", name=name(group, "Box"), group=group, color=rgba(e["bg"], opacity), corner=corner))
        elif e.get("note") or e.get("ref"):               # a noted part, or one the board's script sizes (ref)
            items.append(dict(box, kind="area", name=name(group, "Area"), group=group, note=e.get("note"), ref=e.get("ref")))
        if not e.get("texts") and e["i"] not in parents and any(re.fullmatch(r"t-\w+", c) for c in classes):      # a text the board leaves empty
            size, weight = e["font"].split()
            items.append({"kind": "text", "name": name(group, "Text"), "group": group, "x": e["x"], "y": e["y"], "w": e["w"], "h": e["h"],
                          "text": "", "px": float(size.replace("px", "")), "bold": int(weight) >= 600, "align": "start",
                          "color": rgba(e["color"], opacity)})
        for t in e.get("texts", []):
            items.append({"kind": "text", "name": name(group, "Text"), "group": group, "x": t["x"], "y": t["y"], "w": t["w"], "h": t["h"],
                          "text": t["text"].upper() if t.get("transform") == "uppercase" else t["text"],
                          "px": float(t["size"].replace("px", "")), "bold": int(t["weight"]) >= 600, "align": t["align"],
                          "color": rgba(e["color"], opacity)})
    layout = {"board": d["board"], "size": d["size"], "slot": slot_size, "groups": ["Root", "Header"] + SECTIONS + ["Footer"], "items": items}
    json.dump(layout, open(out, "w", encoding="utf-8", newline="\n"), indent=1)
    kinds = {}
    for it in items:
        kinds[it["kind"]] = kinds.get(it["kind"], 0) + 1
    print("%d items %s; icons without asset: %d" % (len(items), kinds, sum(1 for it in items if it["kind"] == "icon" and not it["asset"])))


if __name__ == "__main__":
    main(*sys.argv[1:4])
