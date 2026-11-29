"""Modüller arası paylaşılan durum ve "Stüdyoya gönder" kısayol sinyallerini taşır.

Modül sayfaları birbirini doğrudan import etmez; yalnızca buradaki sinyalleri
yayar veya dinler (02_MIMARI.md bölüm 6b).
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, Signal


class AppState(QObject):
    """Uygulama genelinde paylaşılan olay ve durum nesnesi."""

    audio_ready_for_studio = Signal(Path)
    video_ready_for_studio = Signal(Path)
    subtitle_ready_for_studio = Signal(Path)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.pending_studio_audios: list[Path] = []
        self.pending_studio_videos: list[Path] = []
        self.pending_studio_subtitles: list[Path] = []

        self.audio_ready_for_studio.connect(self.pending_studio_audios.append)
        self.video_ready_for_studio.connect(self.pending_studio_videos.append)
        self.subtitle_ready_for_studio.connect(self.pending_studio_subtitles.append)
