#!/usr/bin/env python3
"""生成 落袋.app 图标（纯扁平渐变圆角底 + 白色落袋箭头 + 承接口）。"""
from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent


def build_icon() -> Path:
    S = 1024
    grad = Image.new("RGBA", (S, S))
    gd = ImageDraw.Draw(grad)
    for y in range(S):
        t0 = y / S
        for x0 in range(0, S, 4):
            t = (t0 + x0 / S) / 2
            r = int(94 + (55 - 94) * t)
            g = int(142 + (208 - 142) * t)
            b = int(255 + (178 - 255) * t)
            gd.line([(x0, y), (x0 + 4, y)], fill=(r, g, b, 255))
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle([64, 64, S - 64, S - 64], radius=205, fill=255)
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    img.paste(grad, (0, 0), mask)

    d = ImageDraw.Draw(img)
    WHITE = (255, 255, 255, 255)
    d.rounded_rectangle([455, 225, 569, 509], radius=52, fill=WHITE)
    d.polygon([(330, 431), (512, 623), (694, 431),
               (618, 359), (512, 469), (406, 359)], fill=WHITE)
    d.line([(300, 721), (300, 776), (724, 776), (724, 721)], fill=WHITE, width=52, joint="curve")
    out = ROOT / "icon.png"
    img.save(out)
    return out


if __name__ == "__main__":
    p = build_icon()
    print("icon ok:", p)
