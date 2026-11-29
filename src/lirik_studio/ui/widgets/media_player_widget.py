"""Ses ve video dosyalarını oynatmak ve anlık saniye konumunu okumak için bileşen.

`QtMultimedia` (`QMediaPlayer`, `QAudioOutput`, `QVideoWidget`) kullanır (02_MIMARI.md bölüm 8).
Kesici sayfaları, oynatıcının o anki saniyesini tek tıkla başlangıç/bitiş alanına aktarabilir.
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from lirik_studio.ui import strings_tr as S


def format_mmss_ms(seconds: float) -> str:
    """Saniyeyi `DD:SS.d` biçiminde okunaklı metne çevirir."""
    seconds = max(0.0, seconds)
    mins = int(seconds // 60)
    secs = seconds - mins * 60
    return f"{mins:02d}:{secs:04.1f}"


class MediaPlayerWidget(QWidget):
    """Ses veya video oynatma, kaydırma çubuğu ve zaman göstergesi bileşeni."""

    position_seconds_changed = Signal(float)

    def __init__(self, show_video: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._duration_ms: int = 0
        self._slider_dragging: bool = False

        self._player = QMediaPlayer(self)
        self._audio_output = QAudioOutput(self)
        self._player.setAudioOutput(self._audio_output)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self._video_widget: QVideoWidget | None = None
        if show_video:
            self._video_widget = QVideoWidget(self)
            self._video_widget.setMinimumHeight(220)
            self._video_widget.setStyleSheet("background-color: #11131a; border-radius: 6px;")
            self._player.setVideoOutput(self._video_widget)
            layout.addWidget(self._video_widget)

        controls = QHBoxLayout()
        self._btn_play = QPushButton(S.BTN_PLAY, self)
        self._btn_stop = QPushButton(S.BTN_STOP, self)
        self._btn_play.setEnabled(False)
        self._btn_stop.setEnabled(False)

        self._slider = QSlider(Qt.Orientation.Horizontal, self)
        self._slider.setRange(0, 0)
        self._slider.setEnabled(False)

        self._lbl_time = QLabel("00:00.0 / 00:00.0", self)

        controls.addWidget(self._btn_play)
        controls.addWidget(self._btn_stop)
        controls.addWidget(self._slider, stretch=1)
        controls.addWidget(self._lbl_time)
        layout.addLayout(controls)

        self._btn_play.clicked.connect(self.toggle_play_pause)
        self._btn_stop.clicked.connect(self.stop)
        self._slider.sliderPressed.connect(self._on_slider_pressed)
        self._slider.sliderReleased.connect(self._on_slider_released)
        self._slider.sliderMoved.connect(self._on_slider_moved)

        self._player.positionChanged.connect(self._on_position_changed)
        self._player.durationChanged.connect(self._on_duration_changed)
        self._player.playbackStateChanged.connect(self._on_state_changed)

    def load_media(self, file_path: Path, known_duration_sec: float | None = None) -> None:
        """Verilen ses veya video dosyasını oynatıcıya yükler."""
        self.stop()
        if known_duration_sec is not None and known_duration_sec > 0:
            self._duration_ms = int(round(known_duration_sec * 1000))
            self._slider.setRange(0, self._duration_ms)
            self._update_time_label(0)
        self._player.setSource(QUrl.fromLocalFile(str(file_path)))
        self._btn_play.setEnabled(True)
        self._btn_stop.setEnabled(True)
        self._slider.setEnabled(True)

    def current_seconds(self) -> float:
        """Oynatıcının o anki konumunu saniye cinsinden döndürür."""
        return round(self._player.position() / 1000.0, 2)

    def seek_to_seconds(self, seconds: float) -> None:
        """Oynatıcıyı verilen saniye konumuna taşır."""
        target_ms = max(0, min(self._duration_ms, int(round(seconds * 1000))))
        self._player.setPosition(target_ms)
        self._slider.setValue(target_ms)
        self._update_time_label(target_ms)

    def toggle_play_pause(self) -> None:
        if self._player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self._player.pause()
        else:
            self._player.play()

    def stop(self) -> None:
        self._player.stop()

    def _on_state_changed(self, state: QMediaPlayer.PlaybackState) -> None:
        if state == QMediaPlayer.PlaybackState.PlayingState:
            self._btn_play.setText(S.BTN_PAUSE)
        else:
            self._btn_play.setText(S.BTN_PLAY)

    def _on_position_changed(self, pos_ms: int) -> None:
        if not self._slider_dragging:
            self._slider.setValue(pos_ms)
        self._update_time_label(pos_ms)
        self.position_seconds_changed.emit(pos_ms / 1000.0)

    def _on_duration_changed(self, dur_ms: int) -> None:
        self._duration_ms = max(0, dur_ms)
        self._slider.setRange(0, self._duration_ms)
        self._update_time_label(self._player.position())

    def _on_slider_pressed(self) -> None:
        self._slider_dragging = True

    def _on_slider_released(self) -> None:
        self._slider_dragging = False
        self._player.setPosition(self._slider.value())

    def _on_slider_moved(self, pos_ms: int) -> None:
        self._update_time_label(pos_ms)

    def _update_time_label(self, pos_ms: int) -> None:
        cur_txt = format_mmss_ms(pos_ms / 1000.0)
        tot_txt = format_mmss_ms(self._duration_ms / 1000.0)
        self._lbl_time.setText(f"{cur_txt} / {tot_txt}")
