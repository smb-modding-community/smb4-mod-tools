"""Shared widgets of the SMB4 Texture Tool screens (stadium and equipment): a zoomable picture canvas, a hover hint
and the photo-editor round trip. Tk only; the picture logic lives in tools/smb4/texturetool.py."""
import tkinter as tk
from tkinter import ttk

from smb4 import texturetool as T


class Tooltip:
    """A small yellow hint that follows the mouse; `show(text)` / `hide()`."""

    def __init__(self, root):
        self.root, self.w = root, None

    def show(self, text, x, y):
        if self.w is None:
            self.w = tk.Toplevel(self.root)
            self.w.overrideredirect(True)
            self.lbl = tk.Label(self.w, bg="#ffffe0", relief="solid", bd=1, padx=4)
            self.lbl.pack()
        self.lbl.configure(text=text)
        self.w.geometry(f"+{x + 14}+{y + 10}")

    def hide(self):
        if self.w is not None:
            self.w.destroy()
            self.w = None


class PictureView:
    """Zoom buttons (`bar`, add your own labels to it) over a scrolling canvas `cv` that shows `get_image()` (an RGBA
    PIL image or None) at `scale`. `draw_extra(cv, scale)` draws on top after every redraw. Ctrl+wheel zooms, the
    wheel scrolls, middle/right drag pans."""

    def __init__(self, parent, get_image, draw_extra=None):
        self.get_image, self.draw_extra = get_image, draw_extra
        self.scale, self._fitted = 1.0, False
        self.bar = ttk.Frame(parent)
        self.bar.pack(fill="x")
        for txt, cmd in (("Fit", self.zoom_fit), ("100%", lambda: self.zoom_to(1.0)),
                         ("+", lambda: self.zoom_to(self.scale * 1.25)), ("-", lambda: self.zoom_to(self.scale / 1.25))):
            ttk.Button(self.bar, text=txt, width=5 if len(txt) < 3 else 6, command=cmd).pack(side="left", padx=1)
        cf = ttk.Frame(parent)
        cf.pack(fill="both", expand=True)
        self.cv = tk.Canvas(cf, bg="#4a4a4a", highlightthickness=0, cursor="crosshair")
        xs = ttk.Scrollbar(cf, orient="horizontal", command=self.cv.xview)
        ys = ttk.Scrollbar(cf, orient="vertical", command=self.cv.yview)
        self.cv.configure(xscrollcommand=xs.set, yscrollcommand=ys.set)
        ys.pack(side="right", fill="y")
        xs.pack(side="bottom", fill="x")
        self.cv.pack(fill="both", expand=True)
        for btn in ("2", "3"):                                # middle or right drag pans
            self.cv.bind(f"<ButtonPress-{btn}>", lambda e: self.cv.scan_mark(e.x, e.y))
            self.cv.bind(f"<B{btn}-Motion>", lambda e: self.cv.scan_dragto(e.x, e.y, gain=1))
        self.cv.bind("<MouseWheel>", self._wheel)
        self.cv.bind("<Configure>", lambda e: self._fitted and self.zoom_fit())

    def zoom_fit(self):
        img = self.get_image()
        if img is None:
            return
        w, h = img.size
        cw, ch = max(50, self.cv.winfo_width() - 8), max(50, self.cv.winfo_height() - 8)
        self.zoom_to(min(cw / w, ch / h), fit=True)

    def zoom_to(self, s, fit=False):
        img = self.get_image()
        big = max(img.size) if img is not None else 1024
        self.scale, self._fitted = max(0.05, min(4.0, 4096 / big, s)), fit
        self.redraw()

    def _wheel(self, e):
        if e.state & 0x4:                                    # Ctrl + wheel zooms
            self.zoom_to(self.scale * (1.25 if e.delta > 0 else 0.8))
        else:
            self.cv.yview_scroll(-e.delta // 120, "units")

    def redraw(self):
        from PIL import Image, ImageTk
        img = self.get_image()
        if img is None:
            return
        w, h = max(1, round(img.width * self.scale)), max(1, round(img.height * self.scale))
        shown = Image.new("RGBA", (w, h), (128, 128, 128, 255))
        shown.alpha_composite(img.convert("RGBA").resize((w, h), Image.LANCZOS if self.scale < 1 else Image.NEAREST))
        self._photo = ImageTk.PhotoImage(shown)
        self.cv.delete("all")
        self.cv.create_image(0, 0, image=self._photo, anchor="nw")
        self.cv.configure(scrollregion=(0, 0, w, h))
        if self.draw_extra:
            self.draw_extra(self.cv, self.scale)

    def img_xy(self, e, size):
        """Event -> picture pixel (x, y), clamped to `size`."""
        x = self.cv.canvasx(e.x) / self.scale
        y = self.cv.canvasy(e.y) / self.scale
        return max(0, min(size[0], x)), max(0, min(size[1], y))


class EditorWatch:
    """The photo-editor round trip for one screen: `start(key, path, image, size)` writes the work PNG, watches it
    and opens the player's photo editor; every second a changed file calls `on_changed(key, image)`. Status lines go
    to `say`; `label_of(key)` names the piece in them."""

    def __init__(self, root, say, label_of, on_changed):
        self.root, self.say, self.label_of, self.on_changed = root, say, label_of, on_changed
        self.w = {}
        root.after(1000, self._loop)

    def start(self, key, path, image, size):
        image.save(path)
        w = T.FileWatcher(path, size, keep_alpha_from=image)   # editors that drop transparency keep ours
        w.poll()                                          # our own write is not a change
        self.w[key] = w
        T.open_in_editor(path)

    def stop(self, key):
        self.w.pop(key, None)

    def clear(self):
        self.w = {}

    def _loop(self):
        try:
            for k, w in list(self.w.items()):
                label = self.label_of(k)
                st = w.poll()
                if st == "changed":
                    self.on_changed(k, w.image)
                    note = ("; " + "; ".join(w.notes)) if w.notes else ""
                    self.say(f"{label}: updated from your photo editor{note}.")
                elif st == "unreadable":
                    self.say(f"{label}: waiting for your photo editor to finish saving...")
                elif st == "missing" and getattr(w, "_said", None) != "missing":
                    self.say(f"{label}: the picture in the work folder is gone ({w.path}). Click 'Edit in "
                             "my photo editor' again to start over from what you see here.")
                w._said = st
        except Exception as e:  # noqa: BLE001  (keep watching; say what went wrong)
            self.say(f"Could not take the picture from your photo editor: {e}")
        finally:
            self.root.after(1000, self._loop)


def safe_name(label):
    return "".join(c if c.isalnum() or c in " -" else "_" for c in label).strip() or "piece"
