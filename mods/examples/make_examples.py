"""Regenerate the example mods' own art (no game data involved).
Run: python -I mods/examples/make_examples.py    -> mods/examples/bat-stripes/masks/stripes.png"""
import os
import site
import sys

sys.path.append(site.getusersitepackages())
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
SIZE = 1024                      # Bat_Wood_ALB is 1024x1024 (smb4assets.py find Bat_Wood_ALB)
os.makedirs(os.path.join(HERE, "bat-stripes", "masks"), exist_ok=True)
y = np.arange(SIZE)[:, None]
stripes = (((y // 64) % 2) * 255).astype(np.uint8).repeat(SIZE, 1)     # 8 bands across the texture's height
Image.fromarray(stripes, "L").save(os.path.join(HERE, "bat-stripes", "masks", "stripes.png"), optimize=True)
print("wrote masks/stripes.png")

# template placeholder: an obvious orange/navy check (replace with your own art)
T = os.path.join(HERE, "..", "template", "textures")
os.makedirs(T, exist_ok=True)
yy, xx = np.mgrid[0:SIZE, 0:SIZE]
on = ((xx // 128) + (yy // 128)) % 2 == 0
img = np.zeros((SIZE, SIZE, 3), np.uint8)
img[on] = (240, 120, 20)
img[~on] = (20, 30, 90)
Image.fromarray(img, "RGB").save(os.path.join(T, "my_bat.png"), optimize=True)
print("wrote template/textures/my_bat.png")
# logo-xbl/logos/xbl.png is the XBL league's logo (added by hand, not generated)
