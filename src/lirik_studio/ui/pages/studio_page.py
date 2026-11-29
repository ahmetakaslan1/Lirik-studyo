"""Çok Kanallı Stüdyo arayüz sayfası (STU-01..09, PRJ-01, ANA-02).

İki görünüm modunu aynı proje verisi üzerinde sunar:
- Görünüm 1 (Klasik Liste / Kolay Mod): 3 katmanı sekmeli tablolarla kolayca yönetir.
- Görünüm 2 (Clipchamp Tarzı Görsel Zaman Çizelgesi Modu): Solda Medyam ve Türkçe
  Geçişler paneli, sağ üstte video oynatıcı, altta 3 katmanlı sürükle-kırp zaman çizelgesi.
Ayrıca "Tam Videoyu Önizle (Baştan Sona)" ve "10 sn Hızlı Test" seçeneklerini birlikte sunar.
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QMimeData, Qt
from PySide6.QtGui import QColor, QDrag, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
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
from lirik_studio.modules.audio_cutter import SUPPORTED_INPUT_AUDIO_EXTS
from lirik_studio.modules.studio_export import export_studio_project, render_studio_preview
from lirik_studio.modules.subtitles import SUPPORTED_SUBTITLE_EXTS
from lirik_studio.project.models import (
    IMAGE_EXTENSIONS,
    RESOLUTION_PRESETS,
    StudioProject,
    TransitionSpec,
    VIDEO_EXTENSIONS,
)
from lirik_studio.project.storage import load_project, save_project
from lirik_studio.ui import strings_tr as S
from lirik_studio.ui.widgets.media_player_widget import MediaPlayerWidget
from lirik_studio.ui.widgets.studio_timeline_widget import (
    TRANSITION_MIME,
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


class _AdaptiveStackedWidget(QStackedWidget):
    """Yalnızca aktif görünümün boyutunu temel alır; gizli sekme pencereyi taşırmaz."""

    def sizeHint(self):  # noqa: N802
        cur = self.currentWidget()
        return cur.sizeHint() if cur is not None else super().sizeHint()

    def minimumSizeHint(self):  # noqa: N802
        cur = self.currentWidget()
        return cur.minimumSizeHint() if cur is not None else super().minimumSizeHint()


class _DraggableTransitionListWidget(QListWidget):
    """Sol paneldeki geçiş kartlarının zaman çizelgesine sürüklenip bırakılmasını sağlar."""

    def startDrag(self, _supported_actions) -> None:  # noqa: N802
        item = self.currentItem()
        if item is None:
            return
        code = str(item.data(256) or "fade")
        mime = QMimeData()
        mime.setData(TRANSITION_MIME, code.encode("utf-8"))
        drag = QDrag(self)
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
        self._shortcuts: dict[str, QShortcut] = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 6, 16, 8)
        root.setSpacing(5)

        # Başlık, Proje Dosyası ve Görünüm Değiştirme Satırı
        header_row = QHBoxLayout()
        title_lbl = QLabel(S.STU_PAGE_TITLE, self)
        title_lbl.setMinimumWidth(120)
        title_lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        title_lbl.setStyleSheet("font-size: 18px; font-weight: bold; color: #f8fafc;")
        header_row.addWidget(title_lbl, stretch=1)

        self.btn_save_proj = QPushButton(S.STU_BTN_SAVE_PROJ, self)
        self.btn_open_proj = QPushButton(S.STU_BTN_OPEN_PROJ, self)
        self.btn_save_proj.clicked.connect(self._on_save_project_dialog)
        self.btn_open_proj.clicked.connect(self._on_open_project_dialog)
        header_row.addWidget(self.btn_save_proj)
        header_row.addWidget(self.btn_open_proj)

        self.btn_toggle_view_mode = QPushButton(S.STU_BTN_SWITCH_TO_CLASSIC, self)
        self.btn_toggle_view_mode.setStyleSheet(
            "background-color: #7c3aed; color: #ffffff; font-weight: bold; "
            "font-size: 12px; padding: 6px 12px; border-radius: 8px;"
        )
        self.btn_toggle_view_mode.clicked.connect(self.toggle_view_mode)
        header_row.addWidget(self.btn_toggle_view_mode)
        root.addLayout(header_row)

        # Üst proje ayarları çubuğu
        root.addLayout(self._build_project_bar())

        # Üst kısım: Sol panel (Görünüm 2'de görünür) + Sağda Video Oynatıcı
        top_splitter = QSplitter(self)
        top_splitter.setMinimumHeight(155)
        top_splitter.setMaximumHeight(178)
        self._left_clipchamp_panel = self._build_clipchamp_left_panel()
        top_splitter.addWidget(self._left_clipchamp_panel)

        self._player = MediaPlayerWidget(show_video=True, parent=self)
        self._player.set_before_play_hook(self._on_player_before_play)
        top_splitter.addWidget(self._player)
        top_splitter.setStretchFactor(0, 0)
        top_splitter.setStretchFactor(1, 1)
        root.addWidget(top_splitter)

        # Alt kısım: Görünüm 1 (Klasik 3 Sekmeli Liste) ve Görünüm 2 (Görsel Zaman Çizelgesi — Varsayılan)
        self.view_stack = _AdaptiveStackedWidget(self)
        self._classic_tabs = QTabWidget(self)
        self._classic_tabs.addTab(self._build_visual_tab(), S.STU_TAB_VISUAL)
        self._classic_tabs.addTab(self._build_audio_tab(), S.STU_TAB_AUDIO)
        self._classic_tabs.addTab(self._build_subtitle_tab(), S.STU_TAB_SUBTITLE)

        self._classic_scroll = QScrollArea(self)
        self._classic_scroll.setWidgetResizable(True)
        self._classic_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._classic_scroll.setWidget(self._classic_tabs)
        self._classic_scroll.setMinimumSize(300, 170)

        self.timeline_widget = StudioTimelineWidget(self)
        self.view_stack.addWidget(self._classic_scroll)
        self.view_stack.addWidget(self.timeline_widget)
        root.addWidget(self.view_stack, stretch=1)

        # Alt önizleme (Tam Sahne), dışa aktarma/indirme ve ilerleme satırı
        act_row = QHBoxLayout()
        self._btn_preview_full = QPushButton(S.STU_BTN_PREVIEW_FULL, self)
        self._btn_preview_full.setStyleSheet(
            "background-color: #0284c7; color: #ffffff; font-weight: bold; padding: 7px 16px;"
        )
        self._btn_export = QPushButton(S.STU_BTN_EXPORT_VIDEO, self)
        self._btn_export.setStyleSheet(
            "background-color: #16a34a; color: #ffffff; font-weight: bold; padding: 7px 18px;"
        )
        self._btn_cancel = QPushButton(S.BTN_CANCEL, self)
        self._btn_cancel.setEnabled(False)

        act_row.addWidget(self._btn_preview_full)
        act_row.addWidget(self._btn_export)
        act_row.addWidget(self._btn_cancel)
        act_row.addStretch(1)
        root.addLayout(act_row)

        self._progress = QProgressBar(self)
        self._progress.setRange(0, 100)
        self._progress.setValue(0)
        self._progress.setMaximumHeight(14)
        root.addWidget(self._progress)

        self._lbl_status = QLabel(S.STATUS_READY, self)
        self._lbl_status.setMinimumWidth(120)
        self._lbl_status.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self._lbl_status.setStyleSheet("color: #94a3b8; font-size: 12px;")
        root.addWidget(self._lbl_status)

        self._btn_preview_full.clicked.connect(self._on_full_preview_clicked)
        self._btn_export.clicked.connect(self._on_export_clicked)
        self._btn_cancel.clicked.connect(self._on_cancel_clicked)

        # Zaman çizelgesi sinyalleri
        self.timeline_widget.clip_selected.connect(self._on_timeline_clip_selected)
        self.timeline_widget.transition_badge_clicked.connect(self._on_timeline_transition_badge_clicked)
        self.timeline_widget.transition_dropped.connect(self._on_timeline_transition_dropped)
        self.timeline_widget.project_modified.connect(self._refresh_visual_table)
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
        is_timeline = mode_index == 1
        self.view_stack.setCurrentIndex(1 if is_timeline else 0)
        self._left_clipchamp_panel.setVisible(is_timeline)
        self._classic_scroll.setSizePolicy(
            QSizePolicy.Policy.Ignored if is_timeline else QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Ignored if is_timeline else QSizePolicy.Policy.Expanding,
        )
        self.timeline_widget.setSizePolicy(
            QSizePolicy.Policy.Expanding if is_timeline else QSizePolicy.Policy.Ignored,
            QSizePolicy.Policy.Expanding if is_timeline else QSizePolicy.Policy.Ignored,
        )
        self.view_stack.updateGeometry()
        if is_timeline:
            self.btn_toggle_view_mode.setText(S.STU_BTN_SWITCH_TO_CLASSIC)
            self.timeline_widget.sync_from_project(
                self.project, self._music_total_duration, self.visual_table.currentRow()
            )
        else:
            self.btn_toggle_view_mode.setText(S.STU_BTN_SWITCH_TO_TIMELINE)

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

    def _mark_scene_dirty(self) -> None:
        """Sahne bileşeni değiştiğinde önceki önbellek önizlemesini geçersiz kılar."""
        self._scene_dirty = True
        if self._active_job is None and self.project.tracks.visual:
            self._lbl_status.setText(S.STU_STATUS_SCENE_DIRTY)

    def _on_player_before_play(self) -> bool:
        """Sahne değiştiyse Oynat düğmesine basıldığında otomatik olarak tüm sahnenin önizlemesini üretir."""
        if self._scene_dirty and self.project.tracks.visual and self._active_job is None:
            self._on_full_preview_clicked()
            return True
        return False

    def _build_clipchamp_left_panel(self) -> QTabWidget:
        panel = QTabWidget(self)
        panel.setMinimumWidth(315)
        panel.setMaximumWidth(385)

        # Sekme 1: Medyam
        media_tab = QWidget(panel)
        m_layout = QVBoxLayout(media_tab)
        m_layout.setContentsMargins(8, 8, 8, 8)
        m_layout.setSpacing(6)
        btn_import_all = QPushButton(S.STU_TL_BTN_IMPORT_ALL, media_tab)
        btn_import_all.setStyleSheet(
            "background-color: #7c3aed; color: #ffffff; font-weight: bold; padding: 7px 10px;"
        )
        btn_import_all.clicked.connect(self._on_import_any_media_dialog)
        m_layout.addWidget(btn_import_all)

        self._tl_media_list = QListWidget(media_tab)
        self._tl_media_list.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self._tl_media_list.setDefaultDropAction(Qt.DropAction.MoveAction)
        self._tl_media_list.currentRowChanged.connect(self._on_tl_media_row_changed)
        self._tl_media_list.model().rowsMoved.connect(self._on_tl_media_rows_moved)
        m_layout.addWidget(self._tl_media_list, stretch=1)

        order_row = QHBoxLayout()
        self.btn_tl_up = QPushButton(S.BTN_MOVE_UP, media_tab)
        self.btn_tl_up.clicked.connect(self._move_visual_up)
        self.btn_tl_down = QPushButton(S.BTN_MOVE_DOWN, media_tab)
        self.btn_tl_down.clicked.connect(self._move_visual_down)
        self.btn_tl_mute = QPushButton(S.STU_BTN_TOGGLE_MUTE, media_tab)
        self.btn_tl_mute.clicked.connect(self.toggle_selected_visual_mute)
        order_row.addWidget(self.btn_tl_up)
        order_row.addWidget(self.btn_tl_down)
        order_row.addWidget(self.btn_tl_mute)
        m_layout.addLayout(order_row)

        m_btns = QHBoxLayout()
        btn_fit = QPushButton(S.STU_BTN_FIT_TO_AUDIO, media_tab)
        btn_fit.clicked.connect(self.fit_visual_durations_to_audio)
        btn_del = QPushButton(S.BTN_REMOVE_SELECTED, media_tab)
        btn_del.clicked.connect(self._remove_selected_visual)
        m_btns.addWidget(btn_fit)
        m_btns.addWidget(btn_del)
        m_layout.addLayout(m_btns)
        panel.addTab(media_tab, S.STU_TL_TAB_MEDIA)

        # Sekme 2: Geçişler (Clipchamp tarzı Türkçe geçiş kartları + Süre ayarı + Sürükle-Bırak)
        tr_tab = QWidget(panel)
        t_layout = QVBoxLayout(tr_tab)
        t_layout.setContentsMargins(8, 8, 8, 8)
        t_layout.setSpacing(6)

        hint_tr = QLabel(S.STU_TL_HINT_TRANS_DRAG, tr_tab)
        hint_tr.setWordWrap(True)
        hint_tr.setStyleSheet("color: #94a3b8; font-size: 11px;")
        t_layout.addWidget(hint_tr)

        self._tl_transitions_list = _DraggableTransitionListWidget(tr_tab)
        self._tl_transitions_list.setDragEnabled(True)
        for label_tr, code in TRANSITION_CHOICES_TR:
            item = QListWidgetItem(label_tr)
            item.setData(256, code)
            item.setData(Qt.ItemDataRole.UserRole, code)
            self._tl_transitions_list.addItem(item)
        self._tl_transitions_list.setCurrentRow(0)
        self._tl_transitions_list.itemClicked.connect(self._on_tl_transition_card_clicked)
        t_layout.addWidget(self._tl_transitions_list, stretch=1)

        dur_row = QHBoxLayout()
        dur_row.addWidget(QLabel(S.STU_LBL_TRANS_DUR, tr_tab))
        self._tl_trans_dur = QDoubleSpinBox(tr_tab)
        self._tl_trans_dur.setRange(0.0, 10.0)
        self._tl_trans_dur.setSingleStep(0.5)
        self._tl_trans_dur.setDecimals(1)
        self._tl_trans_dur.setValue(1.0)
        self._tl_trans_dur.setSuffix(S.TIME_SUFFIX_SECONDS)
        self._tl_trans_dur.valueChanged.connect(self._on_tl_trans_dur_changed)
        dur_row.addWidget(self._tl_trans_dur)

        for preset_sec in (0.5, 1.0, 2.0, 3.0, 5.0):
            p_btn = QPushButton(f"{preset_sec:g}s", tr_tab)
            p_btn.setMaximumWidth(36)
            p_btn.setStyleSheet("padding: 3px 4px; font-size: 11px;")
            p_btn.clicked.connect(lambda _c=False, v=preset_sec: self._tl_trans_dur.setValue(v))
            dur_row.addWidget(p_btn)
        t_layout.addLayout(dur_row)

        tr_btns = QHBoxLayout()
        btn_tr_one = QPushButton(S.STU_BTN_APPLY_CLIP, tr_tab)
        btn_tr_one.clicked.connect(self._on_tl_apply_transition_selected)
        btn_tr_all = QPushButton(S.STU_BTN_APPLY_TRANS_ALL, tr_tab)
        btn_tr_all.clicked.connect(self._on_tl_apply_transition_all)
        tr_btns.addWidget(btn_tr_one)
        tr_btns.addWidget(btn_tr_all)
        t_layout.addLayout(tr_btns)
        panel.addTab(tr_tab, S.STU_TL_TAB_TRANSITIONS)
        return panel

    def _build_project_bar(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.addWidget(QLabel(S.STU_LBL_PROJECT_NAME, self))
        self.edit_proj_name = QLineEdit(S.STU_DEFAULT_PROJECT_NAME, self)
        self.edit_proj_name.setMaximumWidth(150)
        self.edit_proj_name.textChanged.connect(self._on_proj_name_changed)
        row.addWidget(self.edit_proj_name)

        row.addSpacing(6)
        row.addWidget(QLabel(S.STU_LBL_RESOLUTION, self))
        self.combo_res = QComboBox(self)
        self.combo_res.addItems(["1080p", "720p", "4K"])
        self.combo_res.currentTextChanged.connect(self._on_resolution_changed)
        row.addWidget(self.combo_res)

        row.addSpacing(6)
        row.addWidget(QLabel(S.STU_LBL_SCALE_MODE, self))
        self.combo_scale_mode = QComboBox(self)
        self.combo_scale_mode.addItem(S.STU_SCALE_FIT, "fit")
        self.combo_scale_mode.addItem(S.STU_SCALE_FILL, "fill")
        self.combo_scale_mode.currentIndexChanged.connect(self._on_scale_mode_changed)
        row.addWidget(self.combo_scale_mode)

        self.btn_bg_color = QPushButton(f"{S.STU_BTN_BG_COLOR} (#000000)", self)
        self.btn_bg_color.clicked.connect(self._on_pick_bg_color)
        row.addWidget(self.btn_bg_color)
        row.addStretch(1)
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

        row1 = QHBoxLayout()
        btn_sel = QPushButton(S.STU_BTN_SELECT_SUB, tab)
        btn_clr = QPushButton(S.STU_BTN_CLEAR_SUB, tab)
        self.lbl_sub_info = QLabel(S.STU_NO_SUB, tab)
        self.lbl_sub_info.setStyleSheet("color: #cbd5e1;")
        row1.addWidget(btn_sel)
        row1.addWidget(btn_clr)
        row1.addWidget(self.lbl_sub_info, stretch=1)

        row1.addWidget(QLabel(S.STU_LBL_SUB_OFFSET, tab))
        self.spin_sub_offset = QDoubleSpinBox(tab)
        self.spin_sub_offset.setRange(-300.0, 300.0)
        self.spin_sub_offset.setDecimals(2)
        self.spin_sub_offset.setSingleStep(0.2)
        self.spin_sub_offset.setSuffix(S.TIME_SUFFIX_SECONDS)
        row1.addWidget(self.spin_sub_offset)
        layout.addLayout(row1)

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

    def _on_tl_media_rows_moved(
        self, _parent, start: int, end: int, _dest, destination_row: int
    ) -> None:
        """Soldaki Medyam listesinden sürükle-bırak ile sıra değiştiğinde proje kliplerini günceller."""
        if self._syncing_selection or start != end:
            return
        clips = self.project.tracks.visual
        if not (0 <= start < len(clips)):
            return
        target = destination_row if destination_row <= start else destination_row - 1
        target = max(0, min(len(clips) - 1, target))
        if target == start:
            return
        clip = clips.pop(start)
        clips.insert(target, clip)
        self._mark_scene_dirty()
        self._refresh_visual_table(select_row=target)

    def _on_tl_trans_dur_changed(self, value: float) -> None:
        if self._syncing_selection:
            return
        self.spin_trans_dur.setValue(value)
        row = self._current_selected_visual_row()
        clips = self.project.tracks.visual
        if 0 <= row < len(clips):
            clip = clips[row]
            t_type = self._selected_transition_code()
            clip.transition_out = (
                TransitionSpec(type=t_type, duration=round(value, 2))
                if t_type != "none" and value > 0
                else None
            )
            self._mark_scene_dirty()
            self._refresh_visual_table(select_row=row)

    def _on_timeline_transition_dropped(self, clip_idx: int, code: str) -> None:
        """Sol panelden zaman çizelgesi üzerine sürüklenen geçişi ilgili klip arasına anında uygular."""
        clips = self.project.tracks.visual
        if not (0 <= clip_idx < len(clips)):
            return
        self._on_timeline_clip_selected(clip_idx)
        self._set_combo_transition_by_code(code)
        dur = round(max(0.2, self._tl_trans_dur.value()), 2)
        if code == "none":
            clips[clip_idx].transition_out = None
        else:
            clips[clip_idx].transition_out = TransitionSpec(type=code, duration=dur)
        self._mark_scene_dirty()
        self._refresh_visual_table(select_row=clip_idx)

    def _on_tl_media_row_changed(self, row: int) -> None:
        if self._syncing_selection:
            return
        if 0 <= row < self.visual_table.rowCount():
            self._syncing_selection = True
            try:
                self.visual_table.selectRow(row)
                self._on_visual_row_selected(row, 0)
            finally:
                self._syncing_selection = False

    def _on_timeline_clip_selected(self, row: int) -> None:
        if self._syncing_selection:
            return
        if 0 <= row < self.visual_table.rowCount():
            self._syncing_selection = True
            try:
                self.visual_table.selectRow(row)
                self._tl_media_list.setCurrentRow(row)
                self._on_visual_row_selected(row, 0)
            finally:
                self._syncing_selection = False

    def _on_timeline_transition_badge_clicked(self, row: int) -> None:
        self._on_timeline_clip_selected(row)
        self._left_clipchamp_panel.setCurrentIndex(1)

    def _on_tl_transition_card_clicked(self, item: QListWidgetItem) -> None:
        code = str(item.data(256) or "fade")
        self._set_combo_transition_by_code(code)
        if code != "none" and self._tl_trans_dur.value() <= 0:
            self._tl_trans_dur.setValue(1.0)
            self.spin_trans_dur.setValue(1.0)
        else:
            self.spin_trans_dur.setValue(self._tl_trans_dur.value())
        self._apply_clip_edits()

    def _on_tl_apply_transition_selected(self) -> None:
        cur = self._tl_transitions_list.currentItem()
        if cur is not None:
            code = str(cur.data(256) or "fade")
            self._set_combo_transition_by_code(code)
            if code != "none" and self._tl_trans_dur.value() <= 0:
                self._tl_trans_dur.setValue(1.0)
        self.spin_trans_dur.setValue(self._tl_trans_dur.value())
        self._apply_clip_edits()

    def _on_tl_apply_transition_all(self) -> None:
        cur = self._tl_transitions_list.currentItem()
        if cur is not None:
            code = str(cur.data(256) or "fade")
            self._set_combo_transition_by_code(code)
            if code != "none" and self._tl_trans_dur.value() <= 0:
                self._tl_trans_dur.setValue(1.0)
        self.spin_trans_dur.setValue(self._tl_trans_dur.value())
        self._apply_transition_to_all()

    def start_new_project(self) -> None:
        self.project = StudioProject(name=S.STU_DEFAULT_PROJECT_NAME)
        self._current_project_path = None
        self._music_total_duration = 0.0
        self._refresh_all_views()

    def load_project_from_path(self, path: Path) -> list[Path]:
        proj, missing = load_project(path)
        self.project = proj
        self._current_project_path = path
        self._refresh_all_views()
        if missing:
            files_txt = "\n".join(str(p) for p in missing)
            QMessageBox.warning(self, S.DLG_WARN_TITLE, S.PRJ_MSG_MISSING_FILES.format(files=files_txt))
        return missing

    def save_project_to_path(self, path: Path) -> Path:
        self._sync_subtitle_params()
        self._sync_audio_track_params()
        saved = save_project(self.project, path)
        self._current_project_path = saved
        self._lbl_status.setText(S.STATUS_COMPLETED.format(path=saved))
        return saved

    def add_visual_files(self, paths: list[Path]) -> None:
        for p in paths:
            if not p.exists():
                continue
            dur = 5.0
            if p.suffix.lower() in VIDEO_EXTENSIONS:
                try:
                    info = probe_media(p)
                    if info.duration > 0:
                        dur = round(info.duration, 2)
                except UserFacingError:
                    pass
            self.project.add_visual_clip(p, duration=dur)
        self._scene_dirty = True
        self._refresh_visual_table(select_row=max(0, len(self.project.tracks.visual) - 1))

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
        self.project.set_audio_track(path, trim_in=0.0, volume=1.0)
        self._refresh_audio_view()
        self._refresh_visual_table(select_row=self.visual_table.currentRow())

    def add_subtitle_from_shortcut(self, path: Path) -> None:
        if not path.exists():
            return
        self.project.set_subtitle_track(path, offset=0.0, style=self.style_widget.current_style())
        self._mark_scene_dirty()
        self._refresh_subtitle_view()
        self.timeline_widget.sync_from_project(
            self.project, self._music_total_duration, self.visual_table.currentRow()
        )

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

    def _on_proj_name_changed(self, text: str) -> None:
        self.project.name = text.strip() or S.STU_DEFAULT_PROJECT_NAME

    def _on_resolution_changed(self, preset: str) -> None:
        w, h = RESOLUTION_PRESETS.get(preset, (1920, 1080))
        self.project.settings.resolution = [w, h]
        self._btn_export.setText(S.STU_BTN_EXPORT_FMT.format(res=preset))
        self._mark_scene_dirty()

    def _on_scale_mode_changed(self) -> None:
        mode = str(self.combo_scale_mode.currentData() or "fit")
        self.project.settings.scale_mode = mode
        self._mark_scene_dirty()

    def _on_pick_bg_color(self) -> None:
        col = QColorDialog.getColor(QColor(self.project.settings.background_color), self, S.STU_BTN_BG_COLOR)
        if col.isValid():
            hex_c = col.name().upper()
            self.project.settings.background_color = hex_c
            self.btn_bg_color.setText(f"{S.STU_BTN_BG_COLOR} ({hex_c})")
            self._mark_scene_dirty()
            self.timeline_widget.sync_from_project(
                self.project, self._music_total_duration, self._current_selected_visual_row()
            )

    def _on_add_visuals_dialog(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(self, S.STU_BTN_ADD_VISUALS, "", S.STU_VISUAL_FILTER)
        if files:
            self.add_visual_files([Path(f) for f in files])

    def _current_selected_visual_row(self) -> int:
        row = self.visual_table.currentRow()
        if row < 0:
            row = self._tl_media_list.currentRow()
        return row

    def _move_visual_up(self) -> None:
        row = self._current_selected_visual_row()
        clips = self.project.tracks.visual
        if row > 0:
            clips[row - 1], clips[row] = clips[row], clips[row - 1]
            self._scene_dirty = True
            self._refresh_visual_table(select_row=row - 1)

    def _move_visual_down(self) -> None:
        row = self._current_selected_visual_row()
        clips = self.project.tracks.visual
        if 0 <= row < len(clips) - 1:
            clips[row + 1], clips[row] = clips[row], clips[row + 1]
            self._scene_dirty = True
            self._refresh_visual_table(select_row=row + 1)

    def _remove_selected_visual(self) -> None:
        row = self._current_selected_visual_row()
        clips = self.project.tracks.visual
        if 0 <= row < len(clips):
            clips.pop(row)
            self._scene_dirty = True
            self._refresh_visual_table(select_row=min(row, len(clips) - 1))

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

    def _on_visual_row_selected(self, row: int, _col: int) -> None:
        clips = self.project.tracks.visual
        if not (0 <= row < len(clips)):
            return
        clip = clips[row]
        self.spin_clip_dur.setValue(clip.duration)
        self.spin_clip_trim.setValue(clip.trim_in)
        self.chk_clip_zoom.setChecked(clip.zoom)
        self.chk_clip_mute.setChecked(getattr(clip, "muted", True))
        if clip.transition_out:
            self._set_combo_transition_by_code(clip.transition_out.type)
            self.spin_trans_dur.setValue(clip.transition_out.duration)
            if not self._syncing_selection:
                self._syncing_selection = True
                try:
                    self._tl_trans_dur.setValue(clip.transition_out.duration)
                    for i in range(self._tl_transitions_list.count()):
                        it = self._tl_transitions_list.item(i)
                        if it and it.data(256) == clip.transition_out.type:
                            self._tl_transitions_list.setCurrentRow(i)
                            break
                finally:
                    self._syncing_selection = False
        else:
            self._set_combo_transition_by_code("none")
            self.spin_trans_dur.setValue(0.0)
            if not self._syncing_selection:
                self._syncing_selection = True
                try:
                    self._tl_trans_dur.setValue(0.0)
                    for i in range(self._tl_transitions_list.count()):
                        it = self._tl_transitions_list.item(i)
                        if it and it.data(256) == "none":
                            self._tl_transitions_list.setCurrentRow(i)
                            break
                finally:
                    self._syncing_selection = False
        if not self._syncing_selection:
            self._syncing_selection = True
            try:
                self._tl_media_list.setCurrentRow(row)
            finally:
                self._syncing_selection = False
        self.timeline_widget.sync_from_project(self.project, self._music_total_duration, row)

    def _apply_clip_edits(self) -> None:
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

    def _apply_transition_to_all(self) -> None:
        t_type = self._selected_transition_code()
        t_dur = round(self._tl_trans_dur.value() if self.view_stack.currentIndex() == 1 else self.spin_trans_dur.value(), 2)
        if t_type != "none" and t_dur <= 0:
            t_dur = 1.0
            self.spin_trans_dur.setValue(1.0)
            self._tl_trans_dur.setValue(1.0)
        for clip in self.project.tracks.visual:
            clip.transition_out = (
                TransitionSpec(type=t_type, duration=t_dur)
                if t_type != "none" and t_dur > 0
                else None
            )
        self._mark_scene_dirty()
        self._refresh_visual_table(select_row=self._current_selected_visual_row())

    def _on_select_music_dialog(self) -> None:
        file_str, _ = QFileDialog.getOpenFileName(self, S.STU_BTN_SELECT_MUSIC, "", S.AUDIO_FILE_FILTER)
        if file_str:
            self.add_audio_from_shortcut(Path(file_str))

    def _clear_music(self) -> None:
        self.project.tracks.audio.clear()
        self._music_total_duration = 0.0
        self._mark_scene_dirty()
        self._refresh_audio_view()
        self._refresh_visual_table(select_row=self.visual_table.currentRow())

    def _sync_audio_track_params(self, *_args) -> None:
        if self.project.tracks.audio:
            ac = self.project.tracks.audio[0]
            ac.trim_in = round(self.spin_music_trim.value(), 2)
            ac.volume = round(self.spin_music_vol.value(), 2)
            self._mark_scene_dirty()

    def _on_select_subtitle_dialog(self) -> None:
        file_str, _ = QFileDialog.getOpenFileName(self, S.STU_BTN_SELECT_SUB, "", S.SUB_FILE_FILTER)
        if file_str:
            self.add_subtitle_from_shortcut(Path(file_str))

    def _clear_subtitle(self) -> None:
        self.project.tracks.subtitle.clear()
        self._mark_scene_dirty()
        self._refresh_subtitle_view()
        self.timeline_widget.sync_from_project(
            self.project, self._music_total_duration, self.visual_table.currentRow()
        )

    def _sync_subtitle_params(self, *_args) -> None:
        self.project.subtitle_styles = [self.style_widget.current_style()]
        if self.project.tracks.subtitle:
            self.project.tracks.subtitle[0].offset = round(self.spin_sub_offset.value(), 2)
        self._mark_scene_dirty()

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
        """Sahnenin tamamını (tüm görseller, videolar, geçişler, müzik ve altyazı ile baştan sona) üretip oynatır."""
        if not self.project.tracks.visual:
            QMessageBox.information(
                self, S.DLG_INFO_TITLE, "Önizleme için önce sahneye en az 1 görsel veya video ekleyin."
            )
            return
        preview_out = create_temp_file_path(suffix=".mp4", prefix="studio_full_prev_")
        self.start_preview_job(preview_out, max_seconds=None)

    def start_preview_job(self, output_path: Path, max_seconds: float | None = None) -> None:
        self._sync_subtitle_params()
        self._sync_audio_track_params()
        proj = self.project
        fonts = self.style_widget.custom_font_files()
        self._is_preview_job = True
        tot_est = max(self.project.total_visual_duration(), self._music_total_duration, 1.0)
        self._last_preview_duration = min(tot_est, max_seconds) if max_seconds is not None else tot_est
        self._run_job(
            lambda p, c: render_studio_preview(
                proj, output_path, max_preview_seconds=max_seconds, extra_fonts=fonts,
                progress_callback=p, cancel_check=c,
            )
        )

    def _on_export_clicked(self) -> None:
        ensure_runtime_dirs()
        default_name = f"{self.project.name}.mp4"
        save_str, _ = QFileDialog.getSaveFileName(
            self, S.STU_DLG_EXPORT_TITLE, str(EXPORTS_DIR / default_name), S.VIDEO_SAVE_FILTER
        )
        if save_str:
            self.start_export_job(Path(save_str))

    def start_export_job(self, output_path: Path) -> None:
        self._sync_subtitle_params()
        self._sync_audio_track_params()
        proj = self.project
        fonts = self.style_widget.custom_font_files()
        self._is_preview_job = False
        self._run_job(
            lambda p, c: export_studio_project(
                proj, output_path, extra_fonts=fonts, progress_callback=p, cancel_check=c
            )
        )

    def _run_job(self, task_fn) -> None:
        self._player.stop()
        self._set_busy(True)
        job = BackgroundJob(task_fn, self)
        job.progress_changed.connect(self._progress.setValue)
        job.completed.connect(self._on_job_completed)
        job.failed.connect(self._on_job_failed)
        job.cancelled.connect(self._on_job_cancelled)
        self._active_job = job
        job.start()

    def _on_cancel_clicked(self) -> None:
        if self._active_job is not None:
            self._active_job.request_cancel()

    def _on_job_completed(self, result_path: object) -> None:
        self._set_busy(False)
        if isinstance(result_path, Path):
            self._scene_dirty = False
            self._lbl_status.setText(S.STATUS_COMPLETED.format(path=result_path))
            if self._is_preview_job:
                self._player.load_media(result_path, known_duration_sec=self._last_preview_duration)
                self._player.toggle_play_pause()
            else:
                self._last_exported_video = result_path
                self._player.load_media(
                    result_path,
                    known_duration_sec=max(self.project.total_visual_duration(), self._music_total_duration),
                )

    def _on_job_failed(self, message_tr: str, _detail: str) -> None:
        self._set_busy(False)
        self._lbl_status.setText(message_tr)
        QMessageBox.critical(self, S.DLG_ERROR_TITLE, message_tr)

    def _on_job_cancelled(self) -> None:
        self._set_busy(False)
        self._progress.setValue(0)
        self._lbl_status.setText(S.STATUS_CANCELLED)

    def _refresh_all_views(self) -> None:
        self.edit_proj_name.setText(self.project.name)
        res_tuple = tuple(self.project.settings.resolution[:2])
        for preset, wh in RESOLUTION_PRESETS.items():
            if wh == res_tuple:
                self.combo_res.setCurrentText(preset)
                self._btn_export.setText(S.STU_BTN_EXPORT_FMT.format(res=preset))
                break
        scale_idx = self.combo_scale_mode.findData(getattr(self.project.settings, "scale_mode", "fit"))
        if scale_idx >= 0:
            self.combo_scale_mode.setCurrentIndex(scale_idx)
        self.btn_bg_color.setText(f"{S.STU_BTN_BG_COLOR} ({self.project.settings.background_color})")
        if self.project.subtitle_styles:
            self.style_widget.apply_style(self.project.subtitle_styles[0])
        self._refresh_audio_view()
        self._refresh_subtitle_view()
        self._refresh_visual_table()

    def _refresh_visual_table(self, select_row: int = -1) -> None:
        self._mark_scene_dirty()
        self.visual_table.setRowCount(0)
        self._syncing_selection = True
        try:
            self._tl_media_list.clear()

            for idx, clip in enumerate(self.project.tracks.visual, start=1):
                asset = self.project.get_asset(clip.asset_id)
                name = Path(asset.path).name if asset else clip.asset_id
                is_video = asset is not None and asset.type == "video"
                a_type = "Video" if is_video else "Görsel"
                dur_txt = f"{seconds_to_clock_text(clip.duration)} ({clip.duration:.2f} sn)"
                trim_txt = f"{clip.trim_in:.2f} sn"
                zoom_txt = "Açık" if clip.zoom else "Kapalı"
                is_muted = getattr(clip, "muted", True)
                if is_video:
                    aud_txt = S.STU_AUDIO_MUTED if is_muted else S.STU_AUDIO_UNMUTED
                    tl_badge = f"Video {'🔇' if is_muted else '🔊'}"
                else:
                    aud_txt = S.STU_AUDIO_IMAGE_NA
                    tl_badge = "Görsel"

                if clip.transition_out and clip.transition_out.type != "none":
                    tr_label = TRANSITION_CODE_TO_TR.get(clip.transition_out.type, clip.transition_out.type)
                    tr_txt = f"{tr_label} ({clip.transition_out.duration:.1f} sn)"
                else:
                    tr_txt = "Yok"

                row = self.visual_table.rowCount()
                self.visual_table.insertRow(row)
                for col_i, val in enumerate((a_type, name, dur_txt, trim_txt, zoom_txt, aud_txt, tr_txt)):
                    self.visual_table.setItem(row, col_i, QTableWidgetItem(val))

                self._tl_media_list.addItem(
                    f"{idx}. [{tl_badge}] {name} — {seconds_to_clock_text(clip.duration)}"
                )
        finally:
            self._syncing_selection = False

        if 0 <= select_row < self.visual_table.rowCount():
            self.visual_table.selectRow(select_row)
            self._on_visual_row_selected(select_row, 0)
        elif self.visual_table.rowCount() > 0 and self.visual_table.currentRow() < 0:
            self.visual_table.selectRow(0)
            self._on_visual_row_selected(0, 0)

        self._player.set_play_button_enabled(bool(self.project.tracks.visual))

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
        self.spin_music_trim.setValue(ac.trim_in)
        self.spin_music_vol.setValue(ac.volume)

    def _refresh_subtitle_view(self) -> None:
        if not self.project.tracks.subtitle:
            self.lbl_sub_info.setText(S.STU_NO_SUB)
            return
        sc = self.project.tracks.subtitle[0]
        asset = self.project.get_asset(sc.asset_id)
        name = Path(asset.path).name if asset else sc.asset_id
        self.lbl_sub_info.setText(f"Altyazı: {name}")
        self.spin_sub_offset.setValue(sc.offset)

    def _set_busy(self, busy: bool) -> None:
        self._btn_preview_full.setEnabled(not busy)
        self._btn_export.setEnabled(not busy)
        self._btn_cancel.setEnabled(busy)
        if busy:
            self._progress.setValue(0)
            self._lbl_status.setText(S.STATUS_PROCESSING)
