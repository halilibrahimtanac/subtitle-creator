import sys
from pathlib import Path

from PySide6.QtCore import QLibraryInfo, QTimer, QTranslator
from PySide6.QtWidgets import QApplication

from replik.theme import apply_theme
from replik.window import Window


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Replik")
    translator = QTranslator(app)
    if translator.load("qtbase_tr", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        app.installTranslator(translator)
    apply_theme(app)
    window = Window()
    screen = app.primaryScreen().availableGeometry()
    window.resize(min(1250, screen.width() - 32), min(845, screen.height() - 60))
    window.show()
    if len(sys.argv) > 1:
        QTimer.singleShot(0, lambda: window.load(Path(sys.argv[1])))
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
