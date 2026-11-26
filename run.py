"""Start Loomian Trainer Bot: a pywebview window showing ui/index.html.

From source: `python run.py`. The release exe runs this same file.
"""
import sys

from loomian_bot.capture import make_dpi_aware

WEBVIEW2_URL = "https://developer.microsoft.com/microsoft-edge/webview2/"
TITLE = "Loomian Trainer Bot"


def message_box(text: str, title: str = TITLE) -> None:
    """A plain Windows message box (no window toolkit needed); prints elsewhere."""
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, text, title, 0x10)  # MB_ICONERROR
            return
        except Exception:
            pass
    print(f"{title}: {text}", file=sys.stderr)


def webview2_missing_text(detail: str = "") -> str:
    text = ("Loomian Trainer Bot needs Microsoft Edge WebView2, which is missing or "
            f"could not start.\n\nInstall the Evergreen Runtime from:\n{WEBVIEW2_URL}\n\n"
            "then open the app again.")
    return text + (f"\n\nDetails: {detail}" if detail else "")


def start_hotkeys(api):
    """F7 pauses/resumes, F8 stops. Returns the listener (or None if unavailable)."""
    try:
        from pynput import keyboard
    except Exception as e:
        api.log(f"F7/F8 hotkeys unavailable ({e}); use the buttons, or push the mouse "
                "into a screen corner to stop the bot")
        return None

    def on_press(key):
        if key == keyboard.Key.f7:
            api.pause_toggle()
        elif key == keyboard.Key.f8:
            api.stop("F8 pressed")

    try:
        listener = keyboard.Listener(on_press=on_press)
        listener.daemon = True
        listener.start()
        return listener
    except Exception as e:
        api.log(f"F7/F8 hotkeys unavailable ({e}); use the buttons")
        return None


def main() -> int:
    make_dpi_aware()  # first: before any screen capture, mouse or window code
    try:
        import webview
    except Exception as e:
        message_box(webview2_missing_text(repr(e)))
        return 1
    from loomian_bot import paths
    from loomian_bot.api import Api

    api = Api()
    listener = start_hotkeys(api)
    window = webview.create_window(
        TITLE, str(paths.resource("ui/index.html")), js_api=api,
        width=1180, height=760, min_size=(980, 640), background_color="#0b1a1f")
    api._set_window(window)
    window.events.closing += api.shutdown
    try:
        gui = "edgechromium" if sys.platform == "win32" else None
        webview.start(gui=gui, debug=False, private_mode=True)
    except Exception as e:
        api.shutdown()
        message_box(webview2_missing_text(repr(e)))
        return 1
    finally:
        if listener is not None:
            try:
                listener.stop()
            except Exception:
                pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
