import argparse
import sys
from pathlib import Path

from PyQt6.QtCore import QLocale, QTimer, QTranslator, QLibraryInfo
from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui import QPalette, QColor, QFont, QFontDatabase, QIcon

from lifebalance.accounts import Accounts
from lifebalance.window import Window


def main():
    parser = argparse.ArgumentParser(description="LifeBalance — дневник здоровья")
    parser.add_argument("--db", type=Path, default=Path(__file__).parent / "data" / "lifebalance.sqlite3")
    parser.add_argument("--smoke", action="store_true", help="Проверить запуск и автоматически закрыть окно")
    args = parser.parse_args()
    app = QApplication(sys.argv[:1])
    app.setApplicationName("LifeBalance")
    app.setWindowIcon(QIcon(str(Path(__file__).parent / "lifebalance" / "assets" / "lifebalance-icon.png")))
    app.setStyle("Fusion")
    if "Segoe UI Variable Text" in QFontDatabase.families():
        app.setFont(QFont("Segoe UI Variable Text", app.font().pointSize()))
    palette = QPalette()
    for role, color in (("Window", "#F5F8F7"), ("Base", "#FFFFFF"), ("Button", "#FFFFFF"),
                        ("WindowText", "#344B45"), ("Text", "#344B45"), ("ButtonText", "#344B45"),
                        ("Highlight", "#D0E8DD"), ("HighlightedText", "#304E44")):
        palette.setColor(getattr(QPalette.ColorRole, role), QColor(color))
    app.setPalette(palette)
    QLocale.setDefault(QLocale(QLocale.Language.Russian))
    translation = QTranslator()
    if translation.load("qtbase_ru", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        app.installTranslator(translation)
    app.setStyleSheet((Path(__file__).parent / "lifebalance" / "style.qss").read_text(encoding="utf-8"))
    args.db.parent.mkdir(parents=True, exist_ok=True)
    accounts = Accounts(args.db)
    try:
        window = Window(accounts)
        window.show()
        if args.smoke:
            QTimer.singleShot(250, app.quit)
        return app.exec()
    finally:
        accounts.close()


if __name__ == "__main__":
    sys.exit(main())
