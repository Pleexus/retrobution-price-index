"""Application entry point."""
from __future__ import annotations

import sys
from pathlib import Path

# Allow running as `python app/main.py` from the project root.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from PySide6.QtGui import QIcon  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app import config  # noqa: E402


def main() -> int:
    logger = config.setup_logging(verbose="--verbose" in sys.argv)
    logger.info("Starting FusionFall Retrobution Inventory Explorer")

    app = QApplication(sys.argv)
    app.setApplicationName(config.APP_SETTINGS_NAME)
    app.setOrganizationName(config.ORG_NAME)
    if config.APP_ICON_PATH.exists():
        app.setWindowIcon(QIcon(str(config.APP_ICON_PATH)))
    app.setStyle("Fusion")  # consistent base across Windows themes
    # Choose an interface font available on Windows, macOS and Linux.
    family = config.ui_font_family()
    if family:
        font = app.font()
        font.setFamily(family)
        font.setPointSize(9)
        app.setFont(font)

    from app.ui.main_window import MainWindow

    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())