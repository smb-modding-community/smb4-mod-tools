"""SMB4 Mod Manager 2.0: the window (pywebview + Edge WebView2) over smb4mm (tools/smb4/modmgr.py).

The page is tools/ui/mm.html; every button calls smb4mm_api.MmApi. Gameplay mods are for offline play only.
Run: python -I tools/smb4mm_gui.py      Build the exe: see tools/build_exe.ps1
     python -I tools/smb4mm_gui.py --restore   (or SMB4ModManager.exe --restore): put every original back, no window
     --texture [--open <pack.zip> | --selftest <file>]: the Texture Tool alone;  --logo: the Logo Tool alone;
     --sound [--open <pack.zip> | --selftest <file>]: the Sound Tool alone
The Texture Tool and Logo Tool also open as more windows of this program (MmApi.open_tool): one exe has all three.
"""
import os
import site
import sys
import threading

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.append(site.getusersitepackages())
from smb4 import errorlog  # noqa: E402
from smb4.modmgr import ModError  # noqa: E402
from smb4mm_api import TITLE, VERSION, MmApi, restore_only  # noqa: E402,F401

WEBVIEW2_URL = "https://developer.microsoft.com/microsoft-edge/webview2/"


def ui_dir():
    """The page files: tools/ui from source, <bundle>/ui in the exe."""
    if getattr(sys, "frozen", False):
        return os.path.join(sys._MEIPASS, "ui")
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui")


def _message(text, error=True, title=TITLE):
    import tkinter as tk
    from tkinter import messagebox
    root = tk.Tk()
    root.withdraw()
    (messagebox.showerror if error else messagebox.showinfo)(title, text)
    root.destroy()


def make_closing(api):
    """The window's closing handler: True closes; False keeps the window and lets the page ask (close_answer()
    closes when the player says so). It runs on the window's UI thread, and evaluate_js waits for that same thread,
    so the page event goes out from a short thread (sending it here froze the window: 'Not Responding')."""
    def closing():
        if api._closing_ok:
            return True
        decision = api.close_request().get("ok", "close")
        if decision == "close":
            return True
        threading.Thread(target=api._emit, args=("close", decision), daemon=True).start()
        return False
    return closing


def webview2_ok(title=TITLE):
    """True when pywebview can show a page (Edge WebView2); else tells the player what to get."""
    try:
        from webview.platforms import winforms
        if winforms._is_chromium():
            return True
    except Exception:  # noqa: BLE001  (no pywebview / .NET / WebView2: tell the player what to get)
        pass
    _message(f"This program needs Microsoft Edge WebView2 (built into Windows 10 and 11). Get it from {WEBVIEW2_URL}",
             title=title)
    return False


def open_window(api, page, title, width, height, min_size):
    """A window of tools/ui/<page> with `api` as pywebview.api and the close flow of make_closing. Before
    webview.start it is the first window; after it (the mod manager's tool buttons) it opens straight away."""
    import webview
    win = webview.create_window(title, url=os.path.join(ui_dir(), page), js_api=api, width=width, height=height,
                                min_size=min_size, background_color="#0b1730")
    api._window = win
    win.events.closing += make_closing(api)
    return win


def run(title, storage):
    """Run the windows made by open_window; returns when the last one is closed."""
    import webview
    threading.excepthook = lambda a: errorlog.write(title + " (background)", a.exc_type, a.exc_value,
                                                    a.exc_traceback)
    # pywebview's page server is 127.0.0.1:42001 unless told otherwise, and Windows lets a second program listen there
    # too: its window then loads the FIRST program's pages (another version: buttons that call missing functions; seen
    # S5 2026-12-17). Our pages keep nothing in browser storage, so each program takes a free port of its own.
    import socket
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    webview.start(gui="edgechromium", private_mode=False, storage_path=storage, http_port=port)


def start_window(api, page, title, width, height, min_size, storage):
    """open_window + run: one program, one first window."""
    open_window(api, page, title, width, height, min_size)
    run(title, storage)


def main():
    argv = sys.argv[1:]
    if argv[:1] == ["--texture"]:   # SMB4ModManager.exe --texture [--open <pack.zip> | --selftest <file>]
        import smb4texture_app
        return smb4texture_app.main(argv[1:])
    if argv[:1] == ["--sound"]:     # SMB4ModManager.exe --sound [--open <pack.zip> | --selftest <file>]
        import smb4sound_app
        return smb4sound_app.main(argv[1:])
    if argv[:1] == ["--logo"]:
        import smb4logo_app
        return smb4logo_app.main()
    if "--restore" in argv:
        sys.exit(restore_only())
    if not webview2_ok():
        sys.exit(1)
    if getattr(sys, "frozen", False):   # the old exe a self-update left behind (MmApi.update_install)
        from smb4 import selfupdate
        selfupdate.cleanup(sys.executable)
    try:
        api = MmApi()
    except ModError as e:   # e.g. old states that disagree (modmgr.migrate_home): tell the player, change nothing
        _message(str(e))
        sys.exit(1)
    start_window(api, "mm.html", TITLE, 1344, 820, (1100, 680), os.path.join(api._home, "webview"))

if __name__ == "__main__":
    main()
