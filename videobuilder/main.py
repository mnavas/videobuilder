"""VideoBuilder entry point."""
import sys
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from .core.project_io import PROJECT_EXTENSION
from .ui.main_window import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("VideoBuilder")
    # Lets GNOME match the window to its launcher (see install-desktop.sh)
    app.setDesktopFileName("io.github.mnavas.VideoBuilder")
    app.setWindowIcon(QIcon(str(Path(__file__).resolve().parent.parent / "assets" / "io.github.mnavas.VideoBuilder.svg")))
    app.setStyle("Fusion")
    from .ui.theme import STYLE
    app.setStyleSheet(STYLE)
    window = MainWindow()
    window.show()
    for arg in sys.argv[1:]:
        if arg.endswith(PROJECT_EXTENSION) and Path(arg).exists():
            window._open_path(arg, confirmed=True)
            break
    else:
        media = [a for a in sys.argv[1:] if Path(a).exists()]
        if media:
            window.media_pool.import_paths(media)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
