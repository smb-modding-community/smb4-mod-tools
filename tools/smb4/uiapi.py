"""uiapi: the bridge between a tool's web page (pywebview) and the Python libraries behind it.

A tool's API class subclasses Bridge; pywebview hands its public methods to the page as `pywebview.api.<name>`.
Everything of the bridge itself is underscored, so the page sees only the tool's own methods.
- `_call(fn)`: {"ok": result} or {"error": text}. A ModError is the player's message; anything else is written to
  errors.log (smb4.errorlog) and the message says where.
- `_start_job(what, fn)`: one background job at a time; fn(say) streams log lines to the page; the page then gets
  exactly one of done / cancelled / error.
- `_emit(kind, data)`: an event for the page's `ui.onEvent({kind, data})`.
"""
import json
import threading

from smb4 import errorlog
from smb4.modmgr import Cancelled, ModError


class Bridge:
    def __init__(self, title, log_path=None):
        self._title = title
        self._log_path = log_path
        self._window = None
        self._busy = False
        self._lock = threading.Lock()
        self._closing_ok = False

    def _destroy(self):
        self._closing_ok = True
        if self._window is not None:
            self._window.destroy()

    def _emit(self, kind, data=None):
        if self._window is not None:
            self._window.evaluate_js("ui.onEvent(" + json.dumps({"kind": kind, "data": data}) + ")")

    def _report(self, exc):
        path = errorlog.write(self._title, type(exc), exc, exc.__traceback__, self._log_path)
        where = (f"Details were saved in:\n{path}\n(send that file when you report it)" if path else
                 "The details could not be saved.")
        return f"Something went wrong, so that last step did not finish:\n\n{type(exc).__name__}: {exc}\n\n{where}"

    def _call(self, fn, *a):
        try:
            return {"ok": fn(*a)}
        except ModError as e:
            return {"error": str(e)}
        except Exception as e:  # noqa: BLE001  (shown to the player + errors.log)
            return {"error": self._report(e)}

    def _start_job(self, what, fn, on_done=None):
        with self._lock:
            if self._busy:
                return {"error": "Still working on the last step - wait until it says done."}
            self._busy = True
        self._emit("log", f"--- {what} ---")

        def work():
            kind, msg = "done", what
            try:
                fn(lambda line: self._emit("log", str(line)))
            except Cancelled as e:
                kind, msg = "cancelled", str(e)
            except ModError as e:
                kind, msg = "error", str(e)
            except Exception as e:  # noqa: BLE001
                kind, msg = "error", self._report(e)
            self._busy = False
            self._emit(kind, msg)
            if on_done:
                try:
                    on_done(kind)
                except Exception as e:  # noqa: BLE001
                    self._emit("error", self._report(e))
        threading.Thread(target=work, daemon=True).start()
        return {"ok": True}

