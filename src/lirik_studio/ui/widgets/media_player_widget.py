"""Ses ve video dosyalarını oynatmak ve anlık saniye konumunu okumak için bileşen.

`QtMultimedia` (`QMediaPlayer`, `QAudioOutput`, `QVideoWidget`) kullanır (02_MIMARI.md bölüm 8).
Seçili bir kırpma aralığı (`[start_sec, end_sec]`) verildiğinde yalnızca o aralıkta çalar;
başlangıç noktasından öncesi ve bitiş noktasından sonrası çalmaz.
"""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QKeyEvent, QMouseEvent, QResizeEvent
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (
    QFrame,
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


class _InteractiveVideoWidget(QVideoWidget):
    """Çift tıklama ve F / Esc tuşlarıyla tam ekran açıp kapatmayı destekleyen video yüzeyi."""

    toggle_fullscreen_requested = Signal()
    exit_fullscreen_requested = Signal()

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.toggle_fullscreen_requested.emit()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        if event.key() == Qt.Key.Key_Escape:
            self.exit_fullscreen_requested.emit()
            event.accept()
            return
        if event.key() == Qt.Key.Key_F:
            self.toggle_fullscreen_requested.emit()
            event.accept()
            return
        super().keyPressEvent(event)


class _JumpableSlider(QSlider):
    """Tıklanan yere doğrudan atlayan ve sürüklerken titremeyen kaydırma çubuğu."""

    scrubbed = Signal(int)

    def __init__(self, orientation: Qt.Orientation, parent: QWidget | None = None) -> None:
        super().__init__(orientation, parent)
        self.setPageStep(0)
        self.setSingleStep(100)
        self.setMinimumWidth(100)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(
            """
            QSlider::groove:horizontal {
                background: #1e293b;
                height: 8px;
                border-radius: 4px;
            }
            QSlider::sub-page:horizontal {
                background: #38bdf8;
                border-radius: 4px;
            }
            QSlider::handle:horizontal {
                background: #f8fafc;
                border: 2px solid #38bdf8;
                width: 16px;
                height: 16px;
                margin: -4px 0px;
                border-radius: 8px;
            }
            QSlider::handle:horizontal:hover {
                background: #bae6fd;
            }
            """
        )

    def _pos_to_val(self, x_px: float) -> int:
        if self.maximum() <= self.minimum():
            return self.minimum()
        w = float(self.width())
        if w > 24.0:
            rel = max(0.0, min(1.0, (x_px - 8.0) / (w - 16.0)))
        else:
            rel = max(0.0, min(1.0, x_px / max(1.0, w)))
        val = int(round(self.minimum() + rel * (self.maximum() - self.minimum())))
        return max(self.minimum(), min(self.maximum(), val))

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.isEnabled():
            val = self._pos_to_val(event.position().x())
            self.setSliderDown(True)
            self.setValue(val)
            self.sliderPressed.emit()
            self.sliderMoved.emit(val)
            self.scrubbed.emit(val)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self.isSliderDown() and self.isEnabled():
            val = self._pos_to_val(event.position().x())
            self.setValue(val)
            self.sliderMoved.emit(val)
            self.scrubbed.emit(val)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.isSliderDown():
            val = self._pos_to_val(event.position().x())
            self.setValue(val)
            self.setSliderDown(False)
            self.sliderReleased.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)


