"""sRGB hex <-> SMB4 stored team colours (H1/H2, 2026-12-03).

The save (t_team_attributes optionType 3) and the committed colour pick hold LINEAR bytes as u32 ARGB; the game
shows the sRGB encode. Mirror of addon/smb4log/hexcolour.h (tests/run.py checks both give the same 256 values).
"""
import math
import re


def _dec(s):
    return s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4


def _enc(l):
    return l * 12.92 if l <= 0.0031308 else 1.055 * l ** (1 / 2.4) - 0.055


def shown(lin):
    """sRGB byte the game shows for a stored linear byte."""
    return max(0, min(255, math.floor(_enc(lin / 255) * 255 + 0.5)))


def linear(srgb):
    """Linear byte to store for a wanted sRGB byte (floor/ceil, whichever the game shows closer; ties: lower)."""
    x = _dec(srgb / 255) * 255
    f = math.floor(x)
    if f >= 255:
        return 255
    df, dc = abs(_enc(f / 255) * 255 - srgb), abs(_enc((f + 1) / 255) * 255 - srgb)
    return f + 1 if dc < df else f


def parse(s):
    """'#1E5AA8', '1e5aa8', '0x1E5AA8', '#F00' -> 0xRRGGBB; ValueError otherwise."""
    m = re.fullmatch(r'\s*(?:#|0[xX])?([0-9a-fA-F]{6}|[0-9a-fA-F]{3})\s*', s)
    if not m:
        raise ValueError(f'not a hex colour: {s!r}')
    d = m.group(1)
    return int(''.join(c * 2 for c in d) if len(d) == 3 else d, 16)


def stored(rgb):
    """0xRRGGBB (sRGB) -> u32 ARGB as the game stores it."""
    return 0xFF000000 | linear(rgb >> 16 & 255) << 16 | linear(rgb >> 8 & 255) << 8 | linear(rgb & 255)


def display(argb):
    """Stored u32 ARGB -> 0xRRGGBB the game shows."""
    return shown(argb >> 16 & 255) << 16 | shown(argb >> 8 & 255) << 8 | shown(argb & 255)
