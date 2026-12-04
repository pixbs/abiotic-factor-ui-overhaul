"""Reads where the mod drew each probed node, from a screen capture of a colour-probe pass (dev console "probe").

    python -I tools/uio_measure.py <capture.bmp> <mod/.dev/probe.json> <measured.json> [baseline.bmp]

Each node of the pass is one flat colour; its rectangle is the bounding box of that colour, in screen pixels.
baseline.bmp: the same screen without the probe; a pixel that looks the same in both is not the probe's (the game's
own HUD shows flat colours too).
Results are merged into measured.json (one pass per depth of the tree).
"""
import json
import os
import struct
import sys

LEVELS = (0, 64, 128, 191, 255)
TOLERANCE = 6
NEAR = 24      # screen pixels: wider than anything that crosses a node in the same pass


def level(value):
    for index, wanted in enumerate(LEVELS):
        if abs(value - wanted) <= TOLERANCE:
            return index
    return None


def main(capture, probe_path, out_path, baseline=None):
    data = open(capture, "rb").read()
    base = open(baseline, "rb").read() if baseline else None
    offset, = struct.unpack_from("<I", data, 10)
    width, height, _, bits = struct.unpack_from("<iiHH", data, 18)
    assert bits == 24, "24-bit BMP expected"
    stride = (width * 3 + 3) & ~3
    top_down = height < 0
    height = abs(height)
    probe = json.load(open(probe_path, encoding="utf-8"))
    wanted = {}
    for node in probe["nodes"]:
        key = tuple(LEVELS.index(c) for c in node["color"])
        wanted[key] = node["id"]
    lookup = [level(v) for v in range(256)]
    runs = {}
    for row in range(height):
        y = row if top_down else height - 1 - row
        line = data[offset + row * stride: offset + row * stride + width * 3]
        if base is not None:
            before = base[offset + row * stride: offset + row * stride + width * 3]
            if line == before:
                continue
            line = bytes(1 if a == b and line[i - i % 3:i - i % 3 + 3] == before[i - i % 3:i - i % 3 + 3] else a
                         for i, (a, b) in enumerate(zip(line, before)))      # unchanged pixels become near-black: no level 0 match
        for key in {(lookup[line[i + 2]], lookup[line[i + 1]], lookup[line[i]]) for i in range(0, width * 3, 3)}:
            if key not in wanted:
                continue
            xs = [i // 3 for i in range(0, width * 3, 3) if (lookup[line[i + 2]], lookup[line[i + 1]], lookup[line[i]]) == key]
            if len(xs) < 3 or xs[-1] - xs[0] != len(xs) - 1 and len(xs) < 8:      # stray pixels of the game's own picture
                continue
            runs.setdefault(wanted[key], []).append((y, xs[0], xs[-1]))
    boxes = {}
    for node_id, found in runs.items():        # the node is the largest block of its colour; the rest is the game's picture
        found.sort()
        blocks = []
        for y, x0, x1 in found:
            for block in blocks:
                if y - block[3] <= 1 and x0 <= block[2] and x1 >= block[0]:
                    block[0], block[2], block[3], block[4] = min(block[0], x0), max(block[2], x1), y, block[4] + x1 - x0 + 1
                    break
            else:
                blocks.append([x0, y, x1, y, x1 - x0 + 1])
        box = max(blocks, key=lambda b: b[4])[:4]
        grown = True
        while grown:                               # pieces of the node that another node of the pass lies across
            grown = False
            for block in blocks:
                near = block[0] <= box[2] + NEAR and block[2] >= box[0] - NEAR and block[1] <= box[3] + NEAR and block[3] >= box[1] - NEAR
                inside = block[0] >= box[0] and block[2] <= box[2] and block[1] >= box[1] and block[3] <= box[3]
                if near and not inside:
                    box = [min(box[0], block[0]), min(box[1], block[1]), max(box[2], block[2]), max(box[3], block[3])]
                    grown = True
        boxes[node_id] = box
    merged = json.load(open(out_path, encoding="utf-8")) if os.path.exists(out_path) else {"screen": [width, height], "nodes": {}}
    for node_id, (x0, y0, x1, y1) in boxes.items():
        merged["nodes"][node_id] = {"x": x0, "y": y0, "w": x1 - x0 + 1, "h": y1 - y0 + 1, "depth": probe["depth"]}
    json.dump(merged, open(out_path, "w", encoding="utf-8", newline="\n"), indent=1)
    missing = [n["id"] for n in probe["nodes"] if n["id"] not in boxes]
    print("depth %d: %d of %d nodes found%s" % (probe["depth"], len(boxes), len(probe["nodes"]), (", not seen: " + ", ".join(missing[:8])) if missing else ""))


if __name__ == "__main__":
    main(*sys.argv[1:5])
