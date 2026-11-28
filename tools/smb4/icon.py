"""The mod manager's icon (a baseball on a navy tile), drawn in code so no image file has to be shipped.

    python -I tools/smb4/icon.py out.ico      # write a Windows .ico (16-256 px) for the exe build
"""
import math
import os
import site
import sys

if not getattr(sys, "frozen", False) and site.ENABLE_USER_SITE is False:  # -I drops user site-packages
    sys.path.append(site.getusersitepackages())

from PIL import Image, ImageDraw  # noqa: E402

SIZES = (16, 24, 32, 48, 64, 128, 256)


def draw(size=256):
    s = 4 * size  # draw large, then shrink for smooth edges
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, s - 1, s - 1), radius=s // 5, fill=(22, 42, 84, 255))
    c, r = s / 2, s * 0.36
    d.ellipse((c - r, c - r, c + r, c + r), fill=(250, 250, 245, 255), outline=(200, 200, 190, 255), width=s // 64)
    red = (200, 30, 40, 255)
    w = max(2, s // 40)
    for side in (-1, 1):  # two seams curving in from left and right
        pts = []
        for i in range(41):
            t = -1 + i / 20
            y = c + t * r * 0.8
            x = c + side * (r * 0.62 - r * 0.38 * (1 - t * t))
            pts.append((x, y))
        d.line(pts, fill=red, width=w)
        for i in range(3, 39, 4):  # stitches across each seam
            (x0, y0), (x1, y1) = pts[i - 1], pts[i + 1]
            a = math.atan2(y1 - y0, x1 - x0) + math.pi / 2
            x, y = pts[i]
            L = s * 0.035
            d.line((x - L * math.cos(a), y - L * math.sin(a), x + L * math.cos(a), y + L * math.sin(a)),
                   fill=red, width=max(1, w // 2))
    return im.resize((size, size), Image.LANCZOS)


def write_ico(path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    draw(256).save(path, format="ICO", sizes=[(n, n) for n in SIZES])
    return path


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    print(write_ico(sys.argv[1]))
