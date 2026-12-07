# SPDX-License-Identifier: GPL-3.0-or-later
"""Esecuzione di elaborazioni pesanti fuori dal thread dell'interfaccia."""

from __future__ import annotations

import traceback
from typing import Any, Callable, Optional

from PySide6.QtCore import QThread, Signal


class Task(QThread):
    """Esegue ``job(progress_cb)`` in un thread separato.

    Il job deve essere una funzione pura rispetto ai widget Qt: riceve solo dati
    e restituisce un risultato serializzabile o oggetti NumPy/Path. Il risultato
    viene consegnato al thread principale tramite segnale.
    """

    progress = Signal(int, str)
    succeeded = Signal(object)
    failed = Signal(str, str)

    def __init__(self, job: Callable[[Callable[[int, str], None]], Any], parent=None, label: str = ""):
        super().__init__(parent)
        self.job = job
        self.label = label
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True

    @property
    def cancelled(self) -> bool:
        return self._cancelled

    def _emit_progress(self, pct: int, message: str = "") -> None:
        if not self._cancelled:
            try:
                self.progress.emit(int(max(0, min(100, pct))), str(message))
            except RuntimeError:
                pass

    def run(self) -> None:
        try:
            result = self.job(self._emit_progress)
        except Exception as exc:  # noqa: BLE001 - il traceback viene mostrato all'utente
            self.failed.emit(str(exc), traceback.format_exc())
        else:
            if not self._cancelled:
                self.succeeded.emit(result)
