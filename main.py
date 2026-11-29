"""Lirik Stüdyo masaüstü uygulamasının giriş noktası."""
from __future__ import annotations

import ctypes
import sys
from pathlib import Path

# `python main.py` ile doğrudan çalıştırıldığında `src/` paket yolunu ekle
SRC_DIR = Path(__file__).resolve().parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from PySide6.QtGui import QIcon  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from lirik_studio.core.logging_setup import setup_logging  # noqa: E402
from lirik_studio.core.paths import APP_ICON_ICO, APP_ICON_PNG, ensure_runtime_dirs  # noqa: E402
from lirik_studio.ui.main_window import MainWindow  # noqa: E402


def main() -> int:
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("LirikStudyo.Desktop.App.1")
        except Exception:  # noqa: BLE001
            pass
    ensure_runtime_dirs()
    setup_logging()
    app = QApplication(sys.argv)
    icon_path = APP_ICON_ICO if APP_ICON_ICO.exists() else APP_ICON_PNG
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
