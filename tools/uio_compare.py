"""Compares the mod's measured screen (tools/uio_probe.sh) with a measured design board (tools/board_measure.py).

    python -I tools/uio_compare.py <mod/.dev/measured.json> <mod/boards/<board>.json> [tolerance, default 1.0]

Each mod node is paired with the board element whose box is nearest; the report lists the pairs that differ by more
than the tolerance (board px), largest first. Sizes are compared in the board's units: screen pixels / (screen width / board width).
"""
import json
import sys


def main(measured_path, board_path, tolerance=1.0):
    measured = json.load(open(measured_path, encoding="utf-8"))
    board = json.load(open(board_path, encoding="utf-8"))
    scale = measured["screen"][0] / float(board["size"][0])
    elements = [e for e in board["elements"] if e["w"] > 0 and e["h"] > 0]
    rows = []
    for node_id, n in measured["nodes"].items():
        box = [n["x"] / scale, n["y"] / scale, n["w"] / scale, n["h"] / scale]
        best = min(elements, key=lambda e: abs(e["x"] - box[0]) + abs(e["y"] - box[1]) + abs(e["w"] - box[2]) + abs(e["h"] - box[3]))
        delta = [box[0] - best["x"], box[1] - best["y"], box[2] - best["w"], box[3] - best["h"]]
        label = (best.get("title") or " ".join(t["text"] for t in best.get("texts", [])) or best["tag"] + "." + (best.get("cls") or ""))[:24]
        rows.append((max(abs(d) for d in delta), node_id, box, best, delta, label))
    rows.sort(key=lambda r: -r[0])
    off = [r for r in rows if r[0] > float(tolerance)]
    print("scale %.4f | %d nodes | %d within %.1f px | %d differ" % (scale, len(rows), len(rows) - len(off), float(tolerance), len(off)))
    for worst, node_id, box, best, delta, label in off:
        print("%-26s ours %7.1f %7.1f %6.1f x %5.1f | board %7.1f %7.1f %6.1f x %5.1f (%s) | d %+.1f %+.1f %+.1f %+.1f" % (
            node_id, box[0], box[1], box[2], box[3], best["x"], best["y"], best["w"], best["h"], label, *delta))


if __name__ == "__main__":
    main(*sys.argv[1:4])
