"""
Bake a UI material whose output depends on a texture parameter into a PNG, for the generator's MATERIAL_BAKES.

    python -I tools/material_bake.py blueprint <icon.png> <out.png>

blueprint: /Game/Textures/GUI/M_IconImage_Blueprint (instance of M_IconImage, ui_anim/_materials/Textures/GUI/M_IconImage_Blueprint.t3d):
  static switch Blueprint = True, BlueprintColor = (0.076905, 0.371036, 1). Graph (ui_source/_materials_M_IconImage.t3d):
  emissive = BlueprintColor * (1 - Desaturation(IconImage.rgb)) + (1 - (Lines.rgb - Lines.a)) + 0.15 * TilingNoise05.rgb, opacity = IconImage.a
  Desaturation: LuminanceFactors (0.3, 0.59, 0.11), Fraction 1. Lines = Textures/GUI/Research/research_bp_lines (rgb white, alpha = lines).
  Not baked: the 0.15 * TilingNoise05 term (/Engine/MapTemplates/TilingNoise05 is not in the game's containers).
  Maths in linear colour (sRGB textures decoded on sampling), result clamped and encoded to sRGB.
"""
import os
import struct
import sys
import zlib

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from extract_textures import write_png  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LINES = os.path.join(ROOT, "extracted", "Textures", "GUI", "Research", "research_bp_lines.png")
BLUEPRINT_COLOR = np.array([0.076905, 0.371036, 1.0])
LUMINANCE = np.array([0.3, 0.59, 0.11])


def read_png(path):
    """8-bit RGB / RGBA / grey PNG -> float array (h, w, 4) in 0..1."""
    data = open(path, "rb").read()
    pos, idat = 8, b""
    while pos < len(data):
        n, = struct.unpack(">I", data[pos:pos + 4])
        tag, body = data[pos + 4:pos + 8], data[pos + 8:pos + 8 + n]
        pos += 12 + n
        if tag == b"IHDR":
            w, h, depth, ctype = struct.unpack(">IIBB", body[:10])
        elif tag == b"IDAT":
            idat += body
    if depth != 8:
        raise SystemExit("%s: %d-bit PNG not handled" % (path, depth))
    ch = {6: 4, 2: 3, 0: 1, 4: 2}[ctype]
    raw = np.frombuffer(zlib.decompress(idat), dtype=np.uint8).reshape(h, 1 + w * ch)
    out = np.zeros((h, w * ch), dtype=np.int32)
    prev = np.zeros(w * ch, dtype=np.int32)
    for y in range(h):
        f, line = raw[y, 0], raw[y, 1:].astype(np.int32)
        if f == 0:
            cur = line
        elif f == 2:
            cur = (line + prev) & 255
        else:
            cur = np.zeros_like(line)
            for x in range(w * ch):
                a = cur[x - ch] if x >= ch else 0
                b, c = prev[x], (prev[x - ch] if x >= ch else 0)
                if f == 1:
                    p = a
                elif f == 3:
                    p = (a + b) // 2
                else:
                    pp = a + b - c
                    pa, pb, pc = abs(pp - a), abs(pp - b), abs(pp - c)
                    p = a if pa <= pb and pa <= pc else b if pb <= pc else c
                cur[x] = (line[x] + p) & 255
        out[y], prev = cur, cur
    px = out.reshape(h, w, ch).astype(np.float64) / 255.0
    if ch == 1:
        px = np.concatenate([px, px, px, np.ones_like(px)], axis=-1)
    elif ch == 2:
        px = np.concatenate([px[..., :1]] * 3 + [px[..., 1:]], axis=-1)
    elif ch == 3:
        px = np.concatenate([px, np.ones((h, w, 1))], axis=-1)
    return px


def srgb_to_linear(c):
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def linear_to_srgb(c):
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1 / 2.4) - 0.055)


def resample(img, h, w):
    """Nearest texel for UVs 0..1 over an h x w target (texture coordinate 0 of a UI quad)."""
    ys = np.minimum((np.arange(h) + 0.5) * img.shape[0] // h, img.shape[0] - 1).astype(int)
    xs = np.minimum((np.arange(w) + 0.5) * img.shape[1] // w, img.shape[1] - 1).astype(int)
    return img[ys][:, xs]


def bake_blueprint(icon_png, out_png):
    icon = read_png(icon_png)
    h, w = icon.shape[:2]
    lines = resample(read_png(LINES), h, w)
    grey = srgb_to_linear(icon[..., :3]) @ LUMINANCE
    rgb = BLUEPRINT_COLOR * (1 - grey)[..., None] + (1 - (lines[..., :3] - lines[..., 3:4]))
    rgb = linear_to_srgb(np.clip(rgb, 0, 1))
    rgba = np.concatenate([rgb, icon[..., 3:4]], axis=-1)
    write_png(out_png, np.round(rgba * 255).astype(np.uint8))


if __name__ == "__main__":
    if len(sys.argv) != 4 or sys.argv[1] != "blueprint":
        raise SystemExit(__doc__)
    bake_blueprint(sys.argv[2], sys.argv[3])
