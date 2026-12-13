"""UI entry point.

Run from the repository root:
    python -m src.app.main --stub      # stub (without the password window)
    python -m src.app.main             # real facade

With the real facade, password login is shown before the main window
(first launch: create a password).
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from PySide6.QtCore import QLockFile
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

from src.app.ui.main_window import MainWindow
from src.app.ui.screens.auth import authenticate
from src.app.ui.theme.loader import load_theme


def make_facade(use_stub: bool):
    """Create the facade: a stub (--stub, with step delays) or the real one."""
    if use_stub:
        # The delayed stub is created by create_facade(True) with step_delay=0.0,
        # so every stage "runs" instantly and progress animations are not visible.
        from src.services.facade import ClarityScribeFacadeStub
        return ClarityScribeFacadeStub(step_delay=0.6)
    from src.services.facade import create_facade
    return create_facade(False)


def _startup_failed(exc: Exception) -> int:
    logging.getLogger(__name__).error("Startup failed: %s", type(exc).__name__)
    QMessageBox.critical(None, "ClarityScribe",
                         "Не вдалося запустити застосунок. Перевірте доступ до каталогу даних і встановлені залежності.")
    return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ClarityScribe")
    parser.add_argument("--stub", action="store_true", help="працювати із заглушкою фасаду")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    app = QApplication(sys.argv[:1])
    app.setApplicationName("ClarityScribe")
    app.setWindowIcon(
        QIcon(str(Path(__file__).resolve().parent / "ui" / "assets" / "square_logo.ico"))
    )
    load_theme(app)

    try:
        if not args.stub:
            from src.services.facade.factory import data_directory
            directory = data_directory()
            instance_lock = QLockFile(str(directory / "application.lock"))
            instance_lock.setStaleLockTime(0)
            if not instance_lock.tryLock(0):
                QMessageBox.warning(None, "ClarityScribe",
                                    "Не вдалося отримати доступ до каталогу даних. Перевірте, чи вже відкрито застосунок.")
                return 1
            from src.services.orchestrator.audio_files import clean_staged_imports
            clean_staged_imports(directory)

        facade = make_facade(args.stub)
    except Exception as exc:
        return _startup_failed(exc)

    # Without login, the main window (and patient data) is never created.
    if not args.stub and not authenticate(facade):
        return 0

    try:
        window = MainWindow(facade)
    except Exception as exc:
        return _startup_failed(exc)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
