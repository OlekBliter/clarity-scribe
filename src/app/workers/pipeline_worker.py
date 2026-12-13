"""Run process_session in a background thread and emit progress signals.

process_session is synchronous and takes a while, so the window would freeze without a thread.

    worker = PipelineWorker(self.facade, session_id, parent=self)
    worker.progress.connect(self._on_progress)    # (step, state)
    worker.succeeded.connect(self._on_done)
    worker.failed.connect(self._on_failed)        # FacadeError with a ready-to-display message
    worker.start()

Keep a reference to the worker (self._worker = worker) while it runs.
Signals arrive in the main thread, where it is safe to access widgets.
"""
from __future__ import annotations

import logging

from PySide6.QtCore import QThread, Signal

log = logging.getLogger(__name__)


class PipelineWorker(QThread):
    progress = Signal(str, str)   # (step, state): state = "running" | "done"
    succeeded = Signal()
    failed = Signal(object)       # Exception (usually FacadeError)

    def __init__(self, facade, session_id: str, parent=None) -> None:
        super().__init__(parent)
        self._facade = facade
        self._session_id = session_id

    def run(self) -> None:
        try:
            self._facade.process_session(self._session_id, on_progress=self._on_progress)
        except Exception as exc:  # Thread boundary: errors must not disappear silently.
            log.warning("process_session failed: %s", type(exc).__name__)
            self.failed.emit(exc)
        else:
            self.succeeded.emit()

    def _on_progress(self, step: str, state: str) -> None:
        self.progress.emit(step, state)  # Called from the worker thread.
