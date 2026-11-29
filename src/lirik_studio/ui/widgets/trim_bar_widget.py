"""İki yandan sürüklenebilir, ses dalga formlu (waveform) görsel kırpma şeridi.

Hem MP3/Ses Kesici hem de Video Kesici sayfalarında kullanılır. Kullanıcı sol ve
sağ mavi tutamaçları fareyle sürükleyerek kesim aralığını ayarlayabilir; altındaki
sayısal kutularla çift yönlü senkronize çalışır.
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QMouseEvent, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from lirik_studio.core.waveform_extractor import extract_audio_peaks
from lirik_studio.ui import strings_tr as S
from lirik_studio.ui.widgets.time_input_widget import seconds_to_clock_text

HANDLE_WIDTH = 10.0
SIDE_MARGIN = 34.0
TOP_BUBBLE_SPACE = 26.0
BOTTOM_SPACE = 16.0


class _WaveformTrimCanvas(QWidget):
    """Dalga formunu, sol/sağ sürükleme tutamaçlarını ve oynatma çizgisini çizen tuval."""

    range_dragged = Signal(float, float)
    seek_clicked = Signal(float)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(138)
        self.setMouseTracking(True)

        self._duration: float = 0.0
        self._start_sec: float = 0.0
        self._end_sec: float = 0.0
        self._playhead_sec: float = 0.0
        self._file_title: str = ""
        self._peaks: list[float] = [0.15] * 240
        self._drag_mode: str | None = None  # "start", "end", "playhead"

    def set_media_data(self, duration: float, file_title: str, peaks: list[float]) -> None:
        self._duration = max(0.0, float(duration))
        self._start_sec = 0.0
        self._end_sec = self._duration
        self._playhead_sec = 0.0
        self._file_title = file_title
        self._peaks = peaks if peaks else [0.15] * 240
        self.update()

    def set_range(self, start_sec: float, end_sec: float) -> None:
        if self._duration <= 0:
            return
        self._start_sec = max(0.0, min(start_sec, self._duration))
        self._end_sec = max(self._start_sec, min(end_sec, self._duration))
        self._playhead_sec = max(self._start_sec, min(self._playhead_sec, self._end_sec))
        self.update()

    def set_playhead(self, seconds: float) -> None:
        if self._duration <= 0:
            self._playhead_sec = 0.0
        else:
            self._playhead_sec = max(self._start_sec, min(seconds, self._end_sec))
        self.update()

    def _track_rect(self) -> QRectF:
        w = max(100.0, float(self.width()) - 2 * SIDE_MARGIN)
        h = max(60.0, float(self.height()) - TOP_BUBBLE_SPACE - BOTTOM_SPACE)
        return QRectF(SIDE_MARGIN, TOP_BUBBLE_SPACE, w, h)

    def _sec_to_x(self, sec: float, track: QRectF) -> float:
        if self._duration <= 0:
            return track.left()
        ratio = max(0.0, min(1.0, sec / self._duration))
        return track.left() + ratio * track.width()

    def _x_to_sec(self, x: float, track: QRectF) -> float:
        if self._duration <= 0 or track.width() <= 0:
            return 0.0
        ratio = max(0.0, min(1.0, (x - track.left()) / track.width()))
        return round(ratio * self._duration, 2)

    def paintEvent(self, _event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        track = self._track_rect()

        # 1. Ana şerit arka planı (koyu mavi/lacivert)
        bg_path = QPainterPath()
        bg_path.addRoundedRect(track, 6.0, 6.0)
        painter.fillPath(bg_path, QColor("#0b3559"))

        start_x = self._sec_to_x(self._start_sec, track)
        end_x = self._sec_to_x(self._end_sec, track) if self._duration > 0 else track.right()

        # 2. Dalga formu (yeşil dikey çubuklar)
        if self._peaks:
            count = len(self._peaks)
            step = track.width() / max(1, count)
            mid_y = track.center().y() + 4.0
            max_half_h = (track.height() - 26.0) * 0.48
            active_pen = QPen(QColor("#00e676"), max(1.2, step * 0.62))
            inactive_pen = QPen(QColor("#1e5b4a"), max(1.2, step * 0.62))

            for idx, peak in enumerate(self._peaks):
                cx = track.left() + (idx + 0.5) * step
                half_h = max(2.0, peak * max_half_h)
                painter.setPen(active_pen if start_x <= cx <= end_x else inactive_pen)
                painter.drawLine(QPointF(cx, mid_y - half_h), QPointF(cx, mid_y + half_h))

        # 3. Kesim dışında kalan sol ve sağ bölgeleri karart
        dim_color = QColor(6, 14, 26, 175)
        if start_x > track.left():
            painter.fillRect(QRectF(track.left(), track.top(), start_x - track.left(), track.height()), dim_color)
        if end_x < track.right():
            painter.fillRect(QRectF(end_x, track.top(), track.right() - end_x, track.height()), dim_color)

        # 4. Seçili aralık üst/alt çerçeve çizgisi
        painter.setPen(QPen(QColor("#00e5ff"), 2.0))
        painter.drawLine(QPointF(start_x, track.top()), QPointF(end_x, track.top()))
        painter.drawLine(QPointF(start_x, track.bottom()), QPointF(end_x, track.bottom()))

        # 5. Dosya adı (seçili kutunun üst ortasında) ve seçili süre (seçili kutunun alt ortasında)
        font_small = QFont("Segoe UI", 9, QFont.Weight.Bold)
        painter.setFont(font_small)
        box_w = max(60.0, end_x - start_x)
        box_left = min(max(track.left(), start_x), track.right() - box_w)
        if self._file_title:
            painter.setPen(QColor("#38bdf8"))
            painter.drawText(
                QRectF(box_left + 6, track.top() + 4, box_w - 12, 18),
                Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop,
                self._file_title,
            )

        if self._duration > 0:
            sel_dur = max(0.0, self._end_sec - self._start_sec)
            painter.setPen(QColor("#e2e8f0"))
            painter.drawText(
                QRectF(box_left + 6, track.bottom() - 19, box_w - 12, 17),
                Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignBottom,
                seconds_to_clock_text(sel_dur),
            )

        # 6. Oynatma imleci (Playhead)
        if self._duration > 0:
            play_x = self._sec_to_x(self._playhead_sec, track)
            painter.setPen(QPen(QColor("#facc15"), 1.8))
            painter.drawLine(QPointF(play_x, track.top()), QPointF(play_x, track.bottom()))

        # 7. Sol ve sağ mavi sürükleme tutamaçları ve üst zaman baloncukları
        self._draw_handle(painter, start_x, track, seconds_to_clock_text(self._start_sec), is_left=True)
        self._draw_handle(painter, end_x, track, seconds_to_clock_text(self._end_sec), is_left=False)

    def _draw_handle(
        self, painter: QPainter, x_pos: float, track: QRectF, label_text: str, is_left: bool
    ) -> None:
        hx = x_pos - HANDLE_WIDTH / 2.0
        handle_rect = QRectF(hx, track.top(), HANDLE_WIDTH, track.height())
        path = QPainterPath()
        path.addRoundedRect(handle_rect, 4.0, 4.0)
        painter.fillPath(path, QColor("#00e5ff"))

        # Tutamaç üzerindeki 3 nokta (⋮)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#082f49"))
        cy = track.center().y()
        for offset in (-6.0, 0.0, 6.0):
            painter.drawEllipse(QPointF(x_pos, cy + offset), 1.6, 1.6)

        # Tepedeki beyaz zaman baloncuğu (00:00.0)
        bubble_w = 56.0
        bubble_h = 20.0
        bx = x_pos - bubble_w / 2.0
        if is_left:
            bx = max(4.0, min(bx, float(self.width()) - bubble_w - 4.0))
        else:
            bx = max(4.0, min(bx, float(self.width()) - bubble_w - 4.0))
        bubble_rect = QRectF(bx, 2.0, bubble_w, bubble_h)

        b_path = QPainterPath()
        b_path.addRoundedRect(bubble_rect, 9.0, 9.0)
        painter.fillPath(b_path, QColor("#f8fafc"))

        painter.setPen(QColor("#0f172a"))
        painter.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        painter.drawText(bubble_rect, Qt.AlignmentFlag.AlignCenter, label_text)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._duration <= 0 or event.button() != Qt.MouseButton.LeftButton:
            return
        track = self._track_rect()
        mx = event.position().x()
        start_x = self._sec_to_x(self._start_sec, track)
        end_x = self._sec_to_x(self._end_sec, track)

        dist_start = abs(mx - start_x)
        dist_end = abs(mx - end_x)
        hit_radius = 14.0

        if dist_start <= hit_radius and dist_start <= dist_end:
            self._drag_mode = "start"
        elif dist_end <= hit_radius:
            self._drag_mode = "end"
        else:
            self._drag_mode = "playhead"
            raw_sec = self._x_to_sec(mx, track)
            clamped_sec = max(self._start_sec, min(raw_sec, self._end_sec))
            self.set_playhead(clamped_sec)
            self.seek_clicked.emit(clamped_sec)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        track = self._track_rect()
        mx = event.position().x()

        if self._drag_mode is None:
            if self._duration > 0:
                start_x = self._sec_to_x(self._start_sec, track)
                end_x = self._sec_to_x(self._end_sec, track)
                if abs(mx - start_x) <= 14.0 or abs(mx - end_x) <= 14.0:
                    self.setCursor(Qt.CursorShape.SizeHorCursor)
                else:
                    self.setCursor(Qt.CursorShape.PointingHandCursor)
            return

        sec = self._x_to_sec(mx, track)
        min_gap = 0.1
        if self._drag_mode == "start":
            self._start_sec = min(sec, max(0.0, self._end_sec - min_gap))
            # Sol tutamacı çektiğimizde oynatma başlangıcı da oraya gelsin
            self._playhead_sec = self._start_sec
            self.update()
            self.range_dragged.emit(self._start_sec, self._end_sec)
            self.seek_clicked.emit(self._start_sec)
        elif self._drag_mode == "end":
            self._end_sec = max(sec, min(self._duration, self._start_sec + min_gap))
            if self._playhead_sec > self._end_sec:
                self._playhead_sec = self._end_sec
                self.seek_clicked.emit(self._end_sec)
            self.update()
            self.range_dragged.emit(self._start_sec, self._end_sec)
        elif self._drag_mode == "playhead":
            clamped_sec = max(self._start_sec, min(sec, self._end_sec))
            self.set_playhead(clamped_sec)
            self.seek_clicked.emit(clamped_sec)

    def mouseReleaseEvent(self, _event: QMouseEvent) -> None:  # noqa: N802
        self._drag_mode = None


class TrimBarWidget(QWidget):
    """Üst bilgi satırı, Sıfırla düğmesi ve çift tutamaçlı dalga formu şeridi."""

    range_changed = Signal(float, float)
    seek_requested = Signal(float)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._duration: float = 0.0

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 4, 0, 4)
        root.setSpacing(6)

        header = QHBoxLayout()
        badge_lbl = QLabel(S.TRIM_BADGE_TITLE, self)
        badge_lbl.setStyleSheet(
            "background-color: #0f2942; color: #38bdf8; font-weight: bold; "
            "padding: 4px 10px; border-radius: 6px;"
        )
        header.addWidget(badge_lbl)

        self._lbl_summary = QLabel("", self)
        self._lbl_summary.setStyleSheet("color: #cbd5e1; font-size: 12px;")
        header.addWidget(self._lbl_summary, stretch=1)

        self._btn_reset = QPushButton(S.BTN_RESET_TRIM, self)
        self._btn_reset.setEnabled(False)
        self._btn_reset.clicked.connect(self.reset_range)
        header.addWidget(self._btn_reset)
        root.addLayout(header)

        self._canvas = _WaveformTrimCanvas(self)
        self._canvas.range_dragged.connect(self._on_canvas_dragged)
        self._canvas.seek_clicked.connect(self.seek_requested.emit)
        root.addWidget(self._canvas)

    def load_media(self, media_path: Path, duration: float) -> None:
        """Medya dosyasının dalga formunu çıkarır ve şeridi tam süreye hazırlar."""
        self._duration = max(0.0, float(duration))
        peaks = extract_audio_peaks(media_path, num_buckets=260)
        self._canvas.set_media_data(self._duration, media_path.name, peaks)
        self._btn_reset.setEnabled(self._duration > 0)
        self._update_summary(0.0, self._duration)

    def set_range(self, start_sec: float, end_sec: float) -> None:
        """Dışarıdan (sayısal kutulardan) gelen başlangıç ve bitişi tutamaçlara yansıtır."""
        self._canvas.set_range(start_sec, end_sec)
        self._update_summary(start_sec, end_sec)

    def set_playhead(self, seconds: float) -> None:
        """Oynatıcının anlık saniyesini şerit üzerinde gösterir."""
        self._canvas.set_playhead(seconds)

    def reset_range(self) -> None:
        """Kırpma tutamaçlarını dosyanın en başına ve en sonuna sıfırlar."""
        if self._duration <= 0:
            return
        self._canvas.set_range(0.0, self._duration)
        self._update_summary(0.0, self._duration)
        self.range_changed.emit(0.0, round(self._duration, 2))

    def _on_canvas_dragged(self, start_sec: float, end_sec: float) -> None:
        self._update_summary(start_sec, end_sec)
        self.range_changed.emit(start_sec, end_sec)

    def _update_summary(self, start_sec: float, end_sec: float) -> None:
        dur = max(0.0, end_sec - start_sec)
        self._lbl_summary.setText(
            S.TRIM_SELECTION_INFO.format(
                start_fmt=seconds_to_clock_text(start_sec),
                end_fmt=seconds_to_clock_text(end_sec),
                dur_fmt=seconds_to_clock_text(dur),
                dur_sec=dur,
            )
        )
