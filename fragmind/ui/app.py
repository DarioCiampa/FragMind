# SPDX-License-Identifier: GPL-3.0-or-later
"""Avvio dell'applicazione desktop FRAGMIND."""

from __future__ import annotations

import logging
import logging.handlers
import os
import sys
import traceback
from pathlib import Path

from PySide6.QtCore import QStandardPaths, Qt
from PySide6.QtWidgets import QApplication, QMessageBox

from fragmind import __version__
from .theme import apply_theme
from .widgets import app_icon


def _log_dir() -> Path:
    base = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation)
    path = Path(base) if base else Path.home() / ".fragmind"
    path.mkdir(parents=True, exist_ok=True)
    return path


def configure_logging() -> Path:
    log_dir = _log_dir()
    log_file = log_dir / "fragmind.log"
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    if not any(isinstance(h, logging.handlers.RotatingFileHandler) for h in root.handlers):
        handler = logging.handlers.RotatingFileHandler(log_file, maxBytes=2_000_000, backupCount=3, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(name)s | %(message)s"))
        root.addHandler(handler)
    if sys.stderr is not None:
        stream = logging.StreamHandler(sys.stderr)
        stream.setFormatter(logging.Formatter("%(levelname)s: %(message)s"))
        stream.setLevel(logging.WARNING)
        root.addHandler(stream)
    logging.getLogger("fragmind").info("Avvio FRAGMIND %s – Python %s", __version__, sys.version.split()[0])
    return log_file


def run(project_path: str | None = None) -> int:
    if sys.platform == "win32":
        try:
            from ctypes import windll

            windll.shell32.SetCurrentProcessExplicitAppUserModelID("Fragmind.Scientific.Fragmind.1")
        except Exception:
            pass
    app = QApplication(sys.argv[:1])
    app.setApplicationName("FRAGMIND")
    app.setApplicationDisplayName("FRAGMIND – Mappatura manuale dei blocchi")
    app.setOrganizationName("FRAGMIND")
    app.setApplicationVersion(__version__)
    app.setWindowIcon(app_icon())
    apply_theme(app)
    log_file = configure_logging()

    from .main_window import MainWindow

    window = MainWindow()

    def excepthook(exc_type, exc_value, exc_tb):
        details = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        logging.getLogger("fragmind").critical("Eccezione non gestita:\n%s", details)
        try:
            QMessageBox.critical(
                window,
                "Errore inatteso",
                f"Si è verificato un errore inatteso:\n{exc_value}\n\nIl dettaglio è stato scritto nel log:\n{log_file}",
            )
        except Exception:
            pass

    sys.excepthook = excepthook

    window.show()
    if project_path:
        from PySide6.QtCore import QTimer

        QTimer.singleShot(200, lambda: window.open_project_path(project_path))
    return app.exec()
