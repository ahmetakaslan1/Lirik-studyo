"""Tüm modül sayfaları için canlı yüzde, geçen süre ve tahmini kalan süre (ETA) yardımcısı."""

from __future__ import annotations

import math
import time

from PySide6.QtCore import QObject, QTimer
from PySide6.QtWidgets import QLabel, QProgressBar


def format_job_eta(pct: int, elapsed_sec: float) -> str:
    """Yüzde ve geçen saniyeye göre okunabilir Türkçe kalan/geçen süre metni üretir."""
    elapsed_clean = max(0, int(round(elapsed_sec)))
    if pct <= 0:
        return f"Hazırlanıyor... ({elapsed_clean} sn)"
    if pct < 100 and elapsed_sec >= 1.5:
        eta_sec = max(1, int(round(elapsed_sec * (100 - pct) / pct)))
        if eta_sec >= 60:
            mins, rem = divmod(eta_sec, 60)
            return f"Tahmini kalan: ~{mins} dk {rem:02d} sn (Geçen: {elapsed_clean} sn)"
        return f"Tahmini kalan: ~{eta_sec} sn (Geçen: {elapsed_clean} sn)"
    return f"Geçen: {elapsed_clean} sn"


def compute_asymptotic_progress(
    elapsed_sec: float,
    estimated_duration_sec: float,
    floor_pct: int = 8,
    cap_pct: int = 92,
) -> int:
    """Tek çağrılık uzun işlemler (ör. Gemini API) için 100'e varmadan akıcı ilerleme eğrisi."""
    if elapsed_sec <= 0.0:
        return floor_pct
    est = max(2.0, float(estimated_duration_sec))
    ratio = 1.0 - math.exp(-1.6 * float(elapsed_sec) / est)
    val = int(round(floor_pct + (cap_pct - floor_pct) * ratio))
    return max(floor_pct, min(cap_pct, val))


class JobProgressHelper(QObject):
    """QProgressBar ve QLabel üzerinde 1 sn kalp atışıyla canlı % ve ETA günceller."""

    def __init__(
        self,
        progress_bar: QProgressBar,
        status_label: QLabel,
        parent: QObject | None = None,
        tick_interval_ms: int = 1000,
    ) -> None:
        super().__init__(parent)
        self._progress = progress_bar
        self._status = status_label
        self._start_ts = 0.0
        self._reported_pct = 0
        self._effective_pct = 0
        self._status_prefix = ""
        self._estimated_duration_sec: float | None = None
        self._active = False

        self._progress.setRange(0, 100)
        self._progress.setValue(0)
        self._progress.setMinimumHeight(18)
        self._progress.setMaximumHeight(20)
        self._progress.setFormat("%p%")

        self._timer = QTimer(self)
        self._timer.setInterval(tick_interval_ms)
        self._timer.timeout.connect(self._on_tick)

    @property
    def current_pct(self) -> int:
        return self._effective_pct

    @property
    def start_ts(self) -> float:
        return self._start_ts

    def start(
        self,
        status_prefix: str = "⏳ İşleniyor...",
        estimated_duration_sec: float | None = None,
    ) -> None:
        self._start_ts = time.monotonic()
        self._reported_pct = 0
        self._effective_pct = 0
        self._status_prefix = status_prefix.strip()
        self._estimated_duration_sec = estimated_duration_sec
        self._active = True
        self._progress.setValue(0)
        self._progress.setFormat("Hazırlanıyor... %0")
        if self._status_prefix:
            self._status.setText(self._status_prefix)
        self._timer.start()

    def set_estimated_duration(self, estimated_duration_sec: float | None) -> None:
        self._estimated_duration_sec = estimated_duration_sec

    def set_status_prefix(self, status_prefix: str) -> None:
        self._status_prefix = status_prefix.strip()

    def on_progress(self, pct: int) -> int:
        if not self._active:
            return self._effective_pct
        self._reported_pct = max(0, min(100, int(pct)))
        elapsed = max(0.0, time.monotonic() - self._start_ts)
        effective = self._reported_pct
        if self._estimated_duration_sec is not None and self._reported_pct < 100:
            sim_pct = compute_asymptotic_progress(elapsed, self._estimated_duration_sec)
            effective = max(self._reported_pct, sim_pct)
        self._effective_pct = effective
        eta_txt = format_job_eta(effective, elapsed)
        self._progress.setValue(effective)
        self._progress.setFormat(f"%{effective}  —  {eta_txt}")
        if self._status_prefix:
            self._status.setText(f"{self._status_prefix} %{effective} ({eta_txt})")
        return effective

    def _on_tick(self) -> None:
        if self._active:
            self.on_progress(self._reported_pct)
        else:
            self._timer.stop()

    def stop(self, final_pct: int | None = None, status_text: str | None = None) -> None:
        self._active = False
        self._timer.stop()
        self._progress.setFormat("%p%")
        if final_pct is not None:
            clamped = max(0, min(100, int(final_pct)))
            self._effective_pct = clamped
            self._progress.setValue(clamped)
        if status_text is not None:
            self._status.setText(status_text)
