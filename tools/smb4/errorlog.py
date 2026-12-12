"""errorlog: make errors inside button clicks visible in the tools' exes.

A windowed exe has no console, so Tk's default report (printed to stderr) goes nowhere and a failing click just does
nothing. `install(root, title)` shows the error in a message box and appends the full report to
%USERPROFILE%\\SMB4 Mod Manager\\errors.log (kept under MAX_BYTES), for the player to send.
"""
import datetime
import os
import threading
import traceback

MAX_BYTES = 512 * 1024


def default_path():
    """%USERPROFILE%\\SMB4 Mod Manager\\errors.log (next to the mod manager's state folder)."""
    from smb4 import modmgr
    return os.path.join(os.path.dirname(modmgr.default_home()), "errors.log")


def write(title, exc_type, exc, tb, log_path=None):
    """Append one report; returns the log path (None when even the log can't be written)."""
    path = log_path or default_path()
    text = "".join(traceback.format_exception(exc_type, exc, tb))
    entry = "=== %s  %s\n%s\n" % (datetime.datetime.now().isoformat(timespec="seconds"), title, text)
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        old = ""
        if os.path.isfile(path):
            with open(path, encoding="utf-8", errors="replace") as f:
                old = f.read()
        keep = (old + entry)[-(MAX_BYTES // 2):] if len(old) + len(entry) >= MAX_BYTES else old + entry
        with open(path, "w", encoding="utf-8") as f:
            f.write(keep)
        return path
    except OSError:
        return None


def install(root, title, log_path=None, show=None):
    """Report every error in a Tk callback of `root` (and its windows): message box + errors.log. Errors in other
    threads go to the log only (the tools already report their background work's errors themselves)."""
    if show is None:
        from tkinter import messagebox

        def show(t, m):
            messagebox.showerror(t, m)

    def report(exc_type, exc, tb):
        path = write(title, exc_type, exc, tb, log_path)
        where = ("Details were saved in:\n%s\n(send that file when you report it)" % path if path else
                 "The details could not be saved.")
        try:
            show(title, "Something went wrong, so that last step did not finish:\n\n%s: %s\n\n%s"
                 % (exc_type.__name__, exc, where))
        except Exception:  # noqa: BLE001  (never let the reporter itself fail loudly)
            pass
    root.report_callback_exception = report
    threading.excepthook = lambda a: write(title + " (background)", a.exc_type, a.exc_value, a.exc_traceback, log_path)
    return report
