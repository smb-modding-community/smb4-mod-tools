"""Edit steps: build a mod's texture or sound FROM THE PLAYER'S OWN ORIGINAL, so a mod never ships game-derived bytes.

In mod.json, a texture / loose op takes "edit": [...] instead of "png"; a wwise op takes "edit": [...] instead of "wav".
The steps run in order on the original (decoded from the player's install at apply time).

Texture steps (images are the texture's top mip, RGBA 0-255; every PNG must have the texture's size):
  {"overlay": "art.png"}                       alpha-composite our art over the original
  {"multiply": [r, g, b]} | {"multiply": "x.png"}   multiply colour (0-255 = 0..1)
  {"hsv": {"h": degrees, "s": factor, "v": factor}} shift hue, scale saturation/brightness
  {"levels": {"gain": 1.2, "offset": -10}}     rgb * gain + offset (0-255 units)
  {"fill": [r, g, b] | [r, g, b, a]}           solid colour
  any step may add "mask": "mask.png" (greyscale, white = full effect) to limit where it applies.

Sound steps (the original embedded media, decoded with vgmstream; result = 16-bit PCM):
  {"gain_db": -6}                              volume
  {"lowpass": 2000} | {"highpass": 300}        one-pole filters (Hz)
  {"mix": "ping.wav", "gain_db": 0, "at": 0.0} add our sound (resampled / channel-matched), starting at `at` seconds
"""
import os
import shutil
import site
import subprocess
import sys
import tempfile
import wave

sys.path.append(site.getusersitepackages())
import numpy as np  # noqa: E402

TEX_STEPS = ("overlay", "multiply", "hsv", "levels", "fill")
AUDIO_STEPS = ("gain_db", "lowpass", "highpass", "mix")


class EditError(ValueError):
    pass


# ---------------------------------------------------------------- validation (no game needed)
def files_of(steps):
    """PNG/WAV files a step list references (relative to the mod folder)."""
    out = []
    for s in steps:
        for k in ("overlay", "mask", "mix"):
            if isinstance(s.get(k), str):
                out.append(s[k])
        if isinstance(s.get("multiply"), str):
            out.append(s["multiply"])
    return out


def check_steps(steps, kind):
    """kind 'texture' or 'audio'. Raises EditError with a readable message."""
    names = TEX_STEPS if kind == "texture" else AUDIO_STEPS
    if not isinstance(steps, list) or not steps:
        raise EditError("'edit' must be a non-empty list of steps")
    for j, s in enumerate(steps):
        if not isinstance(s, dict):
            raise EditError(f"edit step {j} must be an object")
        main = _main_keys(s, names)
        if len(main) != 1:
            raise EditError(f"edit step {j}: needs exactly one of {', '.join(names)} (got {sorted(s)})")
        k, v = main[0], s[main[0]]
        extra = set(s) - {k, "mask"} - ({"gain_db", "at"} if k == "mix" else set())
        if kind == "audio":
            if "mask" in s:
                raise EditError(f"edit step {j}: 'mask' is for textures")
        if extra:
            raise EditError(f"edit step {j} ({k}): unknown keys {sorted(extra)}")
        ok = {
            "overlay": isinstance(v, str),
            "multiply": isinstance(v, str) or _colour(v, 3),
            "hsv": isinstance(v, dict) and set(v) <= {"h", "s", "v"} and all(_num(x) for x in v.values()),
            "levels": isinstance(v, dict) and set(v) <= {"gain", "offset"} and all(_num(x) for x in v.values()),
            "fill": _colour(v, 3) or _colour(v, 4),
            "gain_db": _num(v),
            "lowpass": _num(v) and v > 0,
            "highpass": _num(v) and v > 0,
            "mix": isinstance(v, str),
        }[k]
        if not ok:
            raise EditError(f"edit step {j} ({k}): bad value {v!r}")


def _main_keys(s, names):
    """The step's own key(s); in a mix step, gain_db/at are modifiers."""
    return [k for k in s if k in names and not (k == "gain_db" and "mix" in s)]


def step_name(s):
    (k,) = _main_keys(s, TEX_STEPS + AUDIO_STEPS)
    return k


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _colour(v, n):
    return isinstance(v, list) and len(v) == n and all(_num(x) and 0 <= x <= 255 for x in v)


