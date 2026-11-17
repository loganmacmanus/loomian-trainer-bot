"""Runs only where tkinter and a display exist (skipped in the build container)."""
import os
import sys
import time

import pytest

tk = pytest.importorskip("tkinter")
if sys.platform.startswith("linux") and not os.environ.get("DISPLAY"):
    pytest.skip("no display", allow_module_level=True)


def test_poll_survives_handler_errors(tmp_path):
    from loomian_bot import gui
    root = tk.Tk()
    try:
        w = gui.BotWindow(root, tmp_path)
        end = time.time() + 0.5   # drain the startup messages first
        while time.time() < end:
            root.update()
            time.sleep(0.02)
        real = w._append_log
        calls = {"n": 0}

        def flaky(msg):
            calls["n"] += 1
            if calls["n"] == 1:
                raise tk.TclError("boom")
            real(msg)

        w._append_log = flaky
        real_status = w._update_status
        w._update_status = lambda: (_ for _ in ()).throw(tk.TclError("status boom"))
        w.log("first (handler raises)")
        w.log("second")
        end = time.time() + 1
        while time.time() < end:
            root.update()
            time.sleep(0.02)
        w._update_status = real_status
        w.log("after errors")
        end = time.time() + 1
        while time.time() < end and "after errors" not in w.log_box.get("1.0", "end"):
            root.update()
            time.sleep(0.02)
        text = w.log_box.get("1.0", "end")
        assert "second" in text and "after errors" in text
        assert "first" not in text
    finally:
        root.destroy()
