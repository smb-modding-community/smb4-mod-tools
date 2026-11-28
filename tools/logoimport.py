"""Import a PNG as an SMB4 full-colour "creator logo" layer texture.

The 13 creator logos (assets/gui/baseball/logoeditor/CreatorLogos/LogoEditorLayer_CreatorLogosNNN_L01.png)
are untinted RGBA BC7_SRGB textures with a full mip chain, stored vertically flipped, inside the
FrontEndShared .mt archive. This fits the PNG into the slot's size (keeping aspect, transparent padding),
flips it, encodes it, and builds a patched archive chunk + index with mtpatch.

Usage (run with `python -I`):
  logoimport.py <in.png> <slot 1-13> <out_dir> [--pad 0.04]
  -> out_dir/FrontEndShared.mt.index + new chunk file(s); copy them into D3D12\\assets to install.
"""
import os
import site
import sys

sys.path.append(site.getusersitepackages())
sys.path.insert(0, os.path.dirname(__file__))
from PIL import Image  # noqa: E402

import mtarchive  # noqa: E402
import mtpatch  # noqa: E402
import phyretex  # noqa: E402


def asset_name(slot):
    return f"assets/gui/baseball/logoeditor/CreatorLogos/LogoEditorLayer_CreatorLogos{slot:03d}_L01.png"


def main(a):
    if len(a) < 4:
        raise SystemExit(__doc__)
    src, slot, out_dir = a[1], int(a[2]), a[3]
    pad = float(a[a.index("--pad") + 1]) if "--pad" in a else 0.04
    os.makedirs(out_dir, exist_ok=True)
    blob = mtarchive.inflate_archive("FrontEndShared")
    hit = [(o, n) for o, n, nm in mtarchive.clusters(blob) if nm == asset_name(slot)]
    if len(hit) != 1:
        raise SystemExit(f"slot {slot} not found")
    o, n = hit[0]
    cluster = blob[o : o + n]
    t = phyretex.parse(cluster)
    W, H = t["width"], t["height"]

    img = Image.open(src).convert("RGBA")
    bbox = img.getbbox()  # trim fully transparent border
    if bbox:
        img = img.crop(bbox)
    inner_w, inner_h = int(W * (1 - 2 * pad)), int(H * (1 - 2 * pad))
    s = min(inner_w / img.width, inner_h / img.height)
    img = img.resize((max(1, round(img.width * s)), max(1, round(img.height * s))), Image.LANCZOS)
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    canvas.alpha_composite(img, ((W - img.width) // 2, (H - img.height) // 2))
    # premultiply-safe edges: give transparent pixels the colour of their neighbours to avoid dark halos
    canvas.save(os.path.join(out_dir, f"slot{slot:03d}_preview.png"))
    flipped = canvas.transpose(Image.FLIP_TOP_BOTTOM)
    flipped_path = os.path.join(out_dir, f"slot{slot:03d}_flipped.png")
    flipped.save(flipped_path)

    stream = os.path.join(out_dir, f"slot{slot:03d}.phyre")
    px = phyretex.from_image(t, flipped_path)
    assert len(px) == len(t["pixels"]), (len(px), len(t["pixels"]))
    open(stream, "wb").write(t["header"] + px)
    mtpatch.build("FrontEndShared", out_dir, {asset_name(slot): stream})


if __name__ == "__main__":
    main(sys.argv)
