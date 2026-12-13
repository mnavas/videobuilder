"""VideoBuilder entry point."""
import sys
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from .ui.main_window import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("VideoBuilder")
    # Lets GNOME match the window to its launcher (see install-desktop.sh)
    app.setDesktopFileName("io.github.mnavas.VideoBuilder")
    app.setWindowIcon(QIcon(str(Path(__file__).resolve().parent.parent / "assets" / "io.github.mnavas.VideoBuilder.svg")))
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
