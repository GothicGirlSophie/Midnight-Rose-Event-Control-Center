import sys

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QIcon

from core.constants import (
    APP_NAME,
    APP_VERSION,
    APP_AUTHOR,
    BASE_DIR,
    EVENT_LOGO,
)

from ui.main_window import MainWindow


def run():
    app = QApplication(sys.argv)

    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setOrganizationName(APP_AUTHOR)
    app.setStyle("Fusion")

    if EVENT_LOGO.exists():
        app.setWindowIcon(QIcon(str(EVENT_LOGO)))

    theme_path = BASE_DIR / "ui" / "theme.qss"

    if theme_path.exists():
        app.setStyleSheet(
            theme_path.read_text(encoding="utf-8")
        )

    window = MainWindow()
    window.show()

    return app.exec()