class _Aspect16x9VideoFrame(QFrame):
    """Video yüzeyini mevcut alana 16:9 oranında ortalayarak sahte siyah kenarlıkları azaltır."""

    def __init__(self, video_widget: QWidget, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._video = video_widget
        self._video.setParent(self)
        self.setMinimumHeight(140)
        self.setStyleSheet("background-color: #0b1120; border: 1px solid #1e293b; border-radius: 6px;")

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._fit_video()

    def _fit_video(self) -> None:
        if self._video.parent() is not self:
            return
        pad = 2
        avail_w = max(16, self.width() - pad * 2)
        avail_h = max(16, self.height() - pad * 2)
        target_w = avail_w
        target_h = int(round(target_w * 9.0 / 16.0))
        if target_h > avail_h:
            target_h = avail_h
            target_w = int(round(target_h * 16.0 / 9.0))
        x = (self.width() - target_w) // 2
        y = (self.height() - target_h) // 2
        self._video.setGeometry(x, y, target_w, target_h)


class _FullscreenVideoHost(QWidget):
    """Windows Qt6 ortamında kırpılma/küçülme olmadan gerçek tam ekran video oynatan üst pencere."""

    exit_requested = Signal()
    play_pause_requested = Signal()

    def __init__(self, on_exit: Callable[[], None]) -> None:
        super().__init__(None, Qt.WindowType.Window)
        self._on_exit = on_exit
        self.setStyleSheet("background-color: #000000; color: #f8fafc;")
        self.setWindowTitle(S.APP_TITLE)
        self.host_layout = QVBoxLayout(self)
        self.host_layout.setContentsMargins(0, 0, 0, 0)
        self.host_layout.setSpacing(0)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        if event.key() in (Qt.Key.Key_Escape, Qt.Key.Key_F):
            self.exit_requested.emit()
            event.accept()
            return
        if event.key() == Qt.Key.Key_Space:
            self.play_pause_requested.emit()
            event.accept()
            return
        super().keyPressEvent(event)

    def closeEvent(self, event) -> None:  # noqa: N802
        self._on_exit()
        super().closeEvent(event)


class MediaPlayerWidget(QWidget):
    """Ses veya video oynatma, kaydırma çubuğu, tam ekran ve zaman göstergesi bileşeni."""

    position_seconds_changed = Signal(float)
    fullscreen_changed = Signal(bool)

    def __init__(self, show_video: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._duration_ms: int = 0
        self._bound_start_ms: int = 0
        self._bound_end_ms: int = 0
        self._slider_dragging: bool = False
        self._is_fullscreen: bool = False
        self._before_play_hook: Callable[[], bool] | None = None
        self._fs_window: _FullscreenVideoHost | None = None

        self._player = QMediaPlayer(self)
        self._audio_output = QAudioOutput(self)
        self._player.setAudioOutput(self._audio_output)

        self._main_layout = QVBoxLayout(self)
        self._main_layout.setContentsMargins(0, 0, 0, 0)
        self._main_layout.setSpacing(4)

        self._video_frame: _Aspect16x9VideoFrame | None = None
        self._video_widget: _InteractiveVideoWidget | None = None
        self._btn_fullscreen: QPushButton | None = None
        if show_video:
            self._video_widget = _InteractiveVideoWidget(self)
            self._video_widget.setStyleSheet("background-color: #000000;")
            self._video_widget.toggle_fullscreen_requested.connect(self.toggle_fullscreen)
            self._video_widget.exit_fullscreen_requested.connect(lambda: self.set_fullscreen(False))
            self._player.setVideoOutput(self._video_widget)
            self._video_frame = _Aspect16x9VideoFrame(self._video_widget, self)
            self._main_layout.addWidget(self._video_frame, stretch=1)

        self._controls_bar = QWidget(self)
        controls = QHBoxLayout(self._controls_bar)
        controls.setContentsMargins(0, 0, 0, 0)
        self._btn_play = QPushButton(S.BTN_PLAY, self)
        self._btn_stop = QPushButton(S.BTN_STOP, self)
        self._btn_play.setEnabled(False)
        self._btn_stop.setEnabled(False)

        self._slider = _JumpableSlider(Qt.Orientation.Horizontal, self)
        self._slider.setRange(0, 0)
        self._slider.setEnabled(False)

        self._lbl_time = QLabel("00:00.0 / 00:00.0", self)

        controls.addWidget(self._btn_play)
        controls.addWidget(self._btn_stop)
        controls.addWidget(self._slider, stretch=1)
        controls.addWidget(self._lbl_time)
        if show_video:
            self._btn_fullscreen = QPushButton(S.BTN_FULLSCREEN, self)
            self._btn_fullscreen.setToolTip(S.SC_LBL_FULLSCREEN)
            self._btn_fullscreen.clicked.connect(self.toggle_fullscreen)
            controls.addWidget(self._btn_fullscreen)
        self._main_layout.addWidget(self._controls_bar)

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

    def set_before_play_hook(self, hook: Callable[[], bool] | None) -> None:
        """Oynat düğmesine basıldığında önce sahne önizlemesi üretmek için kanca fonksiyonu tanımlar."""
        self._before_play_hook = hook

    def set_play_button_enabled(self, enabled: bool) -> None:
        self._btn_play.setEnabled(enabled)

    def is_fullscreen(self) -> bool:
        return self._is_fullscreen

    def _restore_from_fullscreen(self) -> None:
        if not self._is_fullscreen and self._fs_window is None:
            return
        self._is_fullscreen = False
        if self._video_widget is not None:
            if self._video_frame is not None:
                self._video_widget.setParent(self._video_frame)
                self._video_frame._fit_video()
            else:
                self._main_layout.insertWidget(0, self._video_widget, stretch=1)
            self._video_widget.show()
        self._main_layout.addWidget(self._controls_bar)
        self._controls_bar.show()
        fs_win = self._fs_window
        self._fs_window = None
        if fs_win is not None:
            fs_win.hide()
            fs_win.deleteLater()
        if self._btn_fullscreen is not None:
            self._btn_fullscreen.setText(S.BTN_FULLSCREEN)
        self.fullscreen_changed.emit(False)

    def set_fullscreen(self, enabled: bool) -> bool:
        """Video yüzeyini ve kontrol çubuğunu tam ekran bağımsız pencereye alır veya geri yerleştirir."""
        if self._video_widget is None:
            return False
        want = bool(enabled)
        if want == self._is_fullscreen:
            return self._is_fullscreen

        if want:
            self._is_fullscreen = True
            fs_win = _FullscreenVideoHost(self._restore_from_fullscreen)
            fs_win.exit_requested.connect(lambda: self.set_fullscreen(False))
            fs_win.play_pause_requested.connect(self.toggle_play_pause)
            fs_win.host_layout.addWidget(self._video_widget, stretch=1)
            fs_win.host_layout.addWidget(self._controls_bar)
            self._video_widget.show()
            self._controls_bar.show()
            if self._btn_fullscreen is not None:
                self._btn_fullscreen.setText(S.BTN_EXIT_FULLSCREEN)
            self._fs_window = fs_win
            fs_win.showFullScreen()
            fs_win.raise_()
            fs_win.activateWindow()
            self.fullscreen_changed.emit(True)
        else:
            self._restore_from_fullscreen()
        return self._is_fullscreen

    def toggle_fullscreen(self) -> bool:
        """Tam ekran durumunu tersine çevirir (`F` tuşu veya sağ alt tam ekran düğmesi)."""
        return self.set_fullscreen(not self._is_fullscreen)

    def toggle_play_pause(self) -> None:
        if self._player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self._player.pause()
        else:
            if self._before_play_hook is not None and self._before_play_hook():
                return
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

        if not self._slider_dragging and not self._slider.isSliderDown():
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
        self._player.setPosition(clamped)
        self.position_seconds_changed.emit(clamped / 1000.0)

    def _update_time_label(self, pos_ms: int) -> None:
        cur_txt = format_mmss_ms(pos_ms / 1000.0)
        tot_txt = format_mmss_ms(self._duration_ms / 1000.0)
        self._lbl_time.setText(f"{cur_txt} / {tot_txt}")
