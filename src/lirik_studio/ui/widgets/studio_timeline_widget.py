"""Clipchamp tarzı çok katmanlı görsel zaman çizelgesi bileşeni (`StudioTimelineWidget` — Faz 5, STU-09).

Özellikler:
- 3 yatay katman şeridi: `💬 Altyazı`, `🎬 Görsel/Video`, `🎵 Müzik` (yeşil dalga formuyla).
- Kliplerin sağ kenarından fareyle çekerek süre uzatma/kısaltma.
- Klipleri sürükleyerek sıralama değiştirme.
- İki klip arasındaki mor `[+]` geçiş kutucuğuna tıklayarak geçiş seçme/düzenleme.
- Müzik görsellerden uzunsa kalan kısmı `⬛ Siyah / Arka Plan Boşluğu` olarak görsel gösterme.
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QDragEnterEvent,
    QDragLeaveEvent,
    QDragMoveEvent,
    QDropEvent,
    QFont,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QWheelEvent,
)
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from lirik_studio.core.waveform_extractor import extract_audio_peaks
from lirik_studio.formats.srt import SubtitleLine
from lirik_studio.modules.subtitles import load_subtitle_file
from lirik_studio.project.models import PRESET_PREFIX, PROCEDURAL_PRESETS, StudioProject
from lirik_studio.ui import strings_tr as S
from lirik_studio.ui.widgets.time_input_widget import seconds_to_clock_text

TRANSITION_MIME_TYPE = "application/x-lirik-transition"
MEDIA_MIME_TYPE = "application/x-lirik-media"
TRANSITION_SHORT_NAMES_TR: dict[str, str] = {
    "fade": "Yumuşak",
    "fadeblack": "Kararma",
    "fadewhite": "Beyaz",
    "dissolve": "Erime",
    "wipeleft": "Sol Sil",
    "wiperight": "Sağ Sil",
    "wipeup": "Üst Sil",
    "wipedown": "Alt Sil",
    "slideleft": "Sol Kay",
    "slideright": "Sağ Kay",
    "circleopen": "Daire+",
    "circleclose": "Daire−",
    "zoomin": "Yaklaş",
    "pixelize": "Piksel",
    "none": "Yok",
}

LEFT_HEADER_W = 122.0
RULER_H = 20.0
SUB_TRACK_Y = 23.0
SUB_TRACK_H = 24.0
VIS_TRACK_Y = 51.0
VIS_TRACK_H = 52.0
AUD_TRACK_Y = 107.0
AUD_TRACK_H = 34.0
TOTAL_CANVAS_H = 144


class _TimelineCanvas(QWidget):
    """Zaman cetvelini, 3 katmanı, video ses 🔇/🔊 düğmesini, geçiş sürükle-bırakı ve [⇄] kutularını yönetir."""

    clip_selected = Signal(int)
    transition_badge_clicked = Signal(int)
    transition_dropped = Signal(int, str)
    media_dropped = Signal(int, str)
    project_modified = Signal()
    seek_requested = Signal(float)
    delete_selected_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(TOTAL_CANVAS_H)
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self._drop_hover_idx: int = -1

        self._project: StudioProject | None = None
        self._music_duration: float = 0.0
        self._audio_peaks: list[float] = []
        self._cached_audio_path: str = ""
        self._sub_lines: list[SubtitleLine] = []
        self._cached_sub_path: str = ""

        self._px_per_sec: float = 28.0
        self._selected_clip_idx: int = 0
        self._playhead_sec: float = 0.0

        self._drag_mode: str | None = None  # "resize", "reorder", "playhead"
        self._drag_clip_idx: int = -1
        self._drag_start_x: float = 0.0
        self._drag_orig_dur: float = 0.0

    def set_project_data(
        self,
        project: StudioProject,
        music_duration: float,
        selected_idx: int = -1,
    ) -> None:
        self._project = project
        self._music_duration = max(0.0, float(music_duration))
        if selected_idx >= 0:
            self._selected_clip_idx = selected_idx
        elif self._selected_clip_idx >= len(project.tracks.visual):
            self._selected_clip_idx = max(0, len(project.tracks.visual) - 1)

        self._refresh_cached_tracks()
        self._recalc_canvas_width()
        self.update()

    def set_pixels_per_second(self, px_per_sec: float) -> None:
        self._px_per_sec = max(6.0, min(140.0, float(px_per_sec)))
        self._recalc_canvas_width()
        self.update()

    def pixels_per_second(self) -> float:
        return self._px_per_sec

    def set_playhead(self, seconds: float) -> None:
        self._playhead_sec = max(0.0, float(seconds))
        self.update()

    def total_timeline_duration(self) -> float:
        vis_dur = self._visual_gross_duration()
        return max(10.0, vis_dur, self._music_duration)

    def _effective_transition_overlap(self, idx: int) -> float:
        """İki klip arasındaki FFmpeg `xfade` bindirme süresini döndürür."""
        if not self._project:
            return 0.0
        clips = self._project.tracks.visual
        if not (0 <= idx < len(clips) - 1):
            return 0.0
        cur_clip = clips[idx]
        next_clip = clips[idx + 1]
        tr = cur_clip.transition_out
        if tr and tr.type and tr.type != "none" and tr.duration > 0:
            return round(
                min(tr.duration, max(0.5, cur_clip.duration) * 0.45, max(0.5, next_clip.duration) * 0.45),
                3,
            )
        return 0.0

    def _visual_gross_duration(self) -> float:
        """FFmpeg geçiş bindirmeleri düşülmüş gerçek net görsel toplam süreyi döndürür."""
        if not self._project:
            return 0.0
        return self._project.total_visual_duration()

    def _refresh_cached_tracks(self) -> None:
        if not self._project:
            return
        # Müzik dalga formu önbelleği
        aud_path_str = ""
        if self._project.tracks.audio:
            asset = self._project.get_asset(self._project.tracks.audio[0].asset_id)
            if asset and Path(asset.path).exists():
                aud_path_str = asset.path
        if aud_path_str != self._cached_audio_path:
            self._cached_audio_path = aud_path_str
            self._audio_peaks = (
                extract_audio_peaks(Path(aud_path_str), num_buckets=240) if aud_path_str else []
            )

        # Altyazı satırları önbelleği
        sub_path_str = ""
        if self._project.tracks.subtitle:
            asset = self._project.get_asset(self._project.tracks.subtitle[0].asset_id)
            if asset and Path(asset.path).exists():
                sub_path_str = asset.path
        if sub_path_str != self._cached_sub_path:
            self._cached_sub_path = sub_path_str
            try:
                self._sub_lines = load_subtitle_file(Path(sub_path_str)) if sub_path_str else []
            except Exception:  # noqa: BLE001
                self._sub_lines = []

    def _recalc_canvas_width(self) -> None:
        tot = self.total_timeline_duration()
        needed_w = int(LEFT_HEADER_W + (tot + 5.0) * self._px_per_sec + 60)
        self.setMinimumWidth(max(780, needed_w))

    def _sec_to_x(self, sec: float) -> float:
        return LEFT_HEADER_W + max(0.0, sec) * self._px_per_sec

    def _x_to_sec(self, x: float) -> float:
        return max(0.0, round((x - LEFT_HEADER_W) / max(1.0, self._px_per_sec), 2))

    def _clip_rects(self) -> list[tuple[int, QRectF, QRectF | None]]:
        """Her görsel klibin FFmpeg geçiş süresiyle birebir uyumlu `(index, clip_rect, badge_rect)` listesini hesaplar."""
        if not self._project:
            return []
        out: list[tuple[int, QRectF, QRectF | None]] = []
        cursor_sec = 0.0
        clips = self._project.tracks.visual
        for idx, clip in enumerate(clips):
            dur = max(0.5, clip.duration)
            eff_tr = self._effective_transition_overlap(idx)
            net_dur = max(0.3, dur - eff_tr)
            x1 = self._sec_to_x(cursor_sec)
            w = max(24.0, net_dur * self._px_per_sec)
            rect = QRectF(x1, VIS_TRACK_Y, w, VIS_TRACK_H)

            badge_rect: QRectF | None = None
            if idx < len(clips) - 1:
                bx = x1 + w - 19.0
                by = VIS_TRACK_Y + VIS_TRACK_H / 2.0 - 14.0
                badge_rect = QRectF(bx, by, 38.0, 28.0)

            out.append((idx, rect, badge_rect))
            cursor_sec += net_dur
        return out

    def _mute_badge_rect(self, clip_rect: QRectF, idx: int = 0) -> QRectF:
        """Video klibin üstündeki tıklanabilir 🔇/🔊 düğmesi ([⇄] geçiş kutusuyla çakışmayacak konumda)."""
        left_pad = 22.0 if idx > 0 else 6.0
        return QRectF(clip_rect.left() + left_pad, clip_rect.top() + 5.0, 22.0, 20.0)

    def paintEvent(self, _event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = float(self.width())
        h = float(self.height())
        painter.fillRect(QRectF(0, 0, w, h), QColor("#0d1322"))

        # Sol katman başlıkları sütunu
        painter.fillRect(QRectF(0, 0, LEFT_HEADER_W - 4, h), QColor("#111827"))
        painter.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
        painter.setPen(QColor("#cbd5e1"))
        painter.drawText(
            QRectF(8, SUB_TRACK_Y, LEFT_HEADER_W - 14, SUB_TRACK_H),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            S.STU_TL_TRACK_SUB,
        )
        painter.drawText(
            QRectF(8, VIS_TRACK_Y, LEFT_HEADER_W - 14, VIS_TRACK_H),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            S.STU_TL_TRACK_VIS,
        )
        painter.drawText(
            QRectF(8, AUD_TRACK_Y, LEFT_HEADER_W - 14, AUD_TRACK_H),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            S.STU_TL_TRACK_AUD,
        )

        # Zaman cetveli (Ruler)
        self._draw_ruler(painter, w)

        # Katman arka plan şeritleri
        track_w = w - LEFT_HEADER_W - 8
        for ty, th in ((SUB_TRACK_Y, SUB_TRACK_H), (VIS_TRACK_Y, VIS_TRACK_H), (AUD_TRACK_Y, AUD_TRACK_H)):
            painter.fillRect(QRectF(LEFT_HEADER_W, ty, track_w, th), QColor("#161f33"))

        # 1. Altyazı katmanı
        self._draw_subtitle_track(painter)

        # 2. Görsel / Video katmanı + Siyah boşluk + [+] geçiş düğmeleri
        self._draw_visual_track(painter)

        # 3. Müzik katmanı
        self._draw_audio_track(painter)

        # 4. Oynatma Çizgisi (Playhead - beyaz dikey çizgi ve yuvarlak başlık)
        px = self._sec_to_x(self._playhead_sec)
        painter.setPen(QPen(QColor("#f8fafc"), 2.2))
        painter.drawLine(QPointF(px, 10.0), QPointF(px, h - 4.0))
        painter.setBrush(QColor("#f8fafc"))
        painter.drawEllipse(QPointF(px, 12.0), 6.0, 6.0)

    def _draw_ruler(self, painter: QPainter, width: float) -> None:
        tot = self.total_timeline_duration() + 10.0
        step_sec = 5 if self._px_per_sec >= 18 else (10 if self._px_per_sec >= 10 else 30)
        painter.setFont(QFont("Segoe UI", 8))
        painter.setPen(QColor("#94a3b8"))
        sec = 0
        while sec <= tot:
            x = self._sec_to_x(float(sec))
            if x > width - 10:
                break
            painter.drawLine(QPointF(x, RULER_H - 6), QPointF(x, RULER_H))
            mins, rem_s = divmod(sec, 60)
            painter.drawText(QRectF(x - 18, 2, 42, 16), Qt.AlignmentFlag.AlignCenter, f"{mins}:{rem_s:02d}")
            sec += step_sec

    def _draw_subtitle_track(self, painter: QPainter) -> None:
        if not self._sub_lines:
            return
        offset = self._project.tracks.subtitle[0].offset if (self._project and self._project.tracks.subtitle) else 0.0
        painter.setFont(QFont("Segoe UI", 8))
        for item in self._sub_lines:
            s = max(0.0, item.start + offset)
            e = max(s + 0.2, item.end + offset)
            x1 = self._sec_to_x(s)
            bw = max(14.0, (e - s) * self._px_per_sec - 2.0)
            rect = QRectF(x1, SUB_TRACK_Y + 3, bw, SUB_TRACK_H - 6)
            path = QPainterPath()
            path.addRoundedRect(rect, 4.0, 4.0)
            painter.fillPath(path, QColor("#0284c7"))
            painter.setPen(QColor("#f8fafc"))
            painter.drawText(
                rect.adjusted(4, 0, -4, 0),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                item.text,
            )

    def _draw_visual_track(self, painter: QPainter) -> None:
        if not self._project:
            return
        clip_rects = self._clip_rects()
        clips = self._project.tracks.visual

        for idx, rect, _badge in clip_rects:
            clip = clips[idx]
            asset = self._project.get_asset(clip.asset_id)
            is_preset = asset is not None and (
                asset.type == "preset" or asset.path.startswith(PRESET_PREFIX)
            )
            if is_preset and asset is not None:
                name = PROCEDURAL_PRESETS.get(asset.path, {}).get("title", asset.path)
            else:
                name = Path(asset.path).name if asset else clip.asset_id
            is_selected = idx == self._selected_clip_idx
            is_video = asset is not None and asset.type == "video"

            if is_preset:
                fill_col = QColor("#4c1d95")
            elif is_video:
                fill_col = QColor("#1e3a8a")
            else:
                fill_col = QColor("#0f766e")
            border_col = QColor("#a855f7") if is_selected else QColor("#38bdf8")
            border_w = 3.0 if is_selected else 1.4

            c_path = QPainterPath()
            c_path.addRoundedRect(rect.adjusted(1, 2, -1, -2), 6.0, 6.0)
            painter.fillPath(c_path, fill_col)
            painter.setPen(QPen(border_col, border_w))
            painter.drawPath(c_path)

            # Sağ kenardaki süre uzatma/kısaltma tutamacı (|)
            handle_rect = QRectF(rect.right() - 7.0, rect.top() + 8.0, 4.0, rect.height() - 16.0)
            painter.fillRect(handle_rect, QColor("#f8fafc") if is_selected else QColor("#94a3b8"))

            text_left_offset = 24.0 if idx > 0 else 8.0
            if is_video:
                m_rect = self._mute_badge_rect(rect, idx)
                m_path = QPainterPath()
                m_path.addRoundedRect(m_rect, 4.0, 4.0)
                is_muted = getattr(clip, "muted", True)
                painter.fillPath(m_path, QColor("#dc2626") if is_muted else QColor("#16a34a"))
                painter.setPen(QPen(QColor("#f8fafc"), 1.0))
                painter.drawPath(m_path)
                painter.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
                painter.drawText(m_rect, Qt.AlignmentFlag.AlignCenter, "🔇" if is_muted else "🔊")
                text_left_offset = (m_rect.right() - rect.left()) + 5.0

            painter.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
            painter.setPen(QColor("#f8fafc"))
            tag_prefix = "" if is_preset else ("🎬 " if is_video else "🖼 ")
            zoom_tag = " [Zoom]" if clip.zoom else ""
            painter.drawText(
                rect.adjusted(text_left_offset, 5, -12, -22),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop,
                f"{tag_prefix}{name}{zoom_tag}",
            )
            painter.setFont(QFont("Segoe UI", 8))
            painter.setPen(QColor("#e2e8f0"))
            painter.drawText(
                rect.adjusted(8, 24, -12, -3),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom,
                f"Süre: {seconds_to_clock_text(clip.duration)} ({clip.duration:.1f} sn)",
            )

        # Müzik görsellerden uzunsa, görsellerden sonraki siyah/arka plan boşluğunu çiz
        vis_gross = self._visual_gross_duration()
        if self._music_duration > vis_gross + 0.2:
            gap_sec = self._music_duration - vis_gross
            gx = self._sec_to_x(vis_gross)
            gw = gap_sec * self._px_per_sec
            gap_rect = QRectF(gx, VIS_TRACK_Y + 2, gw, VIS_TRACK_H - 4)
            painter.fillRect(gap_rect, QColor("#050811"))
            painter.setPen(QPen(QColor("#ef4444"), 1.5, Qt.PenStyle.DashLine))
            painter.drawRect(gap_rect)
            painter.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
            painter.setPen(QColor("#fca5a5"))
            painter.drawText(
                gap_rect.adjusted(8, 0, -8, 0),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                S.STU_TL_BLACK_GAP_TEXT.format(sec=gap_sec),
            )

        # İki klip arasındaki mor [⇄] geçiş kutucukları (tür kısa adı ve süre dahil)
        for idx, _rect, badge_rect in clip_rects:
            if badge_rect is None:
                continue
            clip = clips[idx]
            has_tr = clip.transition_out is not None and clip.transition_out.type != "none" and clip.transition_out.duration > 0
            is_drop_target = idx == self._drop_hover_idx
            b_path = QPainterPath()
            b_path.addRoundedRect(badge_rect, 6.0, 6.0)
            fill_c = QColor("#2563eb") if is_drop_target else (QColor("#7c3aed") if has_tr else QColor("#334155"))
            painter.fillPath(b_path, fill_c)
            painter.setPen(QPen(QColor("#facc15") if is_drop_target else QColor("#f8fafc"), 1.5 if is_drop_target else 1.1))
            painter.drawPath(b_path)
            if has_tr and clip.transition_out is not None:
                short_name = TRANSITION_SHORT_NAMES_TR.get(clip.transition_out.type, clip.transition_out.type[:6])
                painter.setFont(QFont("Segoe UI", 7, QFont.Weight.Bold))
                painter.drawText(
                    badge_rect.adjusted(1, 2, -1, -13),
                    Qt.AlignmentFlag.AlignCenter,
                    short_name,
                )
                painter.setFont(QFont("Segoe UI", 7))
                painter.drawText(
                    badge_rect.adjusted(1, 14, -1, -1),
                    Qt.AlignmentFlag.AlignCenter,
                    f"{clip.transition_out.duration:.1f}s",
                )
            else:
                painter.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
                painter.drawText(badge_rect, Qt.AlignmentFlag.AlignCenter, "+")

    def _draw_audio_track(self, painter: QPainter) -> None:
        if not self._project or not self._project.tracks.audio or self._music_duration <= 0:
            return
        ac = self._project.tracks.audio[0]
        asset = self._project.get_asset(ac.asset_id)
        name = Path(asset.path).name if asset else "Müzik"
        x1 = self._sec_to_x(0.0)
        aw = max(30.0, self._music_duration * self._px_per_sec)
        rect = QRectF(x1, AUD_TRACK_Y + 2, aw, AUD_TRACK_H - 4)

        a_path = QPainterPath()
        a_path.addRoundedRect(rect, 5.0, 5.0)
        painter.fillPath(a_path, QColor("#0c2e4e"))

        if self._audio_peaks:
            count = len(self._audio_peaks)
            step = rect.width() / max(1, count)
            mid_y = rect.center().y()
            max_h = (rect.height() - 10.0) * 0.45
            painter.setPen(QPen(QColor("#00e676"), max(1.0, step * 0.6)))
            for idx, peak in enumerate(self._audio_peaks):
                cx = rect.left() + (idx + 0.5) * step
                hh = max(1.5, peak * max_h)
                painter.drawLine(QPointF(cx, mid_y - hh), QPointF(cx, mid_y + hh))

        painter.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        painter.setPen(QColor("#f8fafc"))
        painter.drawText(
            rect.adjusted(8, 2, -8, 0),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop,
            f"🎵 {name} ({seconds_to_clock_text(self._music_duration)})",
        )

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if not self._project or event.button() != Qt.MouseButton.LeftButton:
            return
        pos = event.position()
        mx, my = pos.x(), pos.y()
        if mx < LEFT_HEADER_W:
            return

        clip_rects = self._clip_rects()
        # 1. Önce iki klip arasındaki [+] geçiş kutucuğuna tıklanıp tıklanmadığına bak
        for idx, _rect, badge_rect in clip_rects:
            if badge_rect is not None and badge_rect.contains(pos):
                self._selected_clip_idx = idx
                self.update()
                self.clip_selected.emit(idx)
                self.transition_badge_clicked.emit(idx)
                return

        # 2. Görsel katmandaki bir klibin 🔇/🔊 düğmesine, sağ kenarına (süre ayarı) veya gövdesine (seçim/sıralama) tıklandı mı?
        clips = self._project.tracks.visual
        for idx, rect, _badge in clip_rects:
            if rect.contains(pos):
                clip = clips[idx]
                asset = self._project.get_asset(clip.asset_id)
                is_video = asset is not None and asset.type == "video"
                if is_video and self._mute_badge_rect(rect, idx).contains(pos):
                    clip.muted = not getattr(clip, "muted", True)
                    self._selected_clip_idx = idx
                    self.update()
                    self.clip_selected.emit(idx)
                    self.project_modified.emit()
                    return

                self._selected_clip_idx = idx
                self.clip_selected.emit(idx)
                self._drag_clip_idx = idx
                self._drag_start_x = mx
                self._drag_orig_dur = clip.duration
                if abs(mx - rect.right()) <= 11.0:
                    self._drag_mode = "resize"
                else:
                    self._drag_mode = "reorder"
                self.update()
                return

        # 3. Cetvele veya boş alana tıklandıysa oynatma çizgisini (playhead) taşı
        self._drag_mode = "playhead"
        sec = self._x_to_sec(mx)
        self.set_playhead(sec)
        self.seek_requested.emit(sec)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if not self._project:
            return
        pos = event.position()
        mx = pos.x()

        if self._drag_mode is None:
            clips = self._project.tracks.visual
            for idx, rect, badge_rect in self._clip_rects():
                if badge_rect is not None and badge_rect.contains(pos):
                    self.setCursor(Qt.CursorShape.PointingHandCursor)
                    tr = clips[idx].transition_out if idx < len(clips) else None
                    if tr and tr.type != "none" and tr.duration > 0:
                        s_name = TRANSITION_SHORT_NAMES_TR.get(tr.type, tr.type)
                        self.setToolTip(f"Geçiş ({s_name} — {tr.duration:.1f} sn). Değiştirmek için tıklayın.")
                    else:
                        self.setToolTip("Geçiş Yok. Geçiş eklemek için tıklayın veya soldan sürükleyin.")
                    return
                if rect.contains(pos):
                    self.setToolTip("")
                    if abs(mx - rect.right()) <= 11.0:
                        self.setCursor(Qt.CursorShape.SizeHorCursor)
                    else:
                        self.setCursor(Qt.CursorShape.OpenHandCursor)
                    return
            self.setToolTip("")
            self.setCursor(Qt.CursorShape.ArrowCursor)
            return

        clips = self._project.tracks.visual
        if self._drag_mode == "resize" and 0 <= self._drag_clip_idx < len(clips):
            delta_sec = (mx - self._drag_start_x) / max(1.0, self._px_per_sec)
            new_dur = round(max(0.5, self._drag_orig_dur + delta_sec), 2)
            clips[self._drag_clip_idx].duration = new_dur
            self._recalc_canvas_width()
            self.update()
            self.project_modified.emit()
        elif self._drag_mode == "reorder" and 0 <= self._drag_clip_idx < len(clips):
            for target_idx, rect, _badge in self._clip_rects():
                if target_idx != self._drag_clip_idx and rect.left() <= mx <= rect.right():
                    clips[self._drag_clip_idx], clips[target_idx] = (
                        clips[target_idx],
                        clips[self._drag_clip_idx],
                    )
                    self._drag_clip_idx = target_idx
                    self._selected_clip_idx = target_idx
                    self.update()
                    self.clip_selected.emit(target_idx)
                    self.project_modified.emit()
                    break
        elif self._drag_mode == "playhead":
            sec = self._x_to_sec(mx)
            self.set_playhead(sec)
            self.seek_requested.emit(sec)

    def mouseReleaseEvent(self, _event: QMouseEvent) -> None:  # noqa: N802
        self._drag_mode = None
        self._drag_clip_idx = -1

    def _find_drop_clip_index(self, pos: QPointF) -> int:
        """Geçiş sürüklenip bırakıldığında hedef klibin (veya geçiş rozetinin) indeksini döndürür."""
        clip_rects = self._clip_rects()
        for idx, _rect, badge_rect in clip_rects:
            if badge_rect is not None and badge_rect.adjusted(-10, -10, 10, 10).contains(pos):
                return idx
        for idx, rect, _badge in clip_rects:
            if rect.contains(pos):
                if idx == len(clip_rects) - 1 and idx > 0:
                    return idx - 1
                return idx
        return 0 if clip_rects else -1

    def _find_media_drop_insert_index(self, pos: QPointF) -> int:
        """Soldaki Medyam havuzundan bırakılan öğenin zaman çizelgesinde ekleneceği konumu döndürür."""
        clip_rects = self._clip_rects()
        for idx, rect, _badge in clip_rects:
            if pos.x() < rect.center().x():
                return idx
        return len(clip_rects)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:  # noqa: N802
        mime = event.mimeData()
        if mime.hasFormat(TRANSITION_MIME_TYPE):
            event.acceptProposedAction()
            self._drop_hover_idx = self._find_drop_clip_index(event.position())
            self.update()
        elif mime.hasFormat(MEDIA_MIME_TYPE):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event: QDragMoveEvent) -> None:  # noqa: N802
        mime = event.mimeData()
        if mime.hasFormat(TRANSITION_MIME_TYPE):
            event.acceptProposedAction()
            new_idx = self._find_drop_clip_index(event.position())
            if new_idx != self._drop_hover_idx:
                self._drop_hover_idx = new_idx
                self.update()
        elif mime.hasFormat(MEDIA_MIME_TYPE):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragLeaveEvent(self, _event: QDragLeaveEvent) -> None:  # noqa: N802
        self._drop_hover_idx = -1
        self.update()

    def dropEvent(self, event: QDropEvent) -> None:  # noqa: N802
        mime = event.mimeData()
        if mime.hasFormat(TRANSITION_MIME_TYPE):
            raw = bytes(mime.data(TRANSITION_MIME_TYPE)).decode("utf-8", errors="ignore").strip()
            target_idx = self._find_drop_clip_index(event.position())
            self._drop_hover_idx = -1
            self.update()
            if target_idx >= 0 and raw:
                self._selected_clip_idx = target_idx
                self.clip_selected.emit(target_idx)
                self.transition_dropped.emit(target_idx, raw)
                event.acceptProposedAction()
            else:
                event.ignore()
            return
        if mime.hasFormat(MEDIA_MIME_TYPE):
            raw_key = bytes(mime.data(MEDIA_MIME_TYPE)).decode("utf-8", errors="ignore").strip()
            insert_idx = self._find_media_drop_insert_index(event.position())
            self._drop_hover_idx = -1
            self.update()
            if raw_key:
                self.media_dropped.emit(insert_idx, raw_key)
                event.acceptProposedAction()
            else:
                event.ignore()
            return
        event.ignore()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        if event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self.delete_selected_requested.emit()
            event.accept()
            return
        super().keyPressEvent(event)

    def wheelEvent(self, event: QWheelEvent) -> None:  # noqa: N802
        """Zaman çizelgesinde fare tekerleğini doğrudan yatay kaydırmaya yönlendirir (Shift bilmeyenler için)."""
        delta_x = event.angleDelta().x()
        delta_y = event.angleDelta().y()
        delta = delta_x if delta_x != 0 else delta_y
        if delta != 0:
            step = -int(delta / 2)
            # Parent zincirinde StudioTimelineWidget varsa pan_horizontal kullan
            parent_widget = self.parentWidget()
            while parent_widget is not None:
                if hasattr(parent_widget, "pan_horizontal"):
                    parent_widget.pan_horizontal(step)
                    event.accept()
                    return
                parent_widget = parent_widget.parentWidget()
        super().wheelEvent(event)


class StudioTimelineWidget(QWidget):
    """Yakınlaştırma araç çubuğu ve yatay kaydırılabilir 3 katmanlı görsel zaman çizelgesi."""

    clip_selected = Signal(int)
    transition_badge_clicked = Signal(int)
    transition_dropped = Signal(int, str)
    media_dropped = Signal(int, str)
    project_modified = Signal()
    seek_requested = Signal(float)
    delete_selected_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 2, 0, 2)
        root.setSpacing(3)

        toolbar = QHBoxLayout()
        hint_lbl = QLabel(S.STU_TL_HINT_DRAG, self)
        hint_lbl.setWordWrap(True)
        hint_lbl.setStyleSheet("color: #94a3b8; font-size: 11px;")
        toolbar.addWidget(hint_lbl, stretch=1)

        self.btn_pan_left = QPushButton(S.STU_TL_PAN_LEFT, self)
        self.btn_pan_right = QPushButton(S.STU_TL_PAN_RIGHT, self)
        self.btn_zoom_out = QPushButton(S.STU_TL_ZOOM_OUT, self)
        self.btn_zoom_in = QPushButton(S.STU_TL_ZOOM_IN, self)
        self.btn_zoom_fit = QPushButton(S.STU_TL_ZOOM_FIT, self)
        for tb_btn in (
            self.btn_pan_left,
            self.btn_pan_right,
            self.btn_zoom_out,
            self.btn_zoom_in,
            self.btn_zoom_fit,
        ):
            tb_btn.setStyleSheet("padding: 3px 8px; font-size: 11px;")
        toolbar.addWidget(self.btn_pan_left)
        toolbar.addWidget(self.btn_pan_right)
        toolbar.addWidget(self.btn_zoom_out)
        toolbar.addWidget(self.btn_zoom_in)
        toolbar.addWidget(self.btn_zoom_fit)
        root.addLayout(toolbar)

        self.scroll = QScrollArea(self)
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setMinimumHeight(TOTAL_CANVAS_H + 16)
        self.scroll.setStyleSheet(
            """
            QScrollBar:horizontal {
                background: #0f172a;
                height: 16px;
                margin: 0px 20px 0px 20px;
                border: 1px solid #334155;
                border-radius: 4px;
            }
            QScrollBar::handle:horizontal {
                background: #3b82f6;
                min-width: 32px;
                border-radius: 4px;
            }
            QScrollBar::handle:horizontal:hover {
                background: #60a5fa;
            }
            QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
                background: #1e293b;
                border: 1px solid #475569;
                width: 20px;
                border-radius: 4px;
            }
            QScrollBar::add-line:horizontal:hover, QScrollBar::sub-line:horizontal:hover {
                background: #334155;
            }
            """
        )

        self.canvas = _TimelineCanvas(self)
        self.scroll.setWidget(self.canvas)
        root.addWidget(self.scroll)

        self.canvas.clip_selected.connect(self.clip_selected.emit)
        self.canvas.transition_badge_clicked.connect(self.transition_badge_clicked.emit)
        self.canvas.transition_dropped.connect(self.transition_dropped.emit)
        self.canvas.media_dropped.connect(self.media_dropped.emit)
        self.canvas.project_modified.connect(self.project_modified.emit)
        self.canvas.seek_requested.connect(self.seek_requested.emit)
        self.canvas.delete_selected_requested.connect(self.delete_selected_requested.emit)

        self.btn_pan_left.clicked.connect(lambda: self.pan_horizontal(-240))
        self.btn_pan_right.clicked.connect(lambda: self.pan_horizontal(240))
        self.btn_zoom_in.clicked.connect(
            lambda: self.canvas.set_pixels_per_second(self.canvas.pixels_per_second() * 1.35)
        )
        self.btn_zoom_out.clicked.connect(
            lambda: self.canvas.set_pixels_per_second(self.canvas.pixels_per_second() / 1.35)
        )
        self.btn_zoom_fit.clicked.connect(self.fit_to_view)

    def pan_horizontal(self, delta_px: int) -> None:
        """Zaman çizelgesini düğmelerle sağa/sola kolayca kaydırır (kısayol bilmeyenler için)."""
        hbar = self.scroll.horizontalScrollBar()
        hbar.setValue(max(0, min(hbar.maximum(), hbar.value() + int(delta_px))))

    def sync_from_project(
        self,
        project: StudioProject,
        music_duration: float,
        selected_idx: int = -1,
    ) -> None:
        self.canvas.set_project_data(project, music_duration, selected_idx)

    def set_playhead(self, seconds: float) -> None:
        self.canvas.set_playhead(seconds)

    def fit_to_view(self) -> None:
        tot = max(10.0, self.canvas.total_timeline_duration())
        avail_w = max(400.0, float(self.scroll.viewport().width()) - LEFT_HEADER_W - 40.0)
        self.canvas.set_pixels_per_second(avail_w / tot)
