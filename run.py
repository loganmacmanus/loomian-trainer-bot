"""Start the Loomian Legacy trainer bot window. Double-click start.bat instead on Windows."""
from pathlib import Path

from loomian_bot.capture import make_dpi_aware


def main() -> None:
    make_dpi_aware()  # first: before any screen capture, mouse or window code
    from loomian_bot.gui import main as gui_main
    gui_main(Path(__file__).resolve().parent)


if __name__ == "__main__":
    main()
