"""Çok Kanallı Stüdyo arayüz sayfası (STU-01..09, PRJ-01, ANA-02).

İki görünüm modunu aynı proje verisi üzerinde sunar:
- Görünüm 1 (Klasik Liste / Kolay Mod): 3 katmanı sekmeli tablolarla kolayca yönetir.
- Görünüm 2 (Clipchamp Tarzı Görsel Zaman Çizelgesi Modu): Solda Medyam ve Türkçe
  Geçişler paneli, sağ üstte video oynatıcı, altta 3 katmanlı sürükle-kırp zaman çizelgesi.
Ayrıca "Tam Videoyu Önizle (Baştan Sona)" ve "10 sn Hızlı Test" seçeneklerini birlikte sunar.
"""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
import time
from typing import Any

from PySide6.QtCore import QMimeData, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QDrag,
    QFont,
    QFontMetrics,
    QIcon,
    QKeyEvent,
    QKeySequence,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QShortcut,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSplitter,
    QStackedWidget,
    QStyle,
    QStyledItemDelegate,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from lirik_studio.core.app_config import AppConfig, ShortcutsConfig, load_app_config
from lirik_studio.core.app_state import AppState
from lirik_studio.core.errors import UserFacingError
from lirik_studio.core.ffmpeg_probe import probe_media
from lirik_studio.core.job_runner import BackgroundJob
from lirik_studio.core.paths import (
    EXPORTS_DIR,
    PROJECTS_DIR,
    create_temp_file_path,
    ensure_runtime_dirs,
)
from lirik_studio.core.thumbnail_extractor import get_or_create_video_thumbnail
from lirik_studio.modules.audio_cutter import SUPPORTED_INPUT_AUDIO_EXTS
from lirik_studio.modules.studio_export import (
    clear_studio_render_cache,
    export_studio_project,
    render_studio_preview,
)
from lirik_studio.modules.subtitles import SUPPORTED_SUBTITLE_EXTS
from lirik_studio.project.models import (
    IMAGE_EXTENSIONS,
    PRESET_PREFIX,
    PROCEDURAL_PRESETS,
    RESOLUTION_PRESETS,
    StudioProject,
    TransitionSpec,
    VIDEO_EXTENSIONS,
)
from lirik_studio.project.storage import load_project, save_project
from lirik_studio.ui import strings_tr as S
from lirik_studio.ui.widgets.media_player_widget import MediaPlayerWidget
from lirik_studio.ui.widgets.studio_timeline_widget import (
    MEDIA_MIME_TYPE,
    TRANSITION_MIME_TYPE,
    StudioTimelineWidget,
)
from lirik_studio.ui.widgets.subtitle_style_widget import SubtitleStyleWidget
from lirik_studio.ui.widgets.time_input_widget import DualTimeInputWidget, seconds_to_clock_text

TRANSITION_CHOICES_TR: tuple[tuple[str, str], ...] = (
    ("✨ Yumuşak Geçiş (Cross fade)", "fade"),
    ("🌑 Siyaha Karararak Geçiş", "fadeblack"),
    ("🌕 Beyaza Parlayarak Geçiş", "fadewhite"),
    ("💧 Erime / Çözülme (Dissolve)", "dissolve"),
    ("⬅ Sola Silme (Wipe Left)", "wipeleft"),
    ("➡ Sağa Silme (Wipe Right)", "wiperight"),
    ("⬆ Yukarı Silme (Wipe Up)", "wipeup"),
    ("⬇ Aşağı Silme (Wipe Down)", "wipedown"),
    ("⏪ Sola Kaydırma (Slide Left)", "slideleft"),
    ("⏩ Sağa Kaydırma (Slide Right)", "slideright"),
    ("⭕ Dairesel Açılma (Circle Open)", "circleopen"),
    ("⚫ Dairesel Kapanma (Circle Close)", "circleclose"),
    ("🔍 Yakınlaşarak Geçiş (Zoom In)", "zoomin"),
    ("🟦 Pikselleşme (Pixelize)", "pixelize"),
    ("🚫 Geçiş Yok", "none"),
)

TRANSITION_CODE_TO_TR: dict[str, str] = {code: label for label, code in TRANSITION_CHOICES_TR}


class _CompactListWidget(QListWidget):
    """Küçük ekranlarda pencereyi aşağı taşırmayan kompakt liste bileşeni."""

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(320, 120)

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return QSize(260, 75)


class _CompactScrollArea(QScrollArea):
    """Görünüm 2 sol sekmesinde Altyazı & Stil panelinin ana pencereyi itmesini önleyen kaydırma alanı."""

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(320, 140)

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return QSize(260, 80)