# ---------------------------------------------------------------- textures
def _load_rgba(path, size):
    from PIL import Image
    im = Image.open(path)
    if im.size != size:
        raise EditError(f"{os.path.basename(path)} is {im.size[0]}x{im.size[1]}, texture is {size[0]}x{size[1]}")
    return np.asarray(im.convert("RGBA"), np.float32) / 255.0


def _load_mask(path, size):
    from PIL import Image
    im = Image.open(path)
    if im.size != size:
        raise EditError(f"{os.path.basename(path)} is {im.size[0]}x{im.size[1]}, texture is {size[0]}x{size[1]}")
    return (np.asarray(im.convert("L"), np.float32) / 255.0)[..., None]


def _rgb_to_hsv(rgb):
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    mx, mn = rgb.max(-1), rgb.min(-1)
    d = mx - mn
    h = np.zeros_like(mx)
    nz = d > 1e-8
    rm = nz & (mx == r)
    gm = nz & (mx == g) & ~rm
    bm = nz & ~rm & ~gm
    h[rm] = ((g - b)[rm] / d[rm]) % 6
    h[gm] = (b - r)[gm] / d[gm] + 2
    h[bm] = (r - g)[bm] / d[bm] + 4
    h /= 6
    s = np.where(mx > 1e-8, d / np.maximum(mx, 1e-8), 0)
    return np.stack([h, s, mx], -1)


def _hsv_to_rgb(hsv):
    h, s, v = hsv[..., 0] * 6, hsv[..., 1], hsv[..., 2]
    i = np.floor(h).astype(int) % 6
    f = h - np.floor(h)
    p, q, t = v * (1 - s), v * (1 - s * f), v * (1 - s * (1 - f))
    table = [(v, t, p), (q, v, p), (p, v, t), (p, q, v), (t, p, v), (v, p, q)]
    out = np.zeros(hsv.shape, np.float32)
    for k, (a, b, c) in enumerate(table):
        m = i == k
        out[..., 0][m], out[..., 1][m], out[..., 2][m] = a[m], b[m], c[m]
    return out


def apply_texture(img, steps, folder):
    """img: PIL image of the original (any mode). Returns a PIL image in the same mode, same size."""
    from PIL import Image
    size, mode = img.size, img.mode
    cur = np.asarray(img.convert("RGBA"), np.float32) / 255.0
    for s in steps:
        k = step_name(s)
        v = s[k]
        new = cur.copy()
        if k == "overlay":
            o = _load_rgba(os.path.join(folder, v), size)
            a = o[..., 3:4]
            new[..., :3] = o[..., :3] * a + cur[..., :3] * (1 - a)
            new[..., 3:4] = a + cur[..., 3:4] * (1 - a)
        elif k == "multiply":
            c = _load_rgba(os.path.join(folder, v), size)[..., :3] if isinstance(v, str) else np.float32(v) / 255.0
            new[..., :3] = cur[..., :3] * c
        elif k == "hsv":
            hsv = _rgb_to_hsv(cur[..., :3])
            hsv[..., 0] = (hsv[..., 0] + v.get("h", 0) / 360.0) % 1.0
            hsv[..., 1] = np.clip(hsv[..., 1] * v.get("s", 1), 0, 1)
            hsv[..., 2] = np.clip(hsv[..., 2] * v.get("v", 1), 0, 1)
            new[..., :3] = _hsv_to_rgb(hsv)
        elif k == "levels":
            new[..., :3] = cur[..., :3] * v.get("gain", 1) + v.get("offset", 0) / 255.0
        elif k == "fill":
            c = np.float32(v) / 255.0
            new[..., :3] = c[:3]
            if len(c) == 4:
                new[..., 3] = c[3]
        new = np.clip(new, 0, 1)
        m = _load_mask(os.path.join(folder, s["mask"]), size) if "mask" in s else 1.0
        cur = cur * (1 - m) + new * m
    out = Image.fromarray(np.round(cur * 255).astype(np.uint8), "RGBA")
    return out if mode == "RGBA" else out.convert(mode)


