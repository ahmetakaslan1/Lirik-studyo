"""Ses ve video dosyalarını oynatmak ve anlık saniye konumunu okumak için bileşen.

`QtMultimedia` (`QMediaPlayer`, `QAudioOutput`, `QVideoWidget`) kullanır (02_MIMARI.md bölüm 8).
Seçili bir kırpma aralığı (`[start_sec, end_sec]`) verildiğinde yalnızca o aralıkta çalar;
başlangıç noktasından öncesi ve bitiş noktasından sonrası çalmaz.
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
        self._bound_start_ms: int = 0
        self._bound_end_ms: int = 0
        self._slider_dragging: bool = False

        self._player = QMediaPlayer(self)
        self._audio_output = QAudioOutput(self)
        self._player.setAudioOutput(self._audio_output)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self._video_widget: QVideoWidget | None = None
        if show_video:
            self._video_widget = QVideoWidget(self)
            self._video_widget.setMinimumHeight(210)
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
        self._player.stop()
        if known_duration_sec is not None and known_duration_sec > 0:
            self._duration_ms = int(round(known_duration_sec * 1000))
            self._bound_start_ms = 0
            self._bound_end_ms = self._duration_ms
            self._slider.setRange(0, self._duration_ms)
            self._update_time_label(0)
        self._player.setSource(QUrl.fromLocalFile(str(file_path)))
        self._btn_play.setEnabled(True)
        self._btn_stop.setEnabled(True)
        self._slider.setEnabled(True)

    def set_playback_bounds(
        self, start_sec: float, end_sec: float, jump_to_start: bool = False
    ) -> None:
        """Oynatıcının çalabileceği `[start_sec, end_sec]` sınırlarını günceller.

        Kullanıcı sol tutamacı örn. 50. saniyeye çektiğinde oynatıcı 50. saniyeye
        konumlanır; böylece kırpılan başlangıçtan öncesi çalmaz.
        """
        self._bound_start_ms = max(0, int(round(start_sec * 1000)))
        max_end = self._duration_ms if self._duration_ms > 0 else int(round(end_sec * 1000))
        self._bound_end_ms = max(
            self._bound_start_ms + 50,
            min(max_end, int(round(end_sec * 1000))),
        )

        cur_ms = self._player.position()
        if jump_to_start or cur_ms < self._bound_start_ms:
            self.seek_to_seconds(self._bound_start_ms / 1000.0)
        elif cur_ms > self._bound_end_ms:
            self.seek_to_seconds(self._bound_end_ms / 1000.0)

    def current_seconds(self) -> float:
        """Oynatıcının o anki konumunu saniye cinsinden döndürür."""
        return round(self._player.position() / 1000.0, 2)

    def seek_to_seconds(self, seconds: float) -> None:
        """Oynatıcıyı seçili `[start, end]` sınırları içinde verilen saniyeye taşır."""
        upper_ms = self._bound_end_ms if self._bound_end_ms > 0 else self._duration_ms
        lower_ms = self._bound_start_ms
        target_ms = max(lower_ms, min(upper_ms, int(round(seconds * 1000))))
        self._player.setPosition(target_ms)
        self._slider.setValue(target_ms)
        self._update_time_label(target_ms)
        self.position_seconds_changed.emit(target_ms / 1000.0)

    def toggle_play_pause(self) -> None:
        if self._player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self._player.pause()
        else:
            cur_ms = self._player.position()
            end_limit = self._bound_end_ms if self._bound_end_ms > 0 else self._duration_ms
            # Konum seçili başlangıçtan önceyse veya bitişe ulaştıysa başlangıçtan başlat
            if cur_ms < self._bound_start_ms or (end_limit > 0 and cur_ms >= end_limit - 120):
                self._player.setPosition(self._bound_start_ms)
                self._slider.setValue(self._bound_start_ms)
            self._player.play()

    def stop(self) -> None:
        """Oynatmayı durdurur ve imleci seçili başlangıç saniyesine (`start_sec`) getirir."""
        self._player.pause()
        self._player.setPosition(self._bound_start_ms)
        self._slider.setValue(self._bound_start_ms)
        self._update_time_label(self._bound_start_ms)
        self.position_seconds_changed.emit(self._bound_start_ms / 1000.0)

    def _on_state_changed(self, state: QMediaPlayer.PlaybackState) -> None:
        if state == QMediaPlayer.PlaybackState.PlayingState:
            self._btn_play.setText(S.BTN_PAUSE)
        else:
            self._btn_play.setText(S.BTN_PLAY)

    def _on_position_changed(self, pos_ms: int) -> None:
        # Seçili bitiş saniyesine ulaşıldığında otomatik duraklat ve başlangıca dön
        if (
            self._bound_end_ms > 0
            and pos_ms >= self._bound_end_ms
            and self._player.playbackState() == QMediaPlayer.PlaybackState.PlayingState
        ):
            self._player.pause()
            self._player.setPosition(self._bound_start_ms)
            pos_ms = self._bound_start_ms

        if not self._slider_dragging:
            self._slider.setValue(pos_ms)
        self._update_time_label(pos_ms)
        self.position_seconds_changed.emit(pos_ms / 1000.0)

    def _on_duration_changed(self, dur_ms: int) -> None:
        if dur_ms <= 0:
            return
        prev_dur = self._duration_ms
        self._duration_ms = dur_ms
        self._slider.setRange(0, self._duration_ms)
        if self._bound_end_ms <= 0 or self._bound_end_ms == prev_dur:
            self._bound_end_ms = self._duration_ms
        self._update_time_label(self._player.position())

    def _on_slider_pressed(self) -> None:
        self._slider_dragging = True

    def _on_slider_released(self) -> None:
        self._slider_dragging = False
        self.seek_to_seconds(self._slider.value() / 1000.0)

    def _on_slider_moved(self, pos_ms: int) -> None:
        clamped = max(self._bound_start_ms, min(self._bound_end_ms or self._duration_ms, pos_ms))
        if clamped != pos_ms:
            self._slider.setValue(clamped)
        self._update_time_label(clamped)

    def _update_time_label(self, pos_ms: int) -> None:
        cur_txt = format_mmss_ms(pos_ms / 1000.0)
        tot_txt = format_mmss_ms(self._duration_ms / 1000.0)
        self._lbl_time.setText(f"{cur_txt} / {tot_txt}")