class _TransitionListWidget(_CompactListWidget):
    """Sol Geçişler listesinden zaman çizelgesine sürükle-bırak destekli liste bileşeni."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setDragEnabled(True)

    def startDrag(self, _supported_actions) -> None:  # noqa: N802
        item = self.currentItem()
        if item is None:
            return
        code = str(item.data(256) or "fade")
        drag = QDrag(self)
        mime = QMimeData()
        mime.setData(TRANSITION_MIME_TYPE, code.encode("utf-8"))
        drag.setMimeData(mime)
        drag.exec(Qt.DropAction.CopyAction)


_MEDIA_BADGE_COLORS: dict[str, tuple[str, str]] = {
    "image": ("#1e3a8a", "#93c5fd"),
    "video": ("#4c1d95", "#c4b5fd"),
    "preset": ("#581c87", "#e9d5ff"),
    "audio": ("#064e3b", "#6ee7b7"),
    "subtitle": ("#1e293b", "#7dd3fc"),
}


class _MediaCardDelegate(QStyledItemDelegate):
    """`📁 Medyam` havuzu için her öğeyi net kenarlıklı ve hizalı kart içine çizen delege."""

    def __init__(self, list_widget: QListWidget) -> None:
        super().__init__(list_widget)
        self._list = list_widget
        self.is_grid: bool = False
        self.show_thumbs: bool = True
        self.card_size: QSize = QSize(134, 108)

    def sizeHint(self, option, index) -> QSize:  # noqa: N802
        if self.is_grid:
            return self.card_size
        return QSize(max(180, option.rect.width()), 48 if self.show_thumbs else 36)

    def paint(self, painter: QPainter, option, index) -> None:  # noqa: N802
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        rect = QRectF(option.rect).adjusted(4.0, 4.0, -4.0, -4.0) if self.is_grid else QRectF(option.rect).adjusted(3.0, 2.0, -3.0, -2.0)
        is_sel = bool(option.state & QStyle.StateFlag.State_Selected)
        is_hover = bool(option.state & QStyle.StateFlag.State_MouseOver)

        bg_color = QColor("#1e3a8a") if is_sel else (QColor("#1e2d4a") if is_hover else QColor("#162136"))
        border_color = QColor("#93c5fd") if is_sel else (QColor("#60a5fa") if is_hover else QColor("#334155"))
        border_w = 2.0 if is_sel else (1.5 if is_hover else 1.1)

        card_path = QPainterPath()
        card_path.addRoundedRect(rect, 8.0, 8.0)
        painter.fillPath(card_path, bg_color)
        painter.setPen(QPen(border_color, border_w))
        painter.drawPath(card_path)

        m_type = str(index.data(Qt.ItemDataRole.UserRole + 1) or "image")
        raw_name = str(index.data(Qt.ItemDataRole.UserRole + 2) or index.data(Qt.ItemDataRole.DisplayRole) or "")
        badge_txt = str(index.data(Qt.ItemDataRole.UserRole + 3) or m_type)
        full_text = str(index.data(Qt.ItemDataRole.DisplayRole) or raw_name)
        icon: QIcon = index.data(Qt.ItemDataRole.DecorationRole)
        has_icon = isinstance(icon, QIcon) and not icon.isNull()

        pill_bg_hex, pill_fg_hex = _MEDIA_BADGE_COLORS.get(m_type, ("#1e293b", "#cbd5e1"))

        if self.is_grid:
            inner = rect.adjusted(6.0, 6.0, -6.0, -6.0)
            if self.show_thumbs and has_icon:
                thumb_h = max(44.0, inner.height() * 0.56)
                thumb_box = QRectF(inner.left(), inner.top(), inner.width(), thumb_h)
                t_path = QPainterPath()
                t_path.addRoundedRect(thumb_box, 5.0, 5.0)
                painter.fillPath(t_path, QColor("#0b1120"))
                painter.setPen(QPen(QColor("#26354d"), 1.0))
                painter.drawPath(t_path)

                pix = icon.pixmap(int(thumb_box.width() - 4), int(thumb_box.height() - 4))
                if not pix.isNull():
                    scaled = pix.scaled(
                        int(thumb_box.width() - 4),
                        int(thumb_box.height() - 4),
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                    px = thumb_box.left() + (thumb_box.width() - scaled.width()) / 2.0
                    py = thumb_box.top() + (thumb_box.height() - scaled.height()) / 2.0
                    painter.drawPixmap(int(px), int(py), scaled)

                text_box = QRectF(
                    inner.left(),
                    thumb_box.bottom() + 4.0,
                    inner.width(),
                    max(18.0, inner.bottom() - (thumb_box.bottom() + 4.0)),
                )
            else:
                # Ön izleme kapalıyken: üstte tür rozeti, ortada/altta tam ortalanmış dosya adı
                badge_font = QFont(option.font)
                badge_font.setPixelSize(10)
                badge_font.setBold(True)
                pill_h = 20.0
                pill_text_w = QFontMetrics(badge_font).horizontalAdvance(badge_txt) + 18
                pill_w = min(inner.width() - 4.0, max(72.0, float(pill_text_w)))
                pill_rect = QRectF(
                    inner.center().x() - pill_w / 2.0,
                    inner.top() + 3.0,
                    pill_w,
                    pill_h,
                )
                pill_path = QPainterPath()
                pill_path.addRoundedRect(pill_rect, 5.0, 5.0)
                painter.fillPath(pill_path, QColor(pill_bg_hex))
                painter.setFont(badge_font)
                painter.setPen(QColor(pill_fg_hex))
                painter.drawText(pill_rect, Qt.AlignmentFlag.AlignCenter, badge_txt)

                text_box = QRectF(
                    inner.left(),
                    pill_rect.bottom() + 6.0,
                    inner.width(),
                    max(20.0, inner.bottom() - (pill_rect.bottom() + 6.0)),
                )

            name_font = QFont(option.font)
            name_font.setPixelSize(11)
            name_font.setBold(is_sel)
            painter.setFont(name_font)
            painter.setPen(QColor("#ffffff") if is_sel else QColor("#f1f5f9"))
            painter.save()
            painter.setClipRect(text_box)
            painter.drawText(
                text_box,
                int(Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap | Qt.TextFlag.TextWrapAnywhere),
                raw_name,
            )
            painter.restore()
        else:
            inner = rect.adjusted(6.0, 3.0, -6.0, -3.0)
            text_left = inner.left() + 2.0
            if self.show_thumbs and has_icon:
                thumb_w = 56.0
                thumb_h = max(24.0, inner.height() - 2.0)
                thumb_box = QRectF(inner.left(), inner.center().y() - thumb_h / 2.0, thumb_w, thumb_h)
                t_path = QPainterPath()
                t_path.addRoundedRect(thumb_box, 4.0, 4.0)
                painter.fillPath(t_path, QColor("#0b1120"))
                pix = icon.pixmap(int(thumb_w - 2), int(thumb_h - 2))
                if not pix.isNull():
                    scaled = pix.scaled(
                        int(thumb_w - 2),
                        int(thumb_h - 2),
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                    px = thumb_box.left() + (thumb_box.width() - scaled.width()) / 2.0
                    py = thumb_box.top() + (thumb_box.height() - scaled.height()) / 2.0
                    painter.drawPixmap(int(px), int(py), scaled)
                text_left = thumb_box.right() + 8.0

            label_rect = QRectF(text_left, inner.top(), max(40.0, inner.right() - text_left), inner.height())
            row_font = QFont(option.font)
            row_font.setPixelSize(12)
            row_font.setBold(is_sel)
            painter.setFont(row_font)
            painter.setPen(QColor("#ffffff") if is_sel else QColor("#f1f5f9"))
            elided = QFontMetrics(row_font).elidedText(
                full_text, Qt.TextElideMode.ElideMiddle, int(label_rect.width())
            )
            painter.drawText(label_rect, int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft), elided)

        painter.restore()


class _MediaPoolListWidget(_CompactListWidget):
    """Medyam havuzundan zaman çizelgesine sürükle-bırak, çoklu seçim ve havuzdan silme destekli liste."""

    delete_pool_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setDragEnabled(True)
        self.setMouseTracking(True)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        if event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self.delete_pool_requested.emit()
            event.accept()
            return
        super().keyPressEvent(event)

    def contextMenuEvent(self, event) -> None:  # noqa: N802
        item = self.itemAt(event.pos())
        if item is None:
            return
        if not item.isSelected():
            self.setCurrentItem(item)
        menu = QMenu(self)
        act_add = menu.addAction(S.STU_TL_BTN_ADD_TO_TL)
        act_del = menu.addAction(S.STU_TL_BTN_DELETE_FROM_POOL)
        chosen = menu.exec(event.globalPos())
        if chosen == act_add:
            self.itemDoubleClicked.emit(item)
        elif chosen == act_del:
            self.delete_pool_requested.emit()

    def startDrag(self, _supported_actions) -> None:  # noqa: N802
        item = self.currentItem()
        if item is None:
            return
        media_key = str(item.data(Qt.ItemDataRole.UserRole) or "")
        if not media_key:
            return
        drag = QDrag(self)
        mime = QMimeData()
        mime.setData(MEDIA_MIME_TYPE, media_key.encode("utf-8"))
        drag.setMimeData(mime)
        drag.exec(Qt.DropAction.CopyAction)


class StudioPage(QWidget):
    """Çift görünümlü (1. Klasik Liste ⇄ 2. Görsel Zaman Çizelgesi) stüdyo sayfası."""

    def __init__(self, app_state: AppState, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._app_state = app_state
        self.project = StudioProject(name=S.STU_DEFAULT_PROJECT_NAME)
        self._current_project_path: Path | None = None
        self._music_total_duration: float = 0.0
        self._active_job: BackgroundJob | None = None
        self._is_preview_job: bool = False
        self._last_preview_duration: float = 10.0
        self._last_exported_video: Path | None = None
        self._scene_dirty: bool = True
        self._syncing_selection: bool = False
        self._syncing_trans_dur: bool = False
        self._pending_seek_sec: float | None = None
        self._pending_auto_play: bool = False
        self._pending_preview_restart: bool = False
        self._job_start_ts: float = 0.0
        self._current_job_pct: int = 0
        self._shortcuts: dict[str, QShortcut] = {}
        self._media_pool: list[dict[str, Any]] = []
        self._media_order_seq: int = 0
        self._thumb_icon_cache: dict[str, QIcon] = {}

        self._auto_preview_timer = QTimer(self)
        self._auto_preview_timer.setSingleShot(True)
        self._auto_preview_timer.setInterval(750)
        self._auto_preview_timer.timeout.connect(self._on_auto_preview_timer)

        self._job_tick_timer = QTimer(self)
        self._job_tick_timer.setInterval(1000)
        self._job_tick_timer.timeout.connect(self._on_job_tick)

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 4, 14, 6)
        root.setSpacing(4)

        # Başlık ve Görünüm Değiştirme Satırı
        header_row = QHBoxLayout()
        title_lbl = QLabel(S.STU_PAGE_TITLE, self)
        title_lbl.setStyleSheet("font-size: 18px; font-weight: bold; color: #f8fafc;")
        header_row.addWidget(title_lbl)
        header_row.addStretch(1)

        self.btn_toggle_view_mode = QPushButton(S.STU_BTN_SWITCH_TO_CLASSIC, self)
        self.btn_toggle_view_mode.setStyleSheet(
            "background-color: #7c3aed; color: #ffffff; font-weight: bold; "
            "font-size: 12px; padding: 5px 12px; border-radius: 7px;"
        )
        self.btn_toggle_view_mode.clicked.connect(self.toggle_view_mode)
        header_row.addWidget(self.btn_toggle_view_mode)
        root.addLayout(header_row)

        # Üst proje ayarları çubuğu (Proje Adı, Çözünürlük, Arka Plan, Kaydet/Aç/Sıfırla)
        root.addLayout(self._build_project_bar())

        # Üst kısım: Sol panel (Görünüm 2'de görünür, yana doğru genişletilebilir) + Sağda Video Oynatıcı
        self.top_splitter = QSplitter(self)
        self._left_clipchamp_panel = self._build_clipchamp_left_panel()
        self.top_splitter.addWidget(self._left_clipchamp_panel)

        self._player = MediaPlayerWidget(show_video=True, parent=self)
        self._player.set_before_play_hook(self._on_player_before_play)
        self.top_splitter.addWidget(self._player)
        self.top_splitter.setStretchFactor(0, 0)
        self.top_splitter.setStretchFactor(1, 1)
        root.addWidget(self.top_splitter, stretch=1)

        # Alt kısım: Görünüm 1 (Klasik 3 Sekmeli Liste) ve Görünüm 2 (Görsel Zaman Çizelgesi — Varsayılan)
        self.view_stack = QStackedWidget(self)
        self._classic_tabs = QTabWidget(self)
        self._classic_tabs.addTab(self._build_visual_tab(), S.STU_TAB_VISUAL)
        self._classic_tabs.addTab(self._build_audio_tab(), S.STU_TAB_AUDIO)
        self._subtitle_v1_host = QWidget(self)
        self._subtitle_v1_layout = QVBoxLayout(self._subtitle_v1_host)
        self._subtitle_v1_layout.setContentsMargins(4, 4, 4, 4)
        self._classic_tabs.addTab(self._subtitle_v1_host, S.STU_TAB_SUBTITLE)

        # Ortak Altyazı & Stil widget'ını oluştur (Görünüm 1 ve Görünüm 2 arasında paylaşılır)
        self._subtitle_scroll = _CompactScrollArea(self)
        self._subtitle_scroll.setWidgetResizable(True)
        self._subtitle_scroll.setWidget(self._build_subtitle_tab())

        self.timeline_widget = StudioTimelineWidget(self)
        self.view_stack.addWidget(self._classic_tabs)
        self.view_stack.addWidget(self.timeline_widget)
        self.view_stack.setMaximumHeight(200)
        root.addWidget(self.view_stack)

        # Tek ve Birleşik Alt İşlem Çubuğu (Önizleme Kalitesi + Net Kalite Notu + İndir)
        act_row = QHBoxLayout()
        act_row.setSpacing(6)
        self._btn_preview_full = QPushButton(S.STU_BTN_PREVIEW_FULL, self)
        self._btn_preview_full.setStyleSheet(
            "background-color: #0284c7; color: #ffffff; font-weight: bold; padding: 6px 12px;"
        )
        self.combo_preview_quality = QComboBox(self)
        self.combo_preview_quality.addItem(S.STU_PREV_QUAL_360, 360)
        self.combo_preview_quality.addItem(S.STU_PREV_QUAL_480, 480)
        self.combo_preview_quality.addItem(S.STU_PREV_QUAL_720, 720)
        self.combo_preview_quality.setToolTip(S.STU_PREV_QUALITY_HINT)
        self.combo_preview_quality.setStyleSheet("padding: 4px 6px; font-size: 12px;")
        self.combo_preview_quality.currentIndexChanged.connect(
            lambda _idx: self._schedule_auto_preview(immediate=False)
            if (self._has_any_scene_content() and self.chk_auto_preview.isChecked())
            else None
        )
        self.chk_auto_preview = QCheckBox(S.STU_CHK_AUTO_PREVIEW, self)
        self.chk_auto_preview.setChecked(True)
        self._btn_export = QPushButton(S.STU_BTN_EXPORT_VIDEO_FMT.format(res="1080p"), self)
        self._btn_export.setStyleSheet(
            "background-color: #16a34a; color: #ffffff; font-weight: bold; padding: 6px 14px;"
        )
        self._btn_cancel = QPushButton(S.BTN_CANCEL, self)
        self._btn_cancel.setEnabled(False)
        lbl_prev_hint = QLabel("ℹ İndirmede tam çözünürlük", self)
        lbl_prev_hint.setToolTip(S.STU_PREV_QUALITY_HINT)
        lbl_prev_hint.setStyleSheet("color: #94a3b8; font-size: 11px;")

        act_row.addWidget(self._btn_preview_full)
        act_row.addWidget(self.combo_preview_quality)
        act_row.addWidget(self.chk_auto_preview)
        act_row.addSpacing(4)
        act_row.addWidget(self._btn_export)
        act_row.addWidget(self._btn_cancel)
        act_row.addWidget(lbl_prev_hint)
        act_row.addStretch(1)
        root.addLayout(act_row)

        self._progress = QProgressBar(self)
        self._progress.setRange(0, 100)
        self._progress.setValue(0)
        self._progress.setMinimumHeight(18)
        self._progress.setMaximumHeight(20)
        self._progress.setFormat("%p%")
        root.addWidget(self._progress)

        self._lbl_status = QLabel(S.STATUS_READY, self)
        self._lbl_status.setStyleSheet("color: #38bdf8; font-size: 13px; font-weight: bold;")
        root.addWidget(self._lbl_status)

        self._btn_preview_full.clicked.connect(self._on_full_preview_clicked)
        self._btn_export.clicked.connect(self._on_export_clicked)
        self._btn_cancel.clicked.connect(self._on_cancel_clicked)

        # Zaman çizelgesi sinyalleri
        self.timeline_widget.clip_selected.connect(self._on_timeline_clip_selected)
        self.timeline_widget.transition_badge_clicked.connect(self._on_timeline_transition_badge_clicked)
        self.timeline_widget.transition_dropped.connect(self._on_timeline_transition_dropped)
        self.timeline_widget.media_dropped.connect(self._on_timeline_media_dropped)
        self.timeline_widget.project_modified.connect(self._on_timeline_project_modified)
        self.timeline_widget.seek_requested.connect(self._player.seek_to_seconds)
        self.timeline_widget.delete_selected_requested.connect(self._remove_selected_visual)
        self._player.position_seconds_changed.connect(self.timeline_widget.set_playhead)

        # Diğer modüllerden gelen "Stüdyoya Gönder" kısayol sinyallerini dinle (ANA-02)
        self._app_state.audio_ready_for_studio.connect(self.add_audio_from_shortcut)
        self._app_state.video_ready_for_studio.connect(self.add_visual_from_shortcut)
        self._app_state.subtitle_ready_for_studio.connect(self.add_subtitle_from_shortcut)

        self._init_shortcuts()
        self.set_view_mode(1)  # Varsayılan: Görünüm 2 (Clipchamp Görsel Zaman Çizelgesi)
        self._refresh_all_views()

    def toggle_view_mode(self) -> None:
        """Görünüm 1 (Klasik Liste) ile Görünüm 2 (Clipchamp Görsel Zaman Çizelgesi) arasında geçiş yapar."""
        if self.view_stack.currentIndex() == 0:
            self.set_view_mode(1)
        else:
            self.set_view_mode(0)

    def set_view_mode(self, mode_index: int) -> None:
        """Görünüm 1 ve Görünüm 2 arasında projeyi sıfırlamadan sorunsuz geçiş yapar."""
        is_timeline = mode_index == 1
        self.view_stack.setCurrentIndex(1 if is_timeline else 0)
        self._left_clipchamp_panel.setVisible(is_timeline)
        self.view_stack.setMaximumHeight(200 if is_timeline else 16777215)
        if is_timeline:
            if self._subtitle_scroll.parent() is not self._subtitle_v2_host:
                self._subtitle_v2_layout.addWidget(self._subtitle_scroll)
            self.btn_toggle_view_mode.setText(S.STU_BTN_SWITCH_TO_CLASSIC)
            self.timeline_widget.sync_from_project(
                self.project, self._music_total_duration, self.visual_table.currentRow()
            )
        else:
            if self._subtitle_scroll.parent() is not self._subtitle_v1_host:
                self._subtitle_v1_layout.addWidget(self._subtitle_scroll)
            self.btn_toggle_view_mode.setText(S.STU_BTN_SWITCH_TO_TIMELINE)

    def _has_any_scene_content(self) -> bool:
        return bool(
            self.project.tracks.visual or self.project.tracks.audio or self.project.tracks.subtitle
        )

    def on_page_leave(self) -> bool:
        """Kullanıcı Ana Ekrana dönerken oynatıcıyı ve önizleme işlemlerini durdurur."""
        self._auto_preview_timer.stop()
        self._job_tick_timer.stop()
        self._player.stop()
        if self._active_job is not None:
            if self._is_preview_job:
                self._pending_preview_restart = False
                self._active_job.request_cancel()
                return True
            box = QMessageBox(self)
            box.setIcon(QMessageBox.Icon.Question)
            box.setWindowTitle(S.DLG_WARN_TITLE)
            box.setText(S.STU_CONFIRM_LEAVE_EXPORT_MSG)
            btn_yes = box.addButton(S.SC_BTN_YES, QMessageBox.ButtonRole.YesRole)
            btn_no = box.addButton(S.SC_BTN_NO, QMessageBox.ButtonRole.NoRole)
            box.setDefaultButton(btn_no)
            box.exec()
            if box.clickedButton() == btn_yes:
                self._pending_preview_restart = False
                self._active_job.request_cancel()
                return True
            return False
        return True

    def _init_shortcuts(self) -> None:
        """Ayarlanabilir klavye kısayollarını oluşturur ve `app_config.json`'dan yükler."""
        actions = {
            "play_pause": self._player.toggle_play_pause,
            "fullscreen": self._player.toggle_fullscreen,
            "delete_item": self._remove_selected_visual,
            "move_up": self._move_visual_up,
            "move_down": self._move_visual_down,
            "mute_clip": self.toggle_selected_visual_mute,
            "save_project": self._on_save_project_dialog,
            "preview_scene": self._on_full_preview_clicked,
            "export_video": self._on_export_clicked,
            "switch_view": self.toggle_view_mode,
        }
        for key_name, callback in actions.items():
            sc = QShortcut(self)
            sc.activated.connect(callback)
            self._shortcuts[key_name] = sc
        self.reload_shortcuts()

    def reload_shortcuts(self, config: AppConfig | None = None) -> None:
        """`config/app_config.json` içindeki güncel kısayol tuşlarını etkinleştirir."""
        try:
            cfg = config or load_app_config()
            sc_cfg = cfg.shortcuts
        except Exception:  # noqa: BLE001
            sc_cfg = ShortcutsConfig()

        for key_name, sc in self._shortcuts.items():
            seq_str = getattr(sc_cfg, key_name, "")
            sc.setKey(QKeySequence(seq_str))

    def _on_player_before_play(self) -> bool:
        """Oynat düğmesine basıldığında işlem durumunu bozmadan akıllı önizleme kararını verir."""
        if self._active_job is not None:
            if not self._is_preview_job:
                # Arka planda dışa aktarma sürerken mevcut yüklü önizleme varsa sıfırlamadan çalmasına izin ver
                if getattr(self._player, "_duration_ms", 0) > 0:
                    return False
                QMessageBox.information(
                    self,
                    S.DLG_INFO_TITLE,
                    S.STU_BUSY_WAIT_WARN.format(job_name="Dışa Aktarma", pct=self._current_job_pct),
                )
                return True
            # Ön izleme zaten üretiliyorsa %0'dan baştan başlatma; bitince otomatik oynat
            self._pending_auto_play = True
            return True

        if self._scene_dirty and self._has_any_scene_content():
            self._pending_auto_play = True
            self._on_full_preview_clicked()
            return True
        return False

    def _schedule_auto_preview(
        self,
        seek_sec: float | None = None,
        auto_play: bool = False,
        immediate: bool = False,
    ) -> None:
        """Sahne değişikliğinden hemen sonra canlı önizlemeyi günceller."""
        if seek_sec is not None:
            self._pending_seek_sec = max(0.0, float(seek_sec))
        elif self._pending_seek_sec is None:
            self._pending_seek_sec = self._player.current_seconds()
        if auto_play:
            self._pending_auto_play = True

        if not (self.chk_auto_preview.isChecked() and self.isVisible() and self._has_any_scene_content()):
            return
        if immediate:
            self._auto_preview_timer.stop()
            self._on_auto_preview_timer()
        else:
            self._auto_preview_timer.start()

    def _on_auto_preview_timer(self) -> None:
        if not self._scene_dirty or not self._has_any_scene_content():
            return
        if self._active_job is not None:
            if self._is_preview_job:
                self._pending_preview_restart = True
                self._active_job.request_cancel()
            return
        preview_out = create_temp_file_path(suffix=".mp4", prefix="studio_live_prev_")
        self.start_preview_job(preview_out, max_seconds=None, auto_play=self._pending_auto_play)

    def _clip_boundary_seek_time(self, clip_idx: int) -> float:
        """Verilen klibin sonundaki geçiş noktasına ~1.2 sn öncesinden bakılacak saniyeyi hesaplar."""
        clips = self.project.tracks.visual
        if not (0 <= clip_idx < len(clips)):
            return 0.0
        elapsed = 0.0
        for i in range(clip_idx + 1):
            elapsed += max(0.5, clips[i].duration)
            if i < clip_idx and clips[i].transition_out and clips[i].transition_out.type != "none":
                eff_t = min(clips[i].transition_out.duration, clips[i].duration * 0.45, clips[i + 1].duration * 0.45)
                elapsed -= eff_t
        return max(0.0, elapsed - 1.4)

    def _build_clipchamp_left_panel(self) -> QTabWidget:
        panel = QTabWidget(self)
        panel.setMinimumWidth(340)
        panel.setMaximumWidth(780)

        # Sekme 1: Medyam (Kalıcı Medya Havuzu + Ön İzleme + Izgara/Liste + Filtre/Sırala + Hareketli Sahne)
        media_tab = QWidget(panel)
        m_layout = QVBoxLayout(media_tab)
        m_layout.setContentsMargins(6, 5, 6, 5)
        m_layout.setSpacing(4)

        top_add_row = QHBoxLayout()
        top_add_row.setSpacing(4)
        btn_import_all = QPushButton(S.STU_TL_BTN_IMPORT_ALL, media_tab)
        btn_import_all.setStyleSheet(
            "background-color: #7c3aed; color: #ffffff; font-weight: bold; padding: 5px 8px; font-size: 12px;"
        )
        btn_import_all.clicked.connect(self._on_import_any_media_dialog)

        self.btn_add_preset_bg = QPushButton(S.STU_TL_BTN_PRESET_BG, media_tab)
        self.btn_add_preset_bg.setStyleSheet(
            "background-color: #312e81; color: #ffffff; font-weight: bold; padding: 5px 8px; font-size: 12px;"
        )
        preset_menu = QMenu(self.btn_add_preset_bg)
        for p_key, p_info in PROCEDURAL_PRESETS.items():
            act = preset_menu.addAction(p_info["title"])
            act.triggered.connect(lambda _=False, k=p_key: self.add_preset_scene(k))
        self.btn_add_preset_bg.setMenu(preset_menu)

        top_add_row.addWidget(btn_import_all, stretch=1)
        top_add_row.addWidget(self.btn_add_preset_bg, stretch=1)
        m_layout.addLayout(top_add_row)

        view_ctrl_row = QHBoxLayout()
        view_ctrl_row.setSpacing(4)
        self.combo_media_filter = QComboBox(media_tab)
        self.combo_media_filter.addItem(S.STU_TL_FILTER_ALL, "all")
        self.combo_media_filter.addItem(S.STU_TL_FILTER_IMAGES, "image")
        self.combo_media_filter.addItem(S.STU_TL_FILTER_VIDEOS, "video")
        self.combo_media_filter.addItem(S.STU_TL_FILTER_PRESETS, "preset")
        self.combo_media_filter.addItem(S.STU_TL_FILTER_AUDIO_SUB, "audio_sub")
        self.combo_media_filter.setStyleSheet("padding: 3px 5px; font-size: 11px;")
        self.combo_media_filter.currentIndexChanged.connect(self._refresh_media_pool_widget)

        self.combo_media_sort = QComboBox(media_tab)
        self.combo_media_sort.addItem(S.STU_TL_SORT_NEWEST, "newest")
        self.combo_media_sort.addItem(S.STU_TL_SORT_OLDEST, "oldest")
        self.combo_media_sort.addItem(S.STU_TL_SORT_AZ, "az")
        self.combo_media_sort.addItem(S.STU_TL_SORT_ZA, "za")
        self.combo_media_sort.setStyleSheet("padding: 3px 5px; font-size: 11px;")
        self.combo_media_sort.currentIndexChanged.connect(self._refresh_media_pool_widget)

        self.btn_toggle_thumbs = QPushButton(S.STU_TL_CHK_THUMBS, media_tab)
        self.btn_toggle_thumbs.setCheckable(True)
        self.btn_toggle_thumbs.setChecked(True)
        self.btn_toggle_thumbs.setStyleSheet("padding: 3px 6px; font-size: 11px;")
        self.btn_toggle_thumbs.toggled.connect(lambda _v: self._refresh_media_pool_widget())

        self.btn_toggle_grid = QPushButton(S.STU_TL_CHK_GRID, media_tab)
        self.btn_toggle_grid.setCheckable(True)
        self.btn_toggle_grid.setChecked(False)
        self.btn_toggle_grid.setStyleSheet("padding: 3px 6px; font-size: 11px;")
        self.btn_toggle_grid.toggled.connect(self._on_media_grid_toggled)

        view_ctrl_row.addWidget(self.combo_media_filter, stretch=1)
        view_ctrl_row.addWidget(self.combo_media_sort, stretch=1)
        view_ctrl_row.addWidget(self.btn_toggle_thumbs)
        view_ctrl_row.addWidget(self.btn_toggle_grid)
        m_layout.addLayout(view_ctrl_row)

        self._tl_media_list = _MediaPoolListWidget(media_tab)
        self._tl_media_list.setMinimumHeight(85)
        self._tl_media_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._tl_media_list.setIconSize(QSize(72, 42))
        self._tl_media_list.setStyleSheet(
            "QListWidget { background-color: #0b1220; border: 1px solid #1e293b; border-radius: 6px; padding: 4px; }"
        )
        self._media_card_delegate = _MediaCardDelegate(self._tl_media_list)
        self._tl_media_list.setItemDelegate(self._media_card_delegate)
        self._tl_media_list.itemDoubleClicked.connect(self._on_media_pool_double_clicked)
        self._tl_media_list.delete_pool_requested.connect(self.delete_selected_pool_items)
        m_layout.addWidget(self._tl_media_list, stretch=1)

        order_row = QHBoxLayout()
        order_row.setSpacing(4)
        self.btn_tl_add_to_tl = QPushButton(S.STU_TL_BTN_ADD_TO_TL, media_tab)
        self.btn_tl_add_to_tl.setStyleSheet("padding: 4px 6px; font-size: 11px;")
        self.btn_tl_add_to_tl.clicked.connect(self._on_add_selected_pool_to_timeline)
        self.btn_tl_up = QPushButton(S.BTN_MOVE_UP, media_tab)
        self.btn_tl_up.setStyleSheet("padding: 4px 6px; font-size: 11px;")
        self.btn_tl_up.clicked.connect(self._move_visual_up)
        self.btn_tl_down = QPushButton(S.BTN_MOVE_DOWN, media_tab)
        self.btn_tl_down.setStyleSheet("padding: 4px 6px; font-size: 11px;")
        self.btn_tl_down.clicked.connect(self._move_visual_down)
        self.btn_tl_mute = QPushButton(S.STU_BTN_TOGGLE_MUTE, media_tab)
        self.btn_tl_mute.setStyleSheet("padding: 4px 6px; font-size: 11px;")
        self.btn_tl_mute.clicked.connect(self.toggle_selected_visual_mute)
        order_row.addWidget(self.btn_tl_add_to_tl)
        order_row.addWidget(self.btn_tl_up)
        order_row.addWidget(self.btn_tl_down)
        order_row.addWidget(self.btn_tl_mute)
        m_layout.addLayout(order_row)

        m_btns = QHBoxLayout()
        m_btns.setSpacing(4)
        btn_fit = QPushButton(S.STU_BTN_FIT_TO_AUDIO, media_tab)
        btn_fit.setStyleSheet("padding: 4px 6px; font-size: 11px;")
        btn_fit.clicked.connect(self.fit_visual_durations_to_audio)
        btn_del = QPushButton(S.STU_TL_BTN_REMOVE_FROM_TL, media_tab)
        btn_del.setStyleSheet("padding: 4px 6px; font-size: 11px;")
        btn_del.clicked.connect(self._remove_selected_visual)
        self.btn_tl_delete_pool = QPushButton(S.STU_TL_BTN_DELETE_FROM_POOL, media_tab)
        self.btn_tl_delete_pool.setStyleSheet("padding: 4px 6px; font-size: 11px; color: #fca5a5;")
        self.btn_tl_delete_pool.setToolTip(
            "Seçili medya(lar)ı Medyam havuzundan ve zaman çizelgesinden tamamen kaldırır (Ctrl/Shift ile çoklu seçim)"
        )
        self.btn_tl_delete_pool.clicked.connect(self.delete_selected_pool_items)
        m_btns.addWidget(btn_fit)
        m_btns.addWidget(btn_del)
        m_btns.addWidget(self.btn_tl_delete_pool)
        m_layout.addLayout(m_btns)
        panel.addTab(media_tab, S.STU_TL_TAB_MEDIA)

        # Sekme 2: Geçişler (Sürükle-bırak + Geçiş Süresi Ayarı + Hızlı Önizleme)
        tr_tab = QWidget(panel)
        t_layout = QVBoxLayout(tr_tab)
        t_layout.setContentsMargins(6, 5, 6, 5)
        t_layout.setSpacing(4)
        self._tl_transitions_list = _TransitionListWidget(tr_tab)
        self._tl_transitions_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        for label_tr, code in TRANSITION_CHOICES_TR:
            item = QListWidgetItem(label_tr)
            item.setData(256, code)
            self._tl_transitions_list.addItem(item)
        self._tl_transitions_list.setCurrentRow(0)
        self._tl_transitions_list.itemClicked.connect(self._on_tl_transition_card_clicked)
        t_layout.addWidget(self._tl_transitions_list, stretch=1)

        dur_row = QHBoxLayout()
        dur_row.setSpacing(3)
        lbl_td = QLabel(S.STU_LBL_TRANS_DUR_SHORT, tr_tab)
        lbl_td.setStyleSheet("font-size: 12px;")
        dur_row.addWidget(lbl_td)
        self.spin_tl_trans_dur = QDoubleSpinBox(tr_tab)
        self.spin_tl_trans_dur.setRange(0.0, 5.0)
        self.spin_tl_trans_dur.setSingleStep(0.5)
        self.spin_tl_trans_dur.setValue(1.0)
        self.spin_tl_trans_dur.setSuffix(S.TIME_SUFFIX_SECONDS)
        self.spin_tl_trans_dur.valueChanged.connect(self._on_tl_trans_dur_changed)
        dur_row.addWidget(self.spin_tl_trans_dur)
        for preset_sec in (0.5, 1.0, 2.0, 3.0, 5.0):
            p_btn = QPushButton(f"{preset_sec:g}s", tr_tab)
            p_btn.setMaximumWidth(32)
            p_btn.setStyleSheet("padding: 2px 3px; font-size: 11px;")
            p_btn.clicked.connect(lambda _=False, s=preset_sec: self._apply_tl_trans_duration_preset(s))
            dur_row.addWidget(p_btn)
        t_layout.addLayout(dur_row)

        tr_btns = QHBoxLayout()
        tr_btns.setSpacing(4)
        btn_tr_one = QPushButton(S.STU_BTN_APPLY_CLIP, tr_tab)
        btn_tr_one.setStyleSheet("padding: 4px 6px; font-size: 12px;")
        btn_tr_one.clicked.connect(self._on_tl_apply_transition_selected)
        btn_tr_all = QPushButton(S.STU_BTN_APPLY_TRANS_ALL, tr_tab)
        btn_tr_all.setStyleSheet("padding: 4px 6px; font-size: 12px;")
        btn_tr_all.clicked.connect(self._on_tl_apply_transition_all)
        tr_btns.addWidget(btn_tr_one)
        tr_btns.addWidget(btn_tr_all)
        t_layout.addLayout(tr_btns)
        panel.addTab(tr_tab, S.STU_TL_TAB_TRANSITIONS)

        # Sekme 3: Altyazı & Stil (Görünüm 2 içinden canlı font/renk/kutu/konum düzenleme)
        self._subtitle_v2_host = QWidget(panel)
        self._subtitle_v2_layout = QVBoxLayout(self._subtitle_v2_host)
        self._subtitle_v2_layout.setContentsMargins(2, 2, 2, 2)
        panel.addTab(self._subtitle_v2_host, S.STU_TL_TAB_SUBTITLES)
        return panel

    def _build_project_bar(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.addWidget(QLabel(S.STU_LBL_PROJECT_NAME, self))
        self.edit_proj_name = QLineEdit(S.STU_DEFAULT_PROJECT_NAME, self)
        self.edit_proj_name.setMaximumWidth(175)
        self.edit_proj_name.textChanged.connect(self._on_proj_name_changed)
        row.addWidget(self.edit_proj_name)

        row.addSpacing(6)
        row.addWidget(QLabel(S.STU_LBL_RESOLUTION, self))
        self.combo_res = QComboBox(self)
        self.combo_res.addItems(["1080p", "720p", "4K"])
        self.combo_res.currentTextChanged.connect(self._on_resolution_changed)
        row.addWidget(self.combo_res)

        row.addWidget(QLabel(S.STU_LBL_FILL_MODE, self))
        self.combo_fill_mode = QComboBox(self)
        self.combo_fill_mode.addItem(S.STU_FILL_CONTAIN, "contain")
        self.combo_fill_mode.addItem(S.STU_FILL_COVER, "cover")
        self.combo_fill_mode.currentIndexChanged.connect(self._on_fill_mode_changed)
        row.addWidget(self.combo_fill_mode)

        self.btn_bg_color = QPushButton(f"{S.STU_BTN_BG_COLOR} (#000000)", self)
        self.btn_bg_color.clicked.connect(self._on_pick_bg_color)
        row.addWidget(self.btn_bg_color)

        row.addStretch(1)
        self.btn_save_proj = QPushButton(S.STU_BTN_SAVE_PROJ, self)
        self.btn_open_proj = QPushButton(S.STU_BTN_OPEN_PROJ, self)
        self.btn_reset_proj = QPushButton(S.STU_BTN_RESET_PROJ, self)
        self.btn_reset_proj.setStyleSheet("color: #fca5a5;")
        self.btn_save_proj.clicked.connect(self._on_save_project_dialog)
        self.btn_open_proj.clicked.connect(self._on_open_project_dialog)
        self.btn_reset_proj.clicked.connect(lambda: self.reset_project_with_confirmation())
        row.addWidget(self.btn_save_proj)
        row.addWidget(self.btn_open_proj)
        row.addWidget(self.btn_reset_proj)
        return row

    def _build_visual_tab(self) -> QWidget:
        tab = QWidget(self)
        layout = QVBoxLayout(tab)

        top = QHBoxLayout()
        btn_add = QPushButton(S.STU_BTN_ADD_VISUALS, tab)
        btn_add.setStyleSheet("background-color: #2563eb; color: #ffffff; font-weight: bold;")
        btn_up = QPushButton(S.BTN_MOVE_UP, tab)
        btn_down = QPushButton(S.BTN_MOVE_DOWN, tab)
        btn_mute = QPushButton(S.STU_BTN_TOGGLE_MUTE, tab)
        btn_del = QPushButton(S.BTN_REMOVE_SELECTED, tab)
        btn_fit = QPushButton(S.STU_BTN_FIT_TO_AUDIO, tab)

        top.addWidget(btn_add)
        top.addWidget(btn_up)
        top.addWidget(btn_down)
        top.addWidget(btn_mute)
        top.addWidget(btn_del)
        top.addWidget(btn_fit)
        top.addStretch(1)
        layout.addLayout(top)

        self.visual_table = QTableWidget(0, 7, tab)
        self.visual_table.setHorizontalHeaderLabels(
            [
                S.STU_COL_TYPE,
                S.STU_COL_NAME,
                S.STU_COL_DURATION,
                S.STU_COL_TRIM,
                S.STU_COL_ZOOM,
                S.STU_COL_AUDIO,
                S.STU_COL_TRANS,
            ]
        )
        self.visual_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.visual_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.visual_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.visual_table.setMinimumHeight(115)
        vh = self.visual_table.horizontalHeader()
        vh.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        vh.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        for col_i in (2, 3, 4, 5, 6):
            vh.setSectionResizeMode(col_i, QHeaderView.ResizeMode.ResizeToContents)
        layout.addWidget(self.visual_table)

        edit_row1 = QHBoxLayout()
        edit_row1.addWidget(QLabel(S.STU_LBL_CLIP_DUR, tab))
        self.spin_clip_dur = DualTimeInputWidget(tab)
        self.spin_clip_dur.setRange(0.5, 3600.0)
        self.spin_clip_dur.setValue(5.0)
        edit_row1.addWidget(self.spin_clip_dur)

        edit_row1.addSpacing(10)
        edit_row1.addWidget(QLabel(S.STU_LBL_CLIP_TRIM, tab))
        self.spin_clip_trim = QDoubleSpinBox(tab)
        self.spin_clip_trim.setRange(0.0, 3600.0)
        self.spin_clip_trim.setSuffix(S.TIME_SUFFIX_SECONDS)
        self.spin_clip_trim.setKeyboardTracking(False)
        edit_row1.addWidget(self.spin_clip_trim)

        edit_row1.addSpacing(10)
        self.chk_clip_zoom = QCheckBox(S.STU_CHK_CLIP_ZOOM, tab)
        edit_row1.addWidget(self.chk_clip_zoom)

        edit_row1.addSpacing(10)
        self.chk_clip_mute = QCheckBox(S.STU_CHK_CLIP_MUTE, tab)
        self.chk_clip_mute.setChecked(True)
        edit_row1.addWidget(self.chk_clip_mute)
        edit_row1.addStretch(1)
        layout.addLayout(edit_row1)

        edit_row2 = QHBoxLayout()
        edit_row2.addWidget(QLabel(S.STU_LBL_TRANS_TYPE, tab))
        self.combo_trans_type = QComboBox(tab)
        for label_tr, code in TRANSITION_CHOICES_TR:
            self.combo_trans_type.addItem(label_tr, code)
        edit_row2.addWidget(self.combo_trans_type)

        edit_row2.addSpacing(10)
        edit_row2.addWidget(QLabel(S.STU_LBL_TRANS_DUR, tab))
        self.spin_trans_dur = QDoubleSpinBox(tab)
        self.spin_trans_dur.setRange(0.0, 10.0)
        self.spin_trans_dur.setSingleStep(0.2)
        self.spin_trans_dur.setValue(1.0)
        self.spin_trans_dur.setKeyboardTracking(False)
        edit_row2.addWidget(self.spin_trans_dur)

        btn_apply_clip = QPushButton(S.STU_BTN_APPLY_CLIP, tab)
        btn_apply_all = QPushButton(S.STU_BTN_APPLY_TRANS_ALL, tab)
        edit_row2.addWidget(btn_apply_clip)
        edit_row2.addWidget(btn_apply_all)
        edit_row2.addStretch(1)
        layout.addLayout(edit_row2)

        self.lbl_visual_summary = QLabel("", tab)
        self.lbl_visual_summary.setStyleSheet("color: #38bdf8; font-weight: bold;")
        layout.addWidget(self.lbl_visual_summary)

        btn_add.clicked.connect(self._on_add_visuals_dialog)
        btn_up.clicked.connect(self._move_visual_up)
        btn_down.clicked.connect(self._move_visual_down)
        btn_mute.clicked.connect(self.toggle_selected_visual_mute)
        btn_del.clicked.connect(self._remove_selected_visual)
        btn_fit.clicked.connect(self.fit_visual_durations_to_audio)
        self.visual_table.cellClicked.connect(self._on_visual_row_selected)
        btn_apply_clip.clicked.connect(self._apply_clip_edits)
        btn_apply_all.clicked.connect(self._apply_transition_to_all)
        return tab

    def _build_audio_tab(self) -> QWidget:
        tab = QWidget(self)
        layout = QVBoxLayout(tab)

        row1 = QHBoxLayout()
        btn_sel = QPushButton(S.STU_BTN_SELECT_MUSIC, tab)
        btn_clr = QPushButton(S.STU_BTN_CLEAR_MUSIC, tab)
        self.lbl_music_info = QLabel(S.STU_NO_MUSIC, tab)
        self.lbl_music_info.setStyleSheet("color: #cbd5e1;")
        row1.addWidget(btn_sel)
        row1.addWidget(btn_clr)
        row1.addWidget(self.lbl_music_info, stretch=1)
        layout.addLayout(row1)

        row2 = QHBoxLayout()
        row2.addWidget(QLabel(S.STU_LBL_MUSIC_TRIM, tab))
        self.spin_music_trim = DualTimeInputWidget(tab)
        row2.addWidget(self.spin_music_trim)

        row2.addSpacing(16)
        row2.addWidget(QLabel(S.STU_LBL_MUSIC_VOL, tab))
        self.spin_music_vol = QDoubleSpinBox(tab)
        self.spin_music_vol.setRange(0.0, 3.0)
        self.spin_music_vol.setSingleStep(0.1)
        self.spin_music_vol.setValue(1.0)
        self.spin_music_vol.setKeyboardTracking(False)
        row2.addWidget(self.spin_music_vol)
        row2.addStretch(1)
        layout.addLayout(row2)
        layout.addStretch(1)

        btn_sel.clicked.connect(self._on_select_music_dialog)
        btn_clr.clicked.connect(self._clear_music)
        self.spin_music_trim.valueChanged.connect(self._sync_audio_track_params)
        self.spin_music_vol.valueChanged.connect(self._sync_audio_track_params)
        return tab

    def _build_subtitle_tab(self) -> QWidget:
        tab = QWidget(self)
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)

        row1 = QHBoxLayout()
        btn_sel = QPushButton(S.STU_BTN_SELECT_SUB, tab)
        btn_clr = QPushButton(S.STU_BTN_CLEAR_SUB, tab)
        row1.addWidget(btn_sel)
        row1.addWidget(btn_clr)
        layout.addLayout(row1)

        row1b = QHBoxLayout()
        self.lbl_sub_info = QLabel(S.STU_NO_SUB, tab)
        self.lbl_sub_info.setStyleSheet("color: #cbd5e1; font-size: 12px;")
        row1b.addWidget(self.lbl_sub_info, stretch=1)
        row1b.addWidget(QLabel(S.STU_LBL_SUB_OFFSET, tab))
        self.spin_sub_offset = QDoubleSpinBox(tab)
        self.spin_sub_offset.setRange(-300.0, 300.0)
        self.spin_sub_offset.setDecimals(2)
        self.spin_sub_offset.setSingleStep(0.2)
        self.spin_sub_offset.setSuffix(S.TIME_SUFFIX_SECONDS)
        self.spin_sub_offset.setKeyboardTracking(False)
        row1b.addWidget(self.spin_sub_offset)
        layout.addLayout(row1b)

        self.style_widget = SubtitleStyleWidget(tab)
        layout.addWidget(self.style_widget)
        layout.addStretch(1)

        btn_sel.clicked.connect(self._on_select_subtitle_dialog)
        btn_clr.clicked.connect(self._clear_subtitle)
        self.spin_sub_offset.valueChanged.connect(self._sync_subtitle_params)
        self.style_widget.style_changed.connect(self._sync_subtitle_params)
        return tab

    def _selected_transition_code(self) -> str:
        return str(self.combo_trans_type.currentData() or "fade")

    def _set_combo_transition_by_code(self, code: str) -> None:
        idx = self.combo_trans_type.findData(code)
        if idx >= 0:
            self.combo_trans_type.setCurrentIndex(idx)

    def _on_import_any_media_dialog(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self, S.STU_TL_BTN_IMPORT_ALL, "", S.STU_TL_ALL_MEDIA_FILTER
        )
        if not files:
            return
        vis_files: list[Path] = []
        for f_str in files:
            p = Path(f_str)
            ext = p.suffix.lower()
            if ext in IMAGE_EXTENSIONS or ext in VIDEO_EXTENSIONS:
                vis_files.append(p)
            elif ext in SUPPORTED_INPUT_AUDIO_EXTS:
                self.add_audio_from_shortcut(p)
            elif ext in SUPPORTED_SUBTITLE_EXTS:
                self.add_subtitle_from_shortcut(p)
        if vis_files:
            self.add_visual_files(vis_files)

    def _register_pool_item(self, key: str, media_type: str, duration: float = 5.0) -> None:
        """Öğeyi `📁 Medyam` kalıcı havuzuna kaydeder (zaman çizelgesinden silinse bile havuzda kalır)."""
        for existing in self._media_pool:
            if existing["key"] == key and existing["type"] == media_type:
                if duration > 0:
                    existing["duration"] = duration
                return
        self._media_order_seq += 1
        if media_type == "preset":
            name = PROCEDURAL_PRESETS.get(key, {}).get("title", key)
        else:
            name = Path(key).name
        self._media_pool.append(
            {
                "key": key,
                "name": name,
                "type": media_type,
                "duration": duration,
                "order": self._media_order_seq,
            }
        )

    def _build_thumbnail_icon(self, key: str, media_type: str) -> QIcon:
        """Tüm medya türleri (görsel, video, sahne, müzik, altyazı) için 16:9 küçük resim kartı üretir."""
        cache_key = f"{media_type}|{key}"
        if cache_key in self._thumb_icon_cache:
            return self._thumb_icon_cache[cache_key]

        pix: QPixmap | None = None
        if media_type == "preset":
            spec = PROCEDURAL_PRESETS.get(key, {})
            canvas = QPixmap(144, 84)
            painter = QPainter(canvas)
            c0 = QColor(spec.get("c0", "0x1e293b").replace("0x", "#"))
            c1 = QColor(spec.get("c1", "0x312e81").replace("0x", "#"))
            c2 = QColor(spec.get("c2", "0x7c3aed").replace("0x", "#"))
            grad = QLinearGradient(0, 0, 144, 84)
            grad.setColorAt(0.0, c0)
            grad.setColorAt(0.5, c1)
            grad.setColorAt(1.0, c2)
            painter.fillRect(0, 0, 144, 84, grad)
            painter.end()
            pix = canvas
        elif media_type == "image" and Path(key).exists():
            raw = QPixmap(str(Path(key)))
            if not raw.isNull():
                scaled = raw.scaled(
                    144,
                    84,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
                canvas = QPixmap(144, 84)
                canvas.fill(QColor("#0f172a"))
                painter = QPainter(canvas)
                painter.drawPixmap((144 - scaled.width()) // 2, (84 - scaled.height()) // 2, scaled)
                painter.end()
                pix = canvas
        elif media_type == "video":
            thumb_path = get_or_create_video_thumbnail(Path(key))
            if thumb_path is not None:
                raw = QPixmap(str(thumb_path))
                if not raw.isNull():
                    pix = raw
        elif media_type == "audio":
            canvas = QPixmap(144, 84)
            painter = QPainter(canvas)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            grad = QLinearGradient(0, 0, 144, 84)
            grad.setColorAt(0.0, QColor("#064e3b"))
            grad.setColorAt(1.0, QColor("#0f766e"))
            painter.fillRect(0, 0, 144, 84, grad)
            heights = [14, 28, 18, 34, 24, 38, 22, 32, 16, 28, 20, 12]
            bar_w = 6
            start_x = (144 - (len(heights) * 9 - 3)) // 2
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#34d399"))
            for i, bh in enumerate(heights):
                bx = start_x + i * 9
                by = 34 - bh // 2
                painter.drawRoundedRect(bx, by, bar_w, bh, 2, 2)
            f = QFont("Segoe UI", 8)
            f.setBold(True)
            painter.setFont(f)
            painter.setPen(QColor("#d1fae5"))
            painter.drawText(QRectF(0, 56, 144, 22), Qt.AlignmentFlag.AlignCenter, "🎵 MÜZİK")
            painter.end()
            pix = canvas
        elif media_type == "subtitle":
            canvas = QPixmap(144, 84)
            painter = QPainter(canvas)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            grad = QLinearGradient(0, 0, 144, 84)
            grad.setColorAt(0.0, QColor("#1e1b4b"))
            grad.setColorAt(1.0, QColor("#1d4ed8"))
            painter.fillRect(0, 0, 144, 84, grad)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#93c5fd"))
            painter.drawRoundedRect(26, 22, 92, 8, 4, 4)
            painter.setBrush(QColor("#bfdbfe"))
            painter.drawRoundedRect(38, 36, 68, 8, 4, 4)
            f = QFont("Segoe UI", 8)
            f.setBold(True)
            painter.setFont(f)
            painter.setPen(QColor("#e0f2fe"))
            painter.drawText(QRectF(0, 54, 144, 22), Qt.AlignmentFlag.AlignCenter, "💬 ALTYAZI")
            painter.end()
            pix = canvas

        icon = QIcon(pix) if pix is not None and not pix.isNull() else QIcon()
        self._thumb_icon_cache[cache_key] = icon
        return icon

    def _on_media_grid_toggled(self, is_grid: bool) -> None:
        if is_grid:
            self._tl_media_list.setViewMode(QListWidget.ViewMode.IconMode)
            self._tl_media_list.setFlow(QListWidget.Flow.LeftToRight)
            self._tl_media_list.setWrapping(True)
            self._tl_media_list.setResizeMode(QListWidget.ResizeMode.Adjust)
            self._tl_media_list.setMovement(QListWidget.Movement.Static)
            self._tl_media_list.setWordWrap(True)
        else:
            self._tl_media_list.setViewMode(QListWidget.ViewMode.ListMode)
            self._tl_media_list.setWrapping(False)
            self._tl_media_list.setGridSize(QSize())
            self._tl_media_list.setIconSize(QSize(72, 42))
        self._refresh_media_pool_widget()

    def _refresh_media_pool_widget(self) -> None:
        """Filtre, sıralama, önizleme ve liste/ızgara seçimine göre `📁 Medyam` listesini doldurur."""
        filt = str(self.combo_media_filter.currentData() or "all")
        sort_mode = str(self.combo_media_sort.currentData() or "newest")
        show_thumbs = self.btn_toggle_thumbs.isChecked()
        is_grid = self.btn_toggle_grid.isChecked()

        items = list(self._media_pool)
        if filt == "audio_sub":
            items = [it for it in items if it["type"] in ("audio", "subtitle")]
        elif filt != "all":
            items = [it for it in items if it["type"] == filt]

        if sort_mode == "newest":
            items.sort(key=lambda x: x["order"], reverse=True)
        elif sort_mode == "oldest":
            items.sort(key=lambda x: x["order"])
        elif sort_mode == "az":
            items.sort(key=lambda x: x["name"].lower())
        elif sort_mode == "za":
            items.sort(key=lambda x: x["name"].lower(), reverse=True)

        type_badge = {
            "image": "🖼 Görsel",
            "video": "🎬 Video",
            "preset": "✨ Sahne",
            "audio": "🎵 Müzik",
            "subtitle": "💬 Altyazı",
        }

        self._media_card_delegate.is_grid = is_grid
        self._media_card_delegate.show_thumbs = show_thumbs
        if is_grid:
            fm = QFontMetrics(self._tl_media_list.font())
            widest_text = max((fm.horizontalAdvance(str(it["name"])) for it in items), default=80)
            card_w = max(130, min(176, widest_text // 2 + 52))
            card_h = 116 if show_thumbs else 94
            card_sz = QSize(card_w, card_h)
            self._media_card_delegate.card_size = card_sz
            self._tl_media_list.setGridSize(card_sz)
            self._tl_media_list.setIconSize(QSize(card_w - 20, 58) if show_thumbs else QSize(0, 0))
        else:
            self._tl_media_list.setGridSize(QSize())
            self._tl_media_list.setIconSize(QSize(56, 36) if show_thumbs else QSize(0, 0))

        self._tl_media_list.clear()
        for entry in items:
            t_lbl = type_badge.get(entry["type"], entry["type"])
            dur_part = (
                f" — {seconds_to_clock_text(entry['duration'])}"
                if entry["type"] in ("video", "audio") and entry["duration"] > 0
                else ""
            )
            text = entry["name"] if is_grid else f"[{t_lbl}] {entry['name']}{dur_part}"
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, entry["key"])
            item.setData(Qt.ItemDataRole.UserRole + 1, entry["type"])
            item.setData(Qt.ItemDataRole.UserRole + 2, entry["name"])
            item.setData(Qt.ItemDataRole.UserRole + 3, t_lbl)
            item.setToolTip(f"{t_lbl}: {entry['name']}{dur_part}\nSürükle veya çift tıkla → Sahneye ekle")
            if show_thumbs:
                icon = self._build_thumbnail_icon(entry["key"], entry["type"])
                if not icon.isNull():
                    item.setIcon(icon)
            self._tl_media_list.addItem(item)

    def _add_pool_key_to_timeline(self, key: str, insert_index: int | None = None) -> None:
        entry = next((it for it in self._media_pool if it["key"] == key), None)
        m_type = entry["type"] if entry else ("preset" if key.startswith(PRESET_PREFIX) else "image")
        if m_type == "audio":
            self.add_audio_from_shortcut(Path(key))
            return
        if m_type == "subtitle":
            self.add_subtitle_from_shortcut(Path(key))
            return
        dur = entry["duration"] if entry and entry["duration"] > 0 else 5.0
        target = key if m_type == "preset" else Path(key)
        self.project.add_visual_clip(target, duration=dur, insert_index=insert_index)
        sel_idx = (
            insert_index
            if insert_index is not None and 0 <= insert_index < len(self.project.tracks.visual)
            else max(0, len(self.project.tracks.visual) - 1)
        )
        self._scene_dirty = True
        self._refresh_visual_table(select_row=sel_idx)
        self._schedule_auto_preview()

    def _on_media_pool_double_clicked(self, item: QListWidgetItem) -> None:
        key = str(item.data(Qt.ItemDataRole.UserRole) or "")
        if key:
            self._add_pool_key_to_timeline(key)

    def _on_add_selected_pool_to_timeline(self) -> None:
        cur = self._tl_media_list.currentItem()
        if cur is None and self._tl_media_list.count() > 0:
            cur = self._tl_media_list.item(0)
        if cur is None:
            return
        key = str(cur.data(Qt.ItemDataRole.UserRole) or "")
        if key:
            self._add_pool_key_to_timeline(key)

    def _on_timeline_media_dropped(self, insert_index: int, media_key: str) -> None:
        self._add_pool_key_to_timeline(media_key, insert_index=insert_index)

    def add_preset_scene(self, preset_key: str, duration: float = 8.0) -> None:
        """Yerleşik ücretsiz hareketli sahne arka planını Medyam havuzuna ve zaman çizelgesine ekler."""
        if preset_key not in PROCEDURAL_PRESETS:
            return
        self._register_pool_item(preset_key, "preset", duration=duration)
        self.project.add_visual_clip(preset_key, duration=duration)
        self._scene_dirty = True
        self._refresh_media_pool_widget()
        self._refresh_visual_table(select_row=max(0, len(self.project.tracks.visual) - 1))
        self._schedule_auto_preview()

    def _on_timeline_clip_selected(self, row: int) -> None:
        if self._syncing_selection:
            return
        if 0 <= row < self.visual_table.rowCount():
            self._syncing_selection = True
            try:
                self.visual_table.selectRow(row)
                self._on_visual_row_selected(row, 0)
            finally:
                self._syncing_selection = False

    def _on_timeline_transition_badge_clicked(self, row: int) -> None:
        self._on_timeline_clip_selected(row)
        self._left_clipchamp_panel.setCurrentIndex(1)

    def _on_timeline_transition_dropped(self, row: int, code: str) -> None:
        """Soldaki Geçişler panelinden zaman çizelgesine bırakılan geçişi anında uygular ve önizler."""
        if not (0 <= row < len(self.project.tracks.visual)):
            return
        chosen_dur = round(self.spin_tl_trans_dur.value(), 2)
        if chosen_dur <= 0 and code != "none":
            chosen_dur = 1.0
        self._on_timeline_clip_selected(row)
        self._set_combo_transition_by_code(code)
        self._syncing_trans_dur = True
        self.spin_tl_trans_dur.setValue(chosen_dur)
        self.spin_trans_dur.setValue(chosen_dur)
        self._syncing_trans_dur = False
        self._apply_clip_edits(trigger_preview=False)
        self._schedule_auto_preview(
            seek_sec=self._clip_boundary_seek_time(row),
            auto_play=True,
            immediate=True,
        )

    def _on_timeline_project_modified(self) -> None:
        self._refresh_visual_table()
        self._schedule_auto_preview()

    def _on_tl_trans_dur_changed(self, value: float) -> None:
        if self._syncing_trans_dur:
            return
        self._syncing_trans_dur = True
        self.spin_trans_dur.setValue(value)
        self._syncing_trans_dur = False
        target = self._transition_target_row()
        if target >= 0:
            self._on_timeline_clip_selected(target)
            self._syncing_trans_dur = True
            self.spin_tl_trans_dur.setValue(value)
            self.spin_trans_dur.setValue(value)
            self._syncing_trans_dur = False
            self._apply_clip_edits(trigger_preview=False)
            self._schedule_auto_preview(seek_sec=self._clip_boundary_seek_time(target), auto_play=True)

    def _apply_tl_trans_duration_preset(self, seconds: float) -> None:
        self.spin_tl_trans_dur.setValue(seconds)

    def _transition_target_row(self) -> int:
        """Seçili klip son klipse ve birden fazla klip varsa son görünür geçiş olan `row - 1`'i hedefler."""
        clips = self.project.tracks.visual
        if not clips:
            return -1
        row = self._current_selected_visual_row()
        if row < 0:
            return 0
        if len(clips) >= 2 and row >= len(clips) - 1:
            return len(clips) - 2
        return row

    def _on_tl_transition_card_clicked(self, item: QListWidgetItem) -> None:
        code = str(item.data(256) or "fade")
        chosen_dur = round(self.spin_tl_trans_dur.value(), 2)
        if chosen_dur <= 0 and code != "none":
            chosen_dur = 1.0
        target = self._transition_target_row()
        if target >= 0:
            self._on_timeline_clip_selected(target)
        self._set_combo_transition_by_code(code)
        self._syncing_trans_dur = True
        self.spin_tl_trans_dur.setValue(chosen_dur)
        self.spin_trans_dur.setValue(chosen_dur)
        self._syncing_trans_dur = False
        self._apply_clip_edits(trigger_preview=False)
        if target >= 0:
            self._schedule_auto_preview(
                seek_sec=self._clip_boundary_seek_time(target),
                auto_play=True,
                immediate=True,
            )

    def _on_tl_apply_transition_selected(self) -> None:
        cur = self._tl_transitions_list.currentItem()
        code = str(cur.data(256) or "fade") if cur is not None else self._selected_transition_code()
        chosen_dur = round(self.spin_tl_trans_dur.value(), 2)
        if chosen_dur <= 0 and code != "none":
            chosen_dur = 1.0
        target = self._transition_target_row()
        if target >= 0:
            self._on_timeline_clip_selected(target)
        self._set_combo_transition_by_code(code)
        self._syncing_trans_dur = True
        self.spin_tl_trans_dur.setValue(chosen_dur)
        self.spin_trans_dur.setValue(chosen_dur)
        self._syncing_trans_dur = False
        self._apply_clip_edits(trigger_preview=False)
        if target >= 0:
            self._schedule_auto_preview(
                seek_sec=self._clip_boundary_seek_time(target),
                auto_play=True,
                immediate=True,
            )

    def _on_tl_apply_transition_all(self) -> None:
        cur = self._tl_transitions_list.currentItem()
        if cur is not None:
            self._set_combo_transition_by_code(str(cur.data(256) or "fade"))
        self._apply_transition_to_all()

    def _ask_reset_project_confirmation(self) -> bool:
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(S.STU_CONFIRM_RESET_PROJ_TITLE)
        box.setText(S.STU_CONFIRM_RESET_PROJ_MSG)
        btn_yes = box.addButton(S.SC_BTN_YES, QMessageBox.ButtonRole.YesRole)
        btn_no = box.addButton(S.SC_BTN_NO, QMessageBox.ButtonRole.NoRole)
        box.setDefaultButton(btn_no)
        box.exec()
        return box.clickedButton() == btn_yes

    def reset_project_with_confirmation(
        self, confirm_callback: Callable[[], bool] | None = None
    ) -> bool:
        """Onay alındığında projeyi ve Medyam havuzunu tamamen en başa sıfırlar."""
        checker = confirm_callback or self._ask_reset_project_confirmation
        if not checker():
            return False
        self._auto_preview_timer.stop()
        self._job_tick_timer.stop()
        self._pending_preview_restart = False
        if self._active_job is not None and self._is_preview_job:
            self._active_job.request_cancel()
        self._player.stop()
        clear_studio_render_cache()
        self._media_pool.clear()
        self.start_new_project()
        self._progress.setValue(0)
        self._lbl_status.setText(S.STATUS_READY)
        return True

    def start_new_project(self) -> None:
        self.project = StudioProject(name=S.STU_DEFAULT_PROJECT_NAME)
        self._current_project_path = None
        self._music_total_duration = 0.0
        self._media_pool.clear()
        self._refresh_all_views()

    def load_project_from_path(self, path: Path) -> list[Path]:
        proj, missing = load_project(path)
        self.project = proj
        self._current_project_path = path
        self._media_pool.clear()
        for clip in proj.tracks.visual:
            asset = proj.get_asset(clip.asset_id)
            if asset:
                m_type = "preset" if (asset.type == "preset" or asset.path.startswith(PRESET_PREFIX)) else asset.type
                self._register_pool_item(asset.path, m_type, duration=clip.duration)
        for ac in proj.tracks.audio:
            asset = proj.get_asset(ac.asset_id)
            if asset:
                self._register_pool_item(asset.path, "audio")
        for sc in proj.tracks.subtitle:
            asset = proj.get_asset(sc.asset_id)
            if asset:
                self._register_pool_item(asset.path, "subtitle")
        self._refresh_all_views()
        if missing:
            files_txt = "\n".join(str(p) for p in missing)
            QMessageBox.warning(self, S.DLG_WARN_TITLE, S.PRJ_MSG_MISSING_FILES.format(files=files_txt))
        return missing

    def save_project_to_path(self, path: Path) -> Path:
        self._sync_subtitle_params(trigger_preview=False)
        self._sync_audio_track_params(trigger_preview=False)
        saved = save_project(self.project, path)
        self._current_project_path = saved
        self._lbl_status.setText(S.STATUS_COMPLETED.format(path=saved))
        return saved

    def add_visual_files(self, paths: list[Path]) -> None:
        for p in paths:
            if not p.exists():
                continue
            dur = 5.0
            is_video = p.suffix.lower() in VIDEO_EXTENSIONS
            if is_video:
                try:
                    info = probe_media(p)
                    if info.duration > 0:
                        dur = round(info.duration, 2)
                except UserFacingError:
                    pass
            self._register_pool_item(p.resolve().as_posix(), "video" if is_video else "image", duration=dur)
            self.project.add_visual_clip(p, duration=dur)
        self._scene_dirty = True
        self._refresh_media_pool_widget()
        self._refresh_visual_table(select_row=max(0, len(self.project.tracks.visual) - 1))
        self._schedule_auto_preview()

    def add_visual_from_shortcut(self, path: Path) -> None:
        self.add_visual_files([path])

    def add_audio_from_shortcut(self, path: Path) -> None:
        if not path.exists():
            return
        try:
            info = probe_media(path)
            self._music_total_duration = info.duration
        except UserFacingError:
            self._music_total_duration = 0.0
        self._register_pool_item(path.resolve().as_posix(), "audio", duration=self._music_total_duration)
        self.project.set_audio_track(path, trim_in=0.0, volume=1.0)
        self._scene_dirty = True
        self._refresh_media_pool_widget()
        self._refresh_audio_view()
        self._refresh_visual_table(select_row=self.visual_table.currentRow())
        self._schedule_auto_preview()

    def add_subtitle_from_shortcut(self, path: Path) -> None:
        if not path.exists():
            return
        self._register_pool_item(path.resolve().as_posix(), "subtitle", duration=0.0)
        self.project.set_subtitle_track(path, offset=0.0, style=self.style_widget.current_style())
        self._scene_dirty = True
        self._refresh_media_pool_widget()
        self._refresh_subtitle_view()
        self._player.set_play_button_enabled(self._has_any_scene_content())
        self.timeline_widget.sync_from_project(
            self.project, self._music_total_duration, self.visual_table.currentRow()
        )
        self._schedule_auto_preview()

    def fit_visual_durations_to_audio(self) -> None:
        """Görsel kliplerin sürelerini müzik süresine oranlayarak otomatik dağıtır (STU-05)."""
        target = self._music_total_duration
        if target <= 0 and self.project.tracks.audio:
            asset = self.project.get_asset(self.project.tracks.audio[0].asset_id)
            if asset and Path(asset.path).exists():
                try:
                    target = probe_media(Path(asset.path)).duration
                except UserFacingError:
                    target = 0.0
        if target <= 0.5:
            QMessageBox.information(self, S.DLG_INFO_TITLE, "Önce Müzik Katmanına bir şarkı eklemelisiniz.")
            return
        trim_in = self.project.tracks.audio[0].trim_in if self.project.tracks.audio else 0.0
        effective_target = max(1.0, target - trim_in)
        self.project.distribute_visual_durations_to_target(effective_target)
        self._refresh_visual_table(select_row=self.visual_table.currentRow())
        self._schedule_auto_preview()

    def _on_proj_name_changed(self, text: str) -> None:
        self.project.name = text.strip() or S.STU_DEFAULT_PROJECT_NAME

    def _on_resolution_changed(self, preset: str) -> None:
        w, h = RESOLUTION_PRESETS.get(preset, (1920, 1080))
        self.project.settings.resolution = [w, h]
        self._btn_export.setText(S.STU_BTN_EXPORT_VIDEO_FMT.format(res=preset))

    def _on_fill_mode_changed(self, _index: int) -> None:
        mode = str(self.combo_fill_mode.currentData() or "contain")
        if self.project.settings.fill_mode != mode:
            self.project.settings.fill_mode = mode
            self._scene_dirty = True
            self._schedule_auto_preview()

    def apply_suggested_theme(self, bg_color: str, text_color: str) -> None:
        """Yapay zeka söz tahmini sonrasında önerilen arka plan ve altyazı rengini Stüdyoya uygular."""
        changed = False
        if bg_color.startswith("#") and len(bg_color) == 7:
            self.project.settings.background_color = bg_color.upper()
            self.btn_bg_color.setText(f"{S.STU_BTN_BG_COLOR} ({bg_color.upper()})")
            changed = True
        if text_color.startswith("#") and len(text_color) == 7 and self.project.subtitle_styles:
            st = self.project.subtitle_styles[0]
            st.primary_color = text_color.upper()
            self.style_widget.apply_style(st)
            changed = True
        if changed:
            self._scene_dirty = True
            self._schedule_auto_preview()

    def _on_pick_bg_color(self) -> None:
        col = QColorDialog.getColor(
            QColor(self.project.settings.background_color),
            self,
            S.STU_BTN_BG_COLOR,
            QColorDialog.ColorDialogOption.DontUseNativeDialog,
        )
        if col.isValid():
            hex_c = col.name().upper()
            self.project.settings.background_color = hex_c
            self.btn_bg_color.setText(f"{S.STU_BTN_BG_COLOR} ({hex_c})")
            self._scene_dirty = True
            self._schedule_auto_preview(immediate=True)

    def _on_add_visuals_dialog(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(self, S.STU_BTN_ADD_VISUALS, "", S.STU_VISUAL_FILTER)
        if files:
            self.add_visual_files([Path(f) for f in files])

    def _current_selected_visual_row(self) -> int:
        return self.visual_table.currentRow()

    def _move_visual_up(self) -> None:
        row = self._current_selected_visual_row()
        clips = self.project.tracks.visual
        if row > 0:
            clips[row - 1], clips[row] = clips[row], clips[row - 1]
            self._scene_dirty = True
            self._refresh_visual_table(select_row=row - 1)
            self._schedule_auto_preview()

    def _move_visual_down(self) -> None:
        row = self._current_selected_visual_row()
        clips = self.project.tracks.visual
        if 0 <= row < len(clips) - 1:
            clips[row + 1], clips[row] = clips[row], clips[row + 1]
            self._scene_dirty = True
            self._refresh_visual_table(select_row=row + 1)
            self._schedule_auto_preview()

    def _remove_selected_visual(self) -> None:
        row = self._current_selected_visual_row()
        clips = self.project.tracks.visual
        if 0 <= row < len(clips):
            clips.pop(row)
            self._scene_dirty = True
            self._refresh_visual_table(select_row=min(row, len(clips) - 1))
            self._schedule_auto_preview()

    def delete_selected_pool_items(self) -> int:
        """Medyam havuzundan seçili medya(lar)ı siler ve zaman çizelgesindeki tüm karşılıklarını da kaldırır."""
        selected = self._tl_media_list.selectedItems()
        if not selected:
            cur = self._tl_media_list.currentItem()
            if cur is not None:
                selected = [cur]
        if not selected:
            return 0

        targets = [
            (str(it.data(Qt.ItemDataRole.UserRole) or ""), str(it.data(Qt.ItemDataRole.UserRole + 1) or ""))
            for it in selected
        ]
        target_keys = {k for k, _t in targets if k}
        target_pairs = {(k, t) for k, t in targets if k}
        if not target_keys:
            return 0

        before_len = len(self._media_pool)
        self._media_pool = [
            entry
            for entry in self._media_pool
            if (entry.get("key", ""), entry.get("type", "")) not in target_pairs
        ]
        removed_count = before_len - len(self._media_pool)

        # Zaman çizelgesindeki ilgili görsel/video/sahne kliplerini kaldır
        self.project.tracks.visual = [
            clip
            for clip in self.project.tracks.visual
            if (a := self.project.get_asset(clip.asset_id)) is None or a.path not in target_keys
        ]
        # İlgili müzik ve altyazıyı da kaldır
        if any(t == "audio" for _k, t in targets):
            self.project.tracks.audio = [
                ac
                for ac in self.project.tracks.audio
                if (a := self.project.get_asset(ac.asset_id)) is None or a.path not in target_keys
            ]
            if not self.project.tracks.audio:
                self._music_total_duration = 0.0
        if any(t == "subtitle" for _k, t in targets):
            self.project.tracks.subtitle = [
                sc
                for sc in self.project.tracks.subtitle
                if (a := self.project.get_asset(sc.asset_id)) is None or a.path not in target_keys
            ]

        self._scene_dirty = True
        self._refresh_media_pool_widget()
        self._refresh_audio_view()
        self._refresh_subtitle_view()
        self._refresh_visual_table(select_row=min(0, len(self.project.tracks.visual) - 1))
        self._schedule_auto_preview()
        return removed_count

    def toggle_selected_visual_mute(self) -> None:
        """Seçili görsel/video klibin sesini açar veya kapatır (🔇 ⇄ 🔊)."""
        row = self._current_selected_visual_row()
        clips = self.project.tracks.visual
        if not (0 <= row < len(clips)):
            if clips:
                row = 0
            else:
                return
        clip = clips[row]
        clip.muted = not getattr(clip, "muted", True)
        self.chk_clip_mute.setChecked(clip.muted)
        self._scene_dirty = True
        self._refresh_visual_table(select_row=row)
        self._schedule_auto_preview()

    def _on_visual_row_selected(self, row: int, _col: int) -> None:
        clips = self.project.tracks.visual
        if not (0 <= row < len(clips)):
            return
        clip = clips[row]
        self.spin_clip_dur.setValue(clip.duration)
        self.spin_clip_trim.setValue(clip.trim_in)
        self.chk_clip_zoom.setChecked(clip.zoom)
        self.chk_clip_mute.setChecked(getattr(clip, "muted", True))
        self._syncing_trans_dur = True
        try:
            if clip.transition_out:
                self._set_combo_transition_by_code(clip.transition_out.type)
                self.spin_trans_dur.setValue(clip.transition_out.duration)
                self.spin_tl_trans_dur.setValue(clip.transition_out.duration)
                for idx in range(self._tl_transitions_list.count()):
                    it = self._tl_transitions_list.item(idx)
                    if it and str(it.data(256)) == clip.transition_out.type:
                        self._tl_transitions_list.setCurrentRow(idx)
                        break
            else:
                self._set_combo_transition_by_code("none")
                self.spin_trans_dur.setValue(0.0)
                self.spin_tl_trans_dur.setValue(0.0)
        finally:
            self._syncing_trans_dur = False
        if not self._syncing_selection:
            self._syncing_selection = True
            try:
                asset = self.project.get_asset(clip.asset_id)
                if asset is not None:
                    for i in range(self._tl_media_list.count()):
                        it = self._tl_media_list.item(i)
                        if it and str(it.data(Qt.ItemDataRole.UserRole) or "") == asset.path:
                            self._tl_media_list.setCurrentRow(i)
                            break
            finally:
                self._syncing_selection = False
        self.timeline_widget.sync_from_project(self.project, self._music_total_duration, row)

    def _apply_clip_edits(self, trigger_preview: bool = True) -> None:
        row = self._current_selected_visual_row()
        clips = self.project.tracks.visual
        if not (0 <= row < len(clips)):
            if clips:
                row = 0
            else:
                return
        clip = clips[row]
        clip.duration = round(max(0.5, self.spin_clip_dur.value()), 2)
        clip.trim_in = round(max(0.0, self.spin_clip_trim.value()), 2)
        clip.zoom = self.chk_clip_zoom.isChecked()
        clip.muted = self.chk_clip_mute.isChecked()
        t_type = self._selected_transition_code()
        t_dur = round(self.spin_trans_dur.value(), 2)
        clip.transition_out = (
            TransitionSpec(type=t_type, duration=t_dur)
            if t_type != "none" and t_dur > 0
            else None
        )
        self._scene_dirty = True
        self._refresh_visual_table(select_row=row)
        if trigger_preview:
            self._schedule_auto_preview()

    def _apply_transition_to_all(self) -> None:
        t_type = self._selected_transition_code()
        t_dur = round(self.spin_trans_dur.value(), 2)
        for clip in self.project.tracks.visual:
            clip.transition_out = (
                TransitionSpec(type=t_type, duration=t_dur)
                if t_type != "none" and t_dur > 0
                else None
            )
        self._scene_dirty = True
        self._refresh_visual_table(select_row=self.visual_table.currentRow())
        self._schedule_auto_preview(
            seek_sec=self._clip_boundary_seek_time(max(0, self._current_selected_visual_row())),
            auto_play=True,
            immediate=True,
        )

    def _on_select_music_dialog(self) -> None:
        file_str, _ = QFileDialog.getOpenFileName(self, S.STU_BTN_SELECT_MUSIC, "", S.AUDIO_FILE_FILTER)
        if file_str:
            self.add_audio_from_shortcut(Path(file_str))

    def _clear_music(self) -> None:
        self.project.tracks.audio.clear()
        self._music_total_duration = 0.0
        self._scene_dirty = True
        self._refresh_audio_view()
        self._refresh_visual_table(select_row=self.visual_table.currentRow())
        self._schedule_auto_preview()

    def _sync_audio_track_params(self, *_args, trigger_preview: bool = True) -> None:
        if self.project.tracks.audio:
            ac = self.project.tracks.audio[0]
            new_trim = round(self.spin_music_trim.value(), 2)
            new_vol = round(self.spin_music_vol.value(), 2)
            if ac.trim_in != new_trim or ac.volume != new_vol:
                ac.trim_in = new_trim
                ac.volume = new_vol
                if trigger_preview:
                    self._scene_dirty = True
                    self._schedule_auto_preview()

    def _on_select_subtitle_dialog(self) -> None:
        file_str, _ = QFileDialog.getOpenFileName(self, S.STU_BTN_SELECT_SUB, "", S.SUB_FILE_FILTER)
        if file_str:
            self.add_subtitle_from_shortcut(Path(file_str))

    def _clear_subtitle(self) -> None:
        self.project.tracks.subtitle.clear()
        self._scene_dirty = True
        self._refresh_subtitle_view()
        self.timeline_widget.sync_from_project(
            self.project, self._music_total_duration, self.visual_table.currentRow()
        )
        self._schedule_auto_preview()

    def _sync_subtitle_params(self, *_args, trigger_preview: bool = True) -> None:
        self.project.subtitle_styles = [self.style_widget.current_style()]
        if self.project.tracks.subtitle:
            self.project.tracks.subtitle[0].offset = round(self.spin_sub_offset.value(), 2)
            if trigger_preview:
                self._scene_dirty = True
                self._schedule_auto_preview()

    def _on_save_project_dialog(self) -> None:
        ensure_runtime_dirs()
        default_path = self._current_project_path or (PROJECTS_DIR / f"{self.project.name}.json")
        save_str, _ = QFileDialog.getSaveFileName(
            self, S.STU_BTN_SAVE_PROJ, str(default_path), S.STU_PROJ_FILTER
        )
        if save_str:
            try:
                self.save_project_to_path(Path(save_str))
            except UserFacingError as exc:
                QMessageBox.critical(self, S.DLG_ERROR_TITLE, exc.message_tr)

    def _on_open_project_dialog(self) -> None:
        ensure_runtime_dirs()
        file_str, _ = QFileDialog.getOpenFileName(
            self, S.STU_BTN_OPEN_PROJ, str(PROJECTS_DIR), S.STU_PROJ_FILTER
        )
        if file_str:
            try:
                self.load_project_from_path(Path(file_str))
            except UserFacingError as exc:
                QMessageBox.critical(self, S.DLG_ERROR_TITLE, exc.message_tr)

    def _on_full_preview_clicked(self) -> None:
        """Sahnenin tamamını (görsel yoksa seçili arka plan rengiyle, müzik/altyazı dahil baştan sona) üretip oynatır."""
        if self._active_job is not None and not self._is_preview_job:
            QMessageBox.information(
                self,
                S.DLG_INFO_TITLE,
                S.STU_BUSY_WAIT_WARN.format(job_name="Dışa Aktarma", pct=self._current_job_pct),
            )
            return
        if not self._has_any_scene_content():
            QMessageBox.information(
                self,
                S.DLG_INFO_TITLE,
                "Sahne boş; görsel, video, hareketli sahne, müzik veya altyazı ekleyin.",
            )
            return
        preview_out = create_temp_file_path(suffix=".mp4", prefix="studio_full_prev_")
        self.start_preview_job(preview_out, max_seconds=None, auto_play=True)

    def start_preview_job(
        self,
        output_path: Path,
        max_seconds: float | None = None,
        auto_play: bool = True,
    ) -> None:
        if self._active_job is not None and not self._is_preview_job:
            QMessageBox.information(
                self,
                S.DLG_INFO_TITLE,
                S.STU_BUSY_WAIT_WARN.format(job_name="Dışa Aktarma", pct=self._current_job_pct),
            )
            return
        self._pending_auto_play = auto_play
        self._sync_subtitle_params(trigger_preview=False)
        self._sync_audio_track_params(trigger_preview=False)
        proj = self.project
        fonts = self.style_widget.custom_font_files()
        prev_h = int(self.combo_preview_quality.currentData() or 360)
        self._is_preview_job = True
        tot_est = max(self.project.total_visual_duration(), self._music_total_duration, 1.0)
        self._last_preview_duration = min(tot_est, max_seconds) if max_seconds is not None else tot_est
        self._run_job(
            lambda p, c: render_studio_preview(
                proj,
                output_path,
                max_preview_seconds=max_seconds,
                extra_fonts=fonts,
                progress_callback=p,
                cancel_check=c,
                preview_height=prev_h,
            )
        )

    def _on_export_clicked(self) -> None:
        if self._active_job is not None and not self._is_preview_job:
            QMessageBox.information(
                self,
                S.DLG_INFO_TITLE,
                S.STU_BUSY_WAIT_WARN.format(job_name="Dışa Aktarma", pct=self._current_job_pct),
            )
            return
        ensure_runtime_dirs()
        default_name = f"{self.project.name}.mp4"
        save_str, _ = QFileDialog.getSaveFileName(
            self, S.STU_DLG_EXPORT_TITLE, str(EXPORTS_DIR / default_name), S.VIDEO_SAVE_FILTER
        )
        if save_str:
            self.start_export_job(Path(save_str))

    def start_export_job(self, output_path: Path) -> None:
        if self._active_job is not None and self._is_preview_job:
            self._pending_preview_restart = False
            self._active_job.request_cancel()
            self._active_job.wait(2500)
        self._pending_preview_restart = False
        self._sync_subtitle_params(trigger_preview=False)
        self._sync_audio_track_params(trigger_preview=False)
        proj = self.project
        fonts = self.style_widget.custom_font_files()
        self._is_preview_job = False
        self._run_job(
            lambda p, c: export_studio_project(
                proj, output_path, extra_fonts=fonts, progress_callback=p, cancel_check=c
            )
        )

    def _format_eta(self, pct: int) -> str:
        elapsed = max(0.0, time.monotonic() - self._job_start_ts)
        if pct <= 0:
            return f"Hazırlanıyor... ({int(round(elapsed))} sn)"
        if pct < 100 and elapsed >= 1.5:
            eta_sec = max(1, int(round(elapsed * (100 - pct) / pct)))
            if eta_sec >= 60:
                mins, rem = divmod(eta_sec, 60)
                return f"Tahmini kalan: ~{mins} dk {rem:02d} sn (Geçen: {int(round(elapsed))} sn)"
            return f"Tahmini kalan: ~{eta_sec} sn (Geçen: {int(round(elapsed))} sn)"
        return f"Geçen: {int(round(elapsed))} sn"

    def _on_job_tick(self) -> None:
        if self._active_job is not None:
            self._on_job_progress(self._current_job_pct)
        else:
            self._job_tick_timer.stop()

    def _on_job_progress(self, pct: int) -> None:
        self._current_job_pct = pct
        eta_txt = self._format_eta(pct)
        self._progress.setValue(pct)
        self._progress.setFormat(f"%{pct}  —  {eta_txt}")
        if not self._is_preview_job:
            self._lbl_status.setText(S.STU_EXPORT_LOCKED_HINT.format(pct=pct, eta=eta_txt))
        else:
            self._lbl_status.setText(f"⏳ Sahne önizlemesi güncelleniyor... %{pct} ({eta_txt})")

    def _run_job(self, task_fn) -> None:
        # Mevcut yüklü önizlemeyi siyah ekrana düşürüp yanıp söndürme: yeni önizleme hazır olunca değiştirilir.
        self._job_start_ts = time.monotonic()
        self._current_job_pct = 0
        self._set_busy(True)
        self._job_tick_timer.start()
        job = BackgroundJob(task_fn, self)
        job.progress_changed.connect(self._on_job_progress)
        job.completed.connect(self._on_job_completed)
        job.failed.connect(self._on_job_failed)
        job.cancelled.connect(self._on_job_cancelled)
        self._active_job = job
        job.start()

    def _on_cancel_clicked(self) -> None:
        self._pending_preview_restart = False
        if self._active_job is not None:
            self._active_job.request_cancel()

    def _on_job_completed(self, result_path: object) -> None:
        self._job_tick_timer.stop()
        self._active_job = None
        self._set_busy(False)
        if isinstance(result_path, Path):
            self._scene_dirty = False
            self._lbl_status.setText(S.STATUS_COMPLETED.format(path=result_path))
            if self._is_preview_job:
                self._player.load_media(result_path, known_duration_sec=self._last_preview_duration)
                seek_target = self._pending_seek_sec
                self._pending_seek_sec = None
                if seek_target is not None and seek_target > 0.05:
                    self._player.seek_to_seconds(seek_target)
                should_play = self._pending_auto_play
                self._pending_auto_play = False
                if should_play:
                    self._player.toggle_play_pause()
                if self._pending_preview_restart:
                    self._pending_preview_restart = False
                    self._on_auto_preview_timer()
            else:
                self._last_exported_video = result_path
                self._player.load_media(
                    result_path,
                    known_duration_sec=max(self.project.total_visual_duration(), self._music_total_duration),
                )

    def _on_job_failed(self, message_tr: str, _detail: str) -> None:
        self._job_tick_timer.stop()
        self._active_job = None
        self._pending_preview_restart = False
        self._set_busy(False)
        self._lbl_status.setText(message_tr)
        QMessageBox.critical(self, S.DLG_ERROR_TITLE, message_tr)

    def _on_job_cancelled(self) -> None:
        self._job_tick_timer.stop()
        self._active_job = None
        self._set_busy(False)
        self._progress.setValue(0)
        self._lbl_status.setText(S.STATUS_CANCELLED)
        if self._pending_preview_restart:
            self._pending_preview_restart = False
            self._on_auto_preview_timer()

    def _refresh_all_views(self) -> None:
        self.edit_proj_name.setText(self.project.name)
        res_tuple = tuple(self.project.settings.resolution[:2])
        for preset, wh in RESOLUTION_PRESETS.items():
            if wh == res_tuple:
                self.combo_res.setCurrentText(preset)
                self._btn_export.setText(S.STU_BTN_EXPORT_VIDEO_FMT.format(res=preset))
                break
        fill_idx = self.combo_fill_mode.findData(getattr(self.project.settings, "fill_mode", "contain"))
        if fill_idx >= 0:
            self.combo_fill_mode.blockSignals(True)
            self.combo_fill_mode.setCurrentIndex(fill_idx)
            self.combo_fill_mode.blockSignals(False)
        self.btn_bg_color.setText(f"{S.STU_BTN_BG_COLOR} ({self.project.settings.background_color})")
        if self.project.subtitle_styles:
            self.style_widget.apply_style(self.project.subtitle_styles[0])
        self._refresh_media_pool_widget()
        self._refresh_audio_view()
        self._refresh_subtitle_view()
        self._refresh_visual_table()

    def _refresh_visual_table(self, select_row: int = -1) -> None:
        self._scene_dirty = True
        self.visual_table.setRowCount(0)

        for _idx, clip in enumerate(self.project.tracks.visual, start=1):
            asset = self.project.get_asset(clip.asset_id)
            is_preset = asset is not None and (
                asset.type == "preset" or asset.path.startswith(PRESET_PREFIX)
            )
            if is_preset and asset is not None:
                name = PROCEDURAL_PRESETS.get(asset.path, {}).get("title", asset.path)
                a_type = "Hareketli Sahne"
            else:
                name = Path(asset.path).name if asset else clip.asset_id
                a_type = "Video" if (asset is not None and asset.type == "video") else "Görsel"
            is_video = asset is not None and asset.type == "video"
            dur_txt = f"{seconds_to_clock_text(clip.duration)} ({clip.duration:.2f} sn)"
            trim_txt = f"{clip.trim_in:.2f} sn"
            zoom_txt = "Açık" if clip.zoom else "Kapalı"
            is_muted = getattr(clip, "muted", True)
            if is_video:
                aud_txt = S.STU_AUDIO_MUTED if is_muted else S.STU_AUDIO_UNMUTED
            else:
                aud_txt = S.STU_AUDIO_IMAGE_NA

            if clip.transition_out and clip.transition_out.type != "none":
                tr_label = TRANSITION_CODE_TO_TR.get(clip.transition_out.type, clip.transition_out.type)
                tr_txt = f"{tr_label} ({clip.transition_out.duration:.1f} sn)"
            else:
                tr_txt = "Yok"

            row = self.visual_table.rowCount()
            self.visual_table.insertRow(row)
            for col_i, val in enumerate((a_type, name, dur_txt, trim_txt, zoom_txt, aud_txt, tr_txt)):
                self.visual_table.setItem(row, col_i, QTableWidgetItem(val))

        if 0 <= select_row < self.visual_table.rowCount():
            self.visual_table.selectRow(select_row)
            self._on_visual_row_selected(select_row, 0)
        elif self.visual_table.rowCount() > 0 and self.visual_table.currentRow() < 0:
            self.visual_table.selectRow(0)
            self._on_visual_row_selected(0, 0)

        self._player.set_play_button_enabled(self._has_any_scene_content())

        vis_dur = self.project.total_visual_duration()
        aud_dur = self._music_total_duration
        tot_dur = max(vis_dur, aud_dur)
        self.lbl_visual_summary.setText(
            S.STU_LBL_TOTAL_VISUAL.format(
                v_clock=seconds_to_clock_text(vis_dur),
                v_sec=vis_dur,
                a_clock=seconds_to_clock_text(aud_dur),
                a_sec=aud_dur,
                t_clock=seconds_to_clock_text(tot_dur),
                t_sec=tot_dur,
                count=len(self.project.tracks.visual),
            )
        )
        self.timeline_widget.sync_from_project(
            self.project, self._music_total_duration, self.visual_table.currentRow()
        )

    def _refresh_audio_view(self) -> None:
        if not self.project.tracks.audio:
            self.lbl_music_info.setText(S.STU_NO_MUSIC)
            self._music_total_duration = 0.0
            return
        ac = self.project.tracks.audio[0]
        asset = self.project.get_asset(ac.asset_id)
        if asset and Path(asset.path).exists():
            p = Path(asset.path)
            try:
                self._music_total_duration = probe_media(p).duration
            except UserFacingError:
                self._music_total_duration = 0.0
            self.lbl_music_info.setText(
                S.STU_MUSIC_INFO.format(
                    name=p.name,
                    clock=seconds_to_clock_text(self._music_total_duration),
                    seconds=self._music_total_duration,
                )
            )
        else:
            self.lbl_music_info.setText(S.STU_NO_MUSIC)
        self.spin_music_trim.blockSignals(True)
        self.spin_music_vol.blockSignals(True)
        self.spin_music_trim.setValue(ac.trim_in)
        self.spin_music_vol.setValue(ac.volume)
        self.spin_music_trim.blockSignals(False)
        self.spin_music_vol.blockSignals(False)

    def _refresh_subtitle_view(self) -> None:
        if not self.project.tracks.subtitle:
            self.lbl_sub_info.setText(S.STU_NO_SUB)
            return
        sc = self.project.tracks.subtitle[0]
        asset = self.project.get_asset(sc.asset_id)
        name = Path(asset.path).name if asset else sc.asset_id
        self.lbl_sub_info.setText(f"Altyazı: {name}")
        self.spin_sub_offset.blockSignals(True)
        self.spin_sub_offset.setValue(sc.offset)
        self.spin_sub_offset.blockSignals(False)

    def _set_busy(self, busy: bool) -> None:
        self._btn_preview_full.setEnabled(not busy)
        self._btn_export.setEnabled(not busy)
        self._btn_cancel.setEnabled(busy)

        # Dışa aktarma (Export) sürerken proje bütünlüğü için düzenleme kontrollerini kilitle
        lock_edits = bool(busy and not self._is_preview_job)
        self._left_clipchamp_panel.setEnabled(not lock_edits)
        self.timeline_widget.setEnabled(not lock_edits)
        self._classic_tabs.setEnabled(not lock_edits)
        self.btn_reset_proj.setEnabled(not lock_edits)
        self.btn_open_proj.setEnabled(not lock_edits)
        self.combo_res.setEnabled(not lock_edits)
        self.combo_fill_mode.setEnabled(not lock_edits)
        self.combo_preview_quality.setEnabled(not busy)
        self.btn_bg_color.setEnabled(not lock_edits)

        if busy:
            self._progress.setValue(0)
            self._progress.setFormat("Hazırlanıyor... %0")
            self._lbl_status.setText(
                S.STU_EXPORT_LOCKED_HINT.format(pct=0, eta="Hazırlanıyor...")
                if lock_edits
                else "⏳ Sahne önizlemesi güncelleniyor... %0"
            )
        else:
            self._progress.setFormat("%p%")
