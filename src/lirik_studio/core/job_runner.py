"""Uzun süren işlemleri arayüzü dondurmadan arka planda (`QThread`) çalıştırır.

İlerleme yüzdesi, iptal talebi ve Türkçe kullanıcı hataları (`UserFacingError`)
sinyaller aracılığıyla arayüz katmanına güvenle iletilir (ANA-03).
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject, QThread, Signal

from lirik_studio.core.errors import OperationCancelledError, UserFacingError
from lirik_studio.core.logging_setup import get_app_logger

TaskCallable = Callable[[Callable[[int], None], Callable[[], bool]], Any]


class BackgroundJob(QThread):
    """İlerleme ve iptal destekli arka plan iş parçacığı."""

    progress_changed = Signal(int)
    completed = Signal(object)
    failed = Signal(str, str)  # (message_tr, detail)
    cancelled = Signal()

    def __init__(self, task: TaskCallable, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._task = task
        self._cancel_requested = False

    def request_cancel(self) -> None:
        """Çalışan işleme iptal sinyali gönderir."""
        self._cancel_requested = True

    def is_cancel_requested(self) -> bool:
        """İşlemin iptal edilip edilmediğini döndürür."""
        return self._cancel_requested

    def _emit_progress(self, percent: int) -> None:
        self.progress_changed.emit(max(0, min(100, int(percent))))

    def run(self) -> None:
        logger = get_app_logger()
        try:
            result = self._task(self._emit_progress, self.is_cancel_requested)
            if self._cancel_requested:
                self.cancelled.emit()
            else:
                self.completed.emit(result)
        except OperationCancelledError:
            logger.info("Arka plan işi iptal edildi.")
            self.cancelled.emit()
        except UserFacingError as exc:
            logger.error("Kullanıcı hatası: %s | Detay: %s", exc.message_tr, exc.detail)
            self.failed.emit(exc.message_tr, exc.detail)
        except Exception as exc:  # noqa: BLE001
            logger.exception("Beklenmeyen arka plan hatası")
            self.failed.emit(
                "İşlem sırasında beklenmeyen bir hata oluştu. Ayrıntılar logs/app.log dosyasında.",
                str(exc),
            )
