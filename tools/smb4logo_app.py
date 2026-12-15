"""SMB4 Logo Tool 2.1: the window (pywebview + Edge WebView2) over smb4logo_api.LogoApi.

The page is tools/ui/logo.html. Logos only change looks: fine for online play.
Run: python -I tools/smb4logo_app.py        Build the exe: tools/build_exe.ps1 -App logo
The old Tk window (smb4logo_app_tk.py) stays until the user accepts 2.1.0.
"""
import os
import site
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.append(site.getusersitepackages())
from smb4logo_api import TITLE, LogoApi  # noqa: E402

VERSION = "2.1.0"   # same as smb4logo_api.VERSION (test); build_exe.ps1 reads it here


def main():
    from smb4mm_gui import start_window, webview2_ok
    if not webview2_ok(TITLE):
        sys.exit(1)
    api = LogoApi()
    start_window(api, "logo.html", TITLE, 1100, 780, (900, 600), os.path.join(api._home, "webview"))


if __name__ == "__main__":
    main()