def similarity(a, b, tol=3):
    """How much of b's DETAIL a copies: among b's pixels that differ from b's dominant (background) colour, the share
    a reproduces within `tol` per channel. Empty/flat originals (blank masks, flat normal maps) have no detail to copy
    and score 0, so a blank or flat image of your own is never flagged."""
    x = np.asarray(a.convert("RGBA").resize(b.size), np.int16)
    y = np.asarray(b.convert("RGBA"), np.int16)
    q = (y[::4, ::4] // 8).reshape(-1, 4)
    vals, counts = np.unique(q, axis=0, return_counts=True)
    dom = vals[counts.argmax()] * 8 + 4
    detail = ~(np.abs(y - dom) <= 8 + tol).all(-1)
    if detail.mean() < 0.02:
        return 0.0
    return float((np.abs(x - y) <= tol).all(-1)[detail].mean())


# ---------------------------------------------------------------- audio
def find_vgmstream():
    from smb4paths import ROOT
    bundled = os.path.join(getattr(sys, "_MEIPASS", ""), "vgmstream", "vgmstream-cli.exe")  # inside the exe
    beside = os.path.join(os.path.dirname(sys.executable), "vgmstream", "vgmstream-cli.exe")
    for c in (os.environ.get("SMB4_VGMSTREAM"), os.path.join(ROOT, "ext", "vgmstream", "bin", "vgmstream-cli.exe"),
              bundled if getattr(sys, "frozen", False) else None, beside, shutil.which("vgmstream-cli")):
        if c and os.path.isfile(c):
            return c
    raise EditError("sound edits need vgmstream-cli (set SMB4_VGMSTREAM or put it in ext/vgmstream/bin)")


def decode_wem(wem_bytes):
    """-> (samples float32 [n, ch] in -1..1, sample_rate). Uses vgmstream on a temp copy."""
    exe = find_vgmstream()
    d = tempfile.mkdtemp(prefix="smb4_wem_")
    try:
        src, dst = os.path.join(d, "in.wem"), os.path.join(d, "out.wav")
        open(src, "wb").write(wem_bytes)
        r = subprocess.run([exe, "-o", dst, src], capture_output=True, text=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if r.returncode or not os.path.exists(dst):
            raise EditError(f"vgmstream could not decode the original sound: {r.stderr.strip()[:200]}")
        return read_wav(dst)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def read_wav(path):
    with wave.open(path) as f:
        ch, sw, sr, n = f.getnchannels(), f.getsampwidth(), f.getframerate(), f.getnframes()
        raw = f.readframes(n)
    if sw != 2:
        raise EditError(f"{os.path.basename(path)}: only 16-bit WAV is supported")
    return np.frombuffer(raw, "<i2").reshape(-1, ch).astype(np.float32) / 32768.0, sr


def write_wav(path, x, sr):
    x = np.clip(np.round(x * 32767), -32768, 32767).astype("<i2")
    with wave.open(path, "wb") as f:
        f.setnchannels(x.shape[1])
        f.setsampwidth(2)
        f.setframerate(sr)
        f.writeframes(x.tobytes())


def _onepole(x, sr, hz, high):
    a = float(np.exp(-2 * np.pi * hz / sr))
    y = np.empty_like(x)
    acc = np.zeros(x.shape[1], np.float32)
    for i in range(len(x)):              # short game sounds: a plain loop is fast enough
        acc = (1 - a) * x[i] + a * acc
        y[i] = acc
    return x - y if high else y


def _match(x, sr, ch, want_sr):
    if x.shape[1] != ch:
        x = np.repeat(x.mean(1, keepdims=True), ch, 1)
    if sr != want_sr and len(x) > 1:
        n = int(round(len(x) * want_sr / sr))
        t = np.linspace(0, len(x) - 1, n)
        x = np.stack([np.interp(t, np.arange(len(x)), x[:, c]) for c in range(ch)], 1).astype(np.float32)
    return x


def apply_audio(x, sr, steps, folder):
    """x: float32 [n, ch]. Returns the edited samples (same rate and channels; may get longer with 'mix')."""
    for s in steps:
        k = step_name(s)
        v = s[k]
        if k == "gain_db":
            x = x * np.float32(10 ** (v / 20))
        elif k in ("lowpass", "highpass"):
            x = _onepole(x, sr, float(v), k == "highpass")
        elif k == "mix":
            y, ysr = read_wav(os.path.join(folder, v))
            y = _match(y, ysr, x.shape[1], sr) * np.float32(10 ** (s.get("gain_db", 0) / 20))
            at = int(round(s.get("at", 0) * sr))
            n = max(len(x), at + len(y))
            out = np.zeros((n, x.shape[1]), np.float32)
            out[: len(x)] += x
            out[at: at + len(y)] += y
            x = out
    return np.clip(x, -1, 1)
