"""Sözleri Saniyeye Oturtma arayüz sayfası (SOZ-01..08).

TXT sözlerini ve şarkıyı yükler, etiketleri (`[Verse]` vb.) algılayıp gizler/gösterir,
Gemini API ile zamanlar, şarkı çalarken aktif satırı vurgular, manuel düzeltme
araçlarıyla (±0.1 / ±0.5 sn, şu anki an, toplu kaydırma, çift zaman kutuları)
düzenler ve `.srt / .lrc / .vtt` olarak dışa aktarır veya Stüdyoya gönderir.
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from lirik_studio.ai.base import AIProvider, LyricLine, TranscribedLyricsResult
from lirik_studio.core.app_state import AppState
from lirik_studio.core.errors import UserFacingError
from lirik_studio.core.ffmpeg_probe import probe_media
from lirik_studio.core.job_runner import BackgroundJob
from lirik_studio.core.paths import EXPORTS_DIR, ensure_runtime_dirs
from lirik_studio.formats.lyrics_txt import ParsedLyricEntry, read_lyrics_txt_file
from lirik_studio.modules.lyrics_sync import (
    align_lyrics_workflow,
    export_aligned_lyrics,
    find_active_lyric_index,
    save_lyrics_txt_file,
    set_line_end_from_player,
    set_line_start_from_player,
    shift_lines_from_index,
    shift_single_line,
    transcribe_lyrics_workflow,
    validate_aligned_lines,
)
from lirik_studio.ui import strings_tr as S
from lirik_studio.ui.widgets.job_progress_helper import JobProgressHelper
from lirik_studio.ui.widgets.media_player_widget import MediaPlayerWidget
from lirik_studio.ui.widgets.time_input_widget import DualTimeInputWidget, seconds_to_clock_text


def _fmt_table_time(sec: float | None) -> str:
    if sec is None:
        return "—"
    return f"{seconds_to_clock_text(sec)} ({sec:.2f} sn)"


class _ExpandedLyricsDialog(QDialog):
    """Taslak söz metnini ve zamanlı söz tablosunu büyük pencerede canlı senkron düzenleme diyaloğu."""

    def __init__(self, page: LyricsSyncPage) -> None:
        super().__init__(page)
        self._page = page
        self._syncing = False
        self._row_to_lyric_index: list[int | None] = []

        self.setWindowTitle(S.LYR_POPOUT_TITLE)
        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.WindowMinimizeButtonHint
            | Qt.WindowType.WindowMaximizeButtonHint
            | Qt.WindowType.WindowCloseButtonHint
        )
        self.resize(1080, 680)
        self.setMinimumSize(780, 480)
        self.setStyleSheet(
            "QDialog { background-color: #0f172a; color: #f8fafc; }"
            "QTableWidget { background-color: #0b1120; color: #f8fafc; gridline-color: #1e293b; }"
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(10)

        hint = QLabel(S.LYR_POPOUT_HINT, self)
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #93c5fd; font-size: 12px;")
        root.addWidget(hint)

        splitter = QSplitter(Qt.Orientation.Vertical, self)

        # Üst bölüm: Serbest Taslak Söz Editörü
        draft_wrap = QWidget(splitter)
        draft_layout = QVBoxLayout(draft_wrap)
        draft_layout.setContentsMargins(0, 0, 0, 0)
        draft_layout.setSpacing(6)
        draft_hdr = QHBoxLayout()
        lbl_draft = QLabel(S.LYR_DRAFT_GROUP_TITLE, draft_wrap)
        lbl_draft.setStyleSheet("color: #fcd34d; font-weight: bold;")
        self._btn_apply_draft = QPushButton(S.LYR_BTN_APPLY_DRAFT_TEXT, draft_wrap)
        self._btn_apply_draft.setStyleSheet(
            "background-color: #1d4ed8; color: #ffffff; font-weight: bold; padding: 5px 12px;"
        )
        draft_hdr.addWidget(lbl_draft)
        draft_hdr.addStretch(1)
        draft_hdr.addWidget(self._btn_apply_draft)
        draft_layout.addLayout(draft_hdr)

        self.draft_editor = QPlainTextEdit(draft_wrap)
        self.draft_editor.setStyleSheet(
            "background-color: #0b1120; color: #f8fafc; border: 1px solid #334155; "
            "border-radius: 6px; padding: 8px; font-size: 13px;"
        )
        draft_layout.addWidget(self.draft_editor)

        # Alt bölüm: Büyük Zamanlı Söz Tablosu
        table_wrap = QWidget(splitter)
        table_layout = QVBoxLayout(table_wrap)
        table_layout.setContentsMargins(0, 0, 0, 0)
        table_layout.setSpacing(6)

        self.table = QTableWidget(0, 5, table_wrap)
        self.table.setHorizontalHeaderLabels(
            [S.LYR_COL_NO, S.LYR_COL_START, S.LYR_COL_END, S.LYR_COL_TEXT, S.LYR_COL_STATUS]
        )
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(
            QAbstractItemView.EditTrigger.DoubleClicked | QAbstractItemView.EditTrigger.EditKeyPressed
        )
        hdr = self.table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        table_layout.addWidget(self.table)

        splitter.addWidget(draft_wrap)
        splitter.addWidget(table_wrap)
        splitter.setStretchFactor(0, 2)
        splitter.setStretchFactor(1, 5)
        root.addWidget(splitter, stretch=1)

        # Alt kontrol satırı: 1 tıkla tüm şarkıyı kaydır + kapat
        bottom = QHBoxLayout()
        self._btn_shift_m1 = QPushButton(S.LYR_BTN_SHIFT_ALL_M10, self)
        self._btn_shift_p1 = QPushButton(S.LYR_BTN_SHIFT_ALL_P10, self)
        self._btn_close = QPushButton(S.LYR_BTN_POPOUT_CLOSE, self)
        self._btn_close.setStyleSheet(
            "background-color: #16a34a; color: #ffffff; font-weight: bold; padding: 7px 16px;"
        )
        bottom.addWidget(self._btn_shift_m1)
        bottom.addWidget(self._btn_shift_p1)
        bottom.addStretch(1)
        bottom.addWidget(self._btn_close)
        root.addLayout(bottom)

        self.sync_from_page()

        self._btn_apply_draft.clicked.connect(self._on_apply_draft)
        self.table.cellChanged.connect(self._on_cell_changed)
        self.table.cellClicked.connect(self._on_row_clicked)
        self._btn_shift_m1.clicked.connect(lambda: self._on_shift_all(-1.0))
        self._btn_shift_p1.clicked.connect(lambda: self._on_shift_all(1.0))
        self._btn_close.clicked.connect(self.accept)

    def sync_from_page(self) -> None:
        """Ana sayfadan taslak metni ve tüm tablo satırlarını pop-out pencereye kopyalar."""
        self._syncing = True
        try:
            self.draft_editor.setPlainText(self._page._txt_draft_editor.toPlainText())
            self.table.setRowCount(0)
            self._row_to_lyric_index = list(self._page._row_to_lyric_index)
            src = self._page.table
            for r in range(src.rowCount()):
                self.table.insertRow(r)
                for c in range(src.columnCount()):
                    src_item = src.item(r, c)
                    if src_item is None:
                        continue
                    cloned = QTableWidgetItem(src_item.text())
                    cloned.setForeground(src_item.foreground())
                    cloned.setTextAlignment(Qt.AlignmentFlag(src_item.textAlignment()))
                    cloned.setFlags(src_item.flags())
                    self.table.setItem(r, c, cloned)
        finally:
            self._syncing = False

    def _on_apply_draft(self) -> None:
        self._page._txt_draft_editor.setPlainText(self.draft_editor.toPlainText())
        self._page.apply_draft_text_edits()
        self.sync_from_page()

    def _on_cell_changed(self, row: int, col: int) -> None:
        if self._syncing or col != 3:
            return
        item = self.table.item(row, col)
        if item is None:
            return
        src_item = self._page.table.item(row, col)
        if src_item is not None and src_item.text() != item.text():
            src_item.setText(item.text())
            self.draft_editor.setPlainText(self._page._txt_draft_editor.toPlainText())

    def _on_row_clicked(self, row: int, _col: int) -> None:
        self._page._on_table_row_clicked(row, _col)

    def _on_shift_all(self, delta_sec: float) -> None:
        self._page.shift_all_lines(delta_sec)
        self.sync_from_page()


class LyricsSyncPage(QWidget):
    """Yapay zeka (hem TXT hizalama hem sesten sıfırdan tahmin) ve manuel düzenleme destekli söz ekranı."""

    mood_theme_applied = Signal(str, str)

    def __init__(self, app_state: AppState, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._app_state = app_state
        self._txt_path: Path | None = None
        self._audio_path: Path | None = None
        self._audio_duration: float = 0.0
        self._parsed_entries: list[ParsedLyricEntry] = []
        self._aligned_lines: list[LyricLine] = []
        self._row_to_lyric_index: list[int | None] = []
        self._last_exported_path: Path | None = None
        self._active_job: BackgroundJob | None = None
        self._active_highlight_lyric_idx: int = -1
        self._syncing_table: bool = False
        self._suggested_bg_color: str = ""
        self._suggested_text_color: str = ""

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 12, 24, 16)
        root.setSpacing(10)

        title_lbl = QLabel(S.LYR_PAGE_TITLE, self)
        title_lbl.setStyleSheet("font-size: 22px; font-weight: bold; color: #f8fafc;")
        root.addWidget(title_lbl)

        quota_lbl = QLabel(
            "ℹ Not: Google Gemini API kotası uygulamada YALNIZCA bu modüldeki yapay zeka zamanlama işleminde ve Bağlantı Testinde kullanılır; Stüdyo ve kesici araçları API olmadan %100 yerel çalışır.",
            self,
        )
        quota_lbl.setWordWrap(True)
        quota_lbl.setStyleSheet("color: #93c5fd; font-size: 12px;")
        root.addWidget(quota_lbl)

        # 1. TXT (isteğe bağlı) ve Ses seçim satırları
        txt_row = QHBoxLayout()
        self._btn_select_txt = QPushButton(S.LYR_BTN_SELECT_TXT, self)
        self._btn_clear_txt = QPushButton(S.LYR_BTN_CLEAR_TXT, self)
        self._btn_clear_txt.setVisible(False)
        self._lbl_txt_info = QLabel(S.LYR_NO_TXT, self)
        self._lbl_txt_info.setWordWrap(True)
        self._lbl_txt_info.setStyleSheet("color: #cbd5e1;")
        txt_row.addWidget(self._btn_select_txt)
        txt_row.addWidget(self._btn_clear_txt)
        txt_row.addWidget(self._lbl_txt_info, stretch=1)
        root.addLayout(txt_row)

        aud_row = QHBoxLayout()
        self._btn_select_audio = QPushButton(S.LYR_BTN_SELECT_AUDIO, self)
        self._lbl_audio_info = QLabel(S.LYR_NO_AUDIO, self)
        self._lbl_audio_info.setStyleSheet("color: #cbd5e1;")
        aud_row.addWidget(self._btn_select_audio)
        aud_row.addWidget(self._lbl_audio_info, stretch=1)
        root.addLayout(aud_row)

        # 2. Etiket gizle/göster, Dil ipucu ve Yapay Zeka Zamanla düğmesi
        ai_row = QHBoxLayout()
        self._chk_show_tags = QCheckBox(S.LYR_CHK_SHOW_TAGS, self)
        self._chk_show_tags.setChecked(True)
        ai_row.addWidget(self._chk_show_tags)
        ai_row.addSpacing(14)

        ai_row.addWidget(QLabel(S.LYR_LBL_LANG_HINT, self))
        self._combo_lang = QComboBox(self)
        self._combo_lang.addItems(list(S.LYR_LANG_OPTIONS))
        ai_row.addWidget(self._combo_lang)
        ai_row.addSpacing(12)

        self._btn_align = QPushButton(S.LYR_BTN_ALIGN_AI, self)
        self._btn_align.setEnabled(False)
        self._btn_align.setStyleSheet(
            "background-color: #2563eb; color: #ffffff; font-weight: bold; padding: 7px 14px;"
        )
        ai_row.addWidget(self._btn_align)
        ai_row.addStretch(1)
        root.addLayout(ai_row)

        two_pass_row = QHBoxLayout()
        self._chk_two_pass = QCheckBox(S.LYR_CHK_TWO_PASS, self)
        self._chk_two_pass.setToolTip(S.LYR_CHK_TWO_PASS_TIP)
        self._chk_two_pass.setStyleSheet("color: #cbd5e1; font-size: 12px;")
        two_pass_row.addWidget(self._chk_two_pass)
        two_pass_row.addStretch(1)

        self._btn_expand_popout = QPushButton(S.LYR_BTN_EXPAND_POPOUT, self)
        self._btn_expand_popout.setEnabled(False)
        self._btn_expand_popout.setStyleSheet(
            "background-color: #334155; color: #f8fafc; font-weight: bold; padding: 5px 12px;"
        )
        two_pass_row.addWidget(self._btn_expand_popout)
        root.addLayout(two_pass_row)

        # 3. Medya oynatıcı
        self._player = MediaPlayerWidget(show_video=False, parent=self)
        root.addWidget(self._player)

        # 3b. Yapay zeka taslak söz inceleme & düzenleme alanı (özellikle sesten tahmin modunda belirir)
        self._draft_group = self._build_draft_review_group()
        self._draft_group.setVisible(False)
        root.addWidget(self._draft_group)

        # 4. Söz tablosu
        self.table = QTableWidget(0, 5, self)
        self.table.setHorizontalHeaderLabels(
            [S.LYR_COL_NO, S.LYR_COL_START, S.LYR_COL_END, S.LYR_COL_TEXT, S.LYR_COL_STATUS]
        )
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.DoubleClicked | QAbstractItemView.EditTrigger.EditKeyPressed)
        self.table.setMinimumHeight(190)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        root.addWidget(self.table, stretch=1)

        # 5. Manuel Düzeltme Araçları (SOZ-06)
        root.addWidget(self._build_manual_edit_group())

        # 6. Dışa Aktarma ve Stüdyoya Gönderme (SOZ-07, SOZ-08)
        exp_row = QHBoxLayout()
        exp_row.addWidget(QLabel(S.LYR_LBL_EXPORT_FMT, self))
        self._combo_export_fmt = QComboBox(self)
        self._combo_export_fmt.addItems(["srt", "lrc", "vtt"])
        exp_row.addWidget(self._combo_export_fmt)

        self._btn_export = QPushButton(S.LYR_BTN_EXPORT, self)
        self._btn_export.setEnabled(False)
        self._btn_export.setStyleSheet(
            "background-color: #16a34a; color: #ffffff; font-weight: bold; padding: 8px 16px;"
        )
        exp_row.addWidget(self._btn_export)

        self._btn_cancel = QPushButton(S.BTN_CANCEL, self)
        self._btn_cancel.setEnabled(False)
        exp_row.addWidget(self._btn_cancel)

        self._btn_send_studio = QPushButton(S.BTN_SEND_TO_STUDIO, self)
        self._btn_send_studio.setEnabled(False)
        exp_row.addWidget(self._btn_send_studio)
        exp_row.addStretch(1)
        root.addLayout(exp_row)

        self._progress = QProgressBar(self)
        self._progress.setRange(0, 100)
        self._progress.setValue(0)
        root.addWidget(self._progress)

        self._lbl_status = QLabel(S.STATUS_READY, self)
        self._lbl_status.setStyleSheet("color: #94a3b8;")
        root.addWidget(self._lbl_status)
        self._progress_helper = JobProgressHelper(self._progress, self._lbl_status, self)

        self._btn_select_txt.clicked.connect(self._on_select_txt)
        self._btn_clear_txt.clicked.connect(self.clear_lyrics_txt)
        self._btn_select_audio.clicked.connect(self._on_select_audio)
        self._chk_show_tags.toggled.connect(lambda _v: self._refresh_table())
        self._btn_align.clicked.connect(self._on_align_clicked)
        self._btn_expand_popout.clicked.connect(self.open_expanded_dialog)
        self._btn_export.clicked.connect(self._on_export_clicked)
        self._btn_cancel.clicked.connect(self._on_cancel_clicked)
        self._btn_send_studio.clicked.connect(self._on_send_to_studio)
        self.table.cellClicked.connect(self._on_table_row_clicked)
        self.table.cellChanged.connect(self._on_table_cell_changed)
        self._player.position_seconds_changed.connect(self._on_player_position_changed)

    def _build_draft_review_group(self) -> QGroupBox:
        grp = QGroupBox(S.LYR_DRAFT_GROUP_TITLE, self)
        grp.setStyleSheet(
            "QGroupBox { border: 1px solid #d97706; border-radius: 8px; margin-top: 8px; padding: 8px; }"
        )
        layout = QVBoxLayout(grp)
        layout.setSpacing(6)

        warn = QLabel(S.LYR_DRAFT_WARNING, grp)
        warn.setWordWrap(True)
        warn.setStyleSheet("color: #fcd34d; font-weight: bold; font-size: 12px;")
        layout.addWidget(warn)

        self._txt_draft_editor = QPlainTextEdit(grp)
        self._txt_draft_editor.setMaximumHeight(92)
        self._txt_draft_editor.setPlaceholderText("Yapay zekanın şarkıdan çıkardığı satırlar burada görünür; serbestçe düzeltebilirsiniz.")
        self._txt_draft_editor.setStyleSheet(
            "background-color: #0f172a; color: #f8fafc; border: 1px solid #334155; border-radius: 6px; padding: 6px; font-size: 13px;"
        )
        layout.addWidget(self._txt_draft_editor)

        btn_row = QHBoxLayout()
        self._btn_apply_draft = QPushButton(S.LYR_BTN_APPLY_DRAFT_TEXT, grp)
        self._btn_apply_draft.setStyleSheet("background-color: #1d4ed8; color: #ffffff; font-weight: bold; padding: 5px 10px;")
        self._btn_apply_draft.clicked.connect(self.apply_draft_text_edits)

        self._btn_save_txt = QPushButton(S.LYR_BTN_SAVE_TXT, grp)
        self._btn_save_txt.clicked.connect(self._on_save_txt_clicked)

        self._lbl_mood_hint = QLabel("", grp)
        self._lbl_mood_hint.setWordWrap(True)
        self._lbl_mood_hint.setStyleSheet("color: #c4b5fd; font-size: 12px;")
        self._lbl_mood_hint.setVisible(False)

        self._btn_apply_mood = QPushButton(S.LYR_BTN_APPLY_MOOD, grp)
        self._btn_apply_mood.setVisible(False)
        self._btn_apply_mood.clicked.connect(self._on_apply_mood_clicked)

        btn_row.addWidget(self._btn_apply_draft)
        btn_row.addWidget(self._btn_save_txt)
        btn_row.addWidget(self._lbl_mood_hint, stretch=1)
        btn_row.addWidget(self._btn_apply_mood)
        layout.addLayout(btn_row)
        return grp

    def _build_manual_edit_group(self) -> QGroupBox:
        grp = QGroupBox(S.LYR_EDIT_GROUP_TITLE, self)
        layout = QVBoxLayout(grp)

        row1 = QHBoxLayout()
        for label, delta in (
            (S.LYR_BTN_SHIFT_M05, -0.5),
            (S.LYR_BTN_SHIFT_M01, -0.1),
            (S.LYR_BTN_SHIFT_P01, 0.1),
            (S.LYR_BTN_SHIFT_P05, 0.5),
        ):
            btn = QPushButton(label, grp)
            btn.clicked.connect(lambda _c=False, d=delta: self.shift_selected_line(d))
            row1.addWidget(btn)

        btn_now_start = QPushButton(S.BTN_SET_START_FROM_PLAYER, grp)
        btn_now_start.clicked.connect(self.set_selected_start_from_player)
        row1.addWidget(btn_now_start)

        btn_now_end = QPushButton(S.BTN_SET_END_FROM_PLAYER, grp)
        btn_now_end.clicked.connect(self.set_selected_end_from_player)
        row1.addWidget(btn_now_end)

        row1.addSpacing(12)
        row1.addWidget(QLabel(S.LYR_LBL_BULK_SHIFT, grp))
        self._spin_bulk_delta = QDoubleSpinBox(grp)
        self._spin_bulk_delta.setRange(-600.0, 600.0)
        self._spin_bulk_delta.setDecimals(2)
        self._spin_bulk_delta.setSingleStep(0.5)
        self._spin_bulk_delta.setSuffix(S.TIME_SUFFIX_SECONDS)
        row1.addWidget(self._spin_bulk_delta)

        btn_bulk = QPushButton(S.LYR_BTN_BULK_APPLY, grp)
        btn_bulk.clicked.connect(
            lambda: self.bulk_shift_from_selected(self._spin_bulk_delta.value())
        )
        row1.addWidget(btn_bulk)

        btn_all_m1 = QPushButton(S.LYR_BTN_SHIFT_ALL_M10, grp)
        btn_all_m1.clicked.connect(lambda: self.shift_all_lines(-1.0))
        row1.addWidget(btn_all_m1)

        btn_all_p1 = QPushButton(S.LYR_BTN_SHIFT_ALL_P10, grp)
        btn_all_p1.clicked.connect(lambda: self.shift_all_lines(1.0))
        row1.addWidget(btn_all_p1)
        row1.addStretch(1)
        layout.addLayout(row1)

        row2 = QHBoxLayout()
        row2.addWidget(QLabel(S.AUDIO_LBL_START, grp))
        self._spin_line_start = DualTimeInputWidget(grp)
        row2.addWidget(self._spin_line_start)

        row2.addSpacing(12)
        row2.addWidget(QLabel(S.AUDIO_LBL_END, grp))
        self._spin_line_end = DualTimeInputWidget(grp)
        row2.addWidget(self._spin_line_end)

        btn_apply_manual = QPushButton(S.LYR_BTN_APPLY_MANUAL_TIMES, grp)
        btn_apply_manual.clicked.connect(self._on_apply_manual_spin_times)
        row2.addWidget(btn_apply_manual)
        row2.addStretch(1)
        layout.addLayout(row2)
        return grp

    def load_lyrics_txt(self, path: Path) -> None:
        try:
            entries = read_lyrics_txt_file(path)
        except UserFacingError as exc:
            QMessageBox.critical(self, S.DLG_ERROR_TITLE, exc.message_tr)
            return

        self._txt_path = path
        self._last_exported_path = None
        self._parsed_entries = entries
        self._aligned_lines = [
            LyricLine(index=e.lyric_index or 0, text=e.text, start=None, end=None, issue=S.LYR_STATUS_UNCERTAIN)
            for e in entries
            if not e.is_tag
        ]
        tag_count = sum(1 for e in entries if e.is_tag)
        lyric_count = len(entries) - tag_count
        self._lbl_txt_info.setText(
            S.LYR_TXT_INFO.format(name=path.name, lyrics=lyric_count, tags=tag_count)
        )
        self._btn_clear_txt.setVisible(True)
        self._draft_group.setVisible(False)
        self._sync_draft_editor_from_lines()
        self._refresh_table()
        self._update_buttons()

    def clear_lyrics_txt(self) -> None:
        """Yüklü `.txt` söz dosyasını kaldırıp yalnız sesten yapay zekâ tahmin moduna geçer."""
        self._txt_path = None
        self._last_exported_path = None
        self._parsed_entries = []
        self._aligned_lines = []
        self._suggested_bg_color = ""
        self._suggested_text_color = ""
        self._lbl_txt_info.setText(S.LYR_NO_TXT)
        self._btn_clear_txt.setVisible(False)
        self._draft_group.setVisible(False)
        self._txt_draft_editor.clear()
        self._lbl_mood_hint.setVisible(False)
        self._btn_apply_mood.setVisible(False)
        self._refresh_table()
        self._update_buttons()

    def load_audio(self, path: Path) -> None:
        try:
            info = probe_media(path)
        except UserFacingError as exc:
            QMessageBox.critical(self, S.DLG_ERROR_TITLE, exc.message_tr)
            return

        self._audio_path = path
        self._audio_duration = info.duration
        self._lbl_audio_info.setText(
            S.AUDIO_FILE_INFO.format(
                name=path.name,
                clock=seconds_to_clock_text(info.duration),
                duration=info.duration,
                codec=info.audio_codec or "-",
            )
        )
        max_d = max(0.1, info.duration)
        self._spin_line_start.setMaximum(max_d)
        self._spin_line_end.setMaximum(max_d)
        self._player.load_media(path, known_duration_sec=info.duration)
        self._update_buttons()

    def set_aligned_lines(self, lines: list[LyricLine]) -> None:
        """Zamanlanmış söz listesini tabloya yükler ve doğrular."""
        self._aligned_lines = validate_aligned_lines(list(lines), self._audio_duration)
        self._refresh_table()
        self._update_buttons()

    def selected_lyric_index(self) -> int | None:
        row = self.table.currentRow()
        if 0 <= row < len(self._row_to_lyric_index):
            return self._row_to_lyric_index[row]
        return None

    def shift_selected_line(self, delta_sec: float) -> None:
        idx = self.selected_lyric_index()
        if idx is None:
            return
        row = self.table.currentRow()
        shift_single_line(self._aligned_lines, idx, delta_sec, self._audio_duration)
        self._refresh_table(keep_row=row)

    def set_selected_start_from_player(self) -> None:
        idx = self.selected_lyric_index()
        if idx is None:
            return
        row = self.table.currentRow()
        set_line_start_from_player(
            self._aligned_lines, idx, self._player.current_seconds(), self._audio_duration
        )
        self._refresh_table(keep_row=row)

    def set_selected_end_from_player(self) -> None:
        idx = self.selected_lyric_index()
        if idx is None:
            return
        row = self.table.currentRow()
        set_line_end_from_player(
            self._aligned_lines, idx, self._player.current_seconds(), self._audio_duration
        )
        self._refresh_table(keep_row=row)

    def bulk_shift_from_selected(self, delta_sec: float) -> None:
        idx = self.selected_lyric_index()
        if idx is None:
            return
        row = self.table.currentRow()
        shift_lines_from_index(self._aligned_lines, idx, delta_sec, self._audio_duration)
        self._refresh_table(keep_row=row)

    def _on_apply_manual_spin_times(self) -> None:
        idx = self.selected_lyric_index()
        if idx is None or not (0 <= idx < len(self._aligned_lines)):
            return
        row = self.table.currentRow()
        self._aligned_lines[idx].start = self._spin_line_start.value()
        self._aligned_lines[idx].end = self._spin_line_end.value()
        validate_aligned_lines(self._aligned_lines, self._audio_duration)
        self._refresh_table(keep_row=row)

    def _on_table_row_clicked(self, row: int, _col: int) -> None:
        if not (0 <= row < len(self._row_to_lyric_index)):
            return
        idx = self._row_to_lyric_index[row]
        if idx is None or not (0 <= idx < len(self._aligned_lines)):
            return
        item = self._aligned_lines[idx]
        if item.start is not None:
            self._spin_line_start.setValue(item.start)
            self._player.seek_to_seconds(item.start)
        if item.end is not None:
            self._spin_line_end.setValue(item.end)

    def _on_player_position_changed(self, pos_sec: float) -> None:
        active_idx = find_active_lyric_index(self._aligned_lines, pos_sec)
        if active_idx == self._active_highlight_lyric_idx:
            return
        self._active_highlight_lyric_idx = active_idx
        self._highlight_active_row(active_idx)

    def _highlight_active_row(self, active_lyric_idx: int) -> None:
        for row, lyr_idx in enumerate(self._row_to_lyric_index):
            is_active = lyr_idx is not None and lyr_idx == active_lyric_idx
            bg = QColor("#1d4ed8") if is_active else QColor("#0b1120")
            for col in range(self.table.columnCount()):
                cell = self.table.item(row, col)
                if cell is not None:
                    cell.setBackground(bg)

    def _refresh_table(self, keep_row: int = -1) -> None:
        show_tags = self._chk_show_tags.isChecked()
        self._syncing_table = True
        try:
            self.table.setRowCount(0)
            self._row_to_lyric_index.clear()

            aligned_map = {item.index: item for item in self._aligned_lines}
            for entry in self._parsed_entries:
                if entry.is_tag and not show_tags:
                    continue
                row = self.table.rowCount()
                self.table.insertRow(row)
                self._row_to_lyric_index.append(entry.lyric_index)

                if entry.is_tag:
                    cells = ["[Etiket]", "—", "—", entry.text, S.LYR_STATUS_TAG]
                    color = QColor("#94a3b8")
                    editable_lyric = False
                else:
                    lyr = aligned_map.get(entry.lyric_index or 0)
                    start_txt = _fmt_table_time(lyr.start if lyr else None)
                    end_txt = _fmt_table_time(lyr.end if lyr else None)
                    text_val = lyr.text if lyr else entry.text
                    status_txt = lyr.issue if (lyr and lyr.issue) else S.LYR_STATUS_OK
                    cells = [f"#{entry.lyric_index}", start_txt, end_txt, text_val, status_txt]
                    color = QColor("#f87171") if (lyr and lyr.issue) else QColor("#f8fafc")
                    editable_lyric = True

                for col, val in enumerate(cells):
                    item = QTableWidgetItem(val)
                    item.setForeground(color)
                    if col == 3 and editable_lyric:
                        item.setFlags(item.flags() | Qt.ItemFlag.ItemIsEditable)
                    else:
                        item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                    if col in (0, 1, 2):
                        item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                    self.table.setItem(row, col, item)

            if 0 <= keep_row < self.table.rowCount():
                self.table.selectRow(keep_row)
        finally:
            self._syncing_table = False

    def _on_table_cell_changed(self, row: int, col: int) -> None:
        """Tablodaki 'Söz Satırı' hücresi düzenlendiğinde model ve taslak metin kutusunu günceller."""
        if self._syncing_table or col != 3:
            return
        if not (0 <= row < len(self._row_to_lyric_index)):
            return
        lyr_idx = self._row_to_lyric_index[row]
        cell = self.table.item(row, col)
        if lyr_idx is None or cell is None:
            return
        new_text = cell.text().strip()
        if not new_text:
            return
        for item in self._aligned_lines:
            if item.index == lyr_idx:
                item.text = new_text
                break
        for entry in self._parsed_entries:
            if not entry.is_tag and entry.lyric_index == lyr_idx:
                entry.text = new_text
                break
        self._last_exported_path = None
        self._sync_draft_editor_from_lines()

    def _sync_draft_editor_from_lines(self) -> None:
        self._txt_draft_editor.setPlainText("\n".join(item.text for item in self._aligned_lines))

    def apply_draft_text_edits(self) -> int:
        """Taslak metin kutusundaki düzeltilmiş satırları zamanlı tabloya uygular."""
        raw_lines = [ln.strip() for ln in self._txt_draft_editor.toPlainText().splitlines() if ln.strip()]
        if not raw_lines:
            return 0
        new_aligned: list[LyricLine] = []
        new_parsed: list[ParsedLyricEntry] = []
        for idx, txt in enumerate(raw_lines):
            old = self._aligned_lines[idx] if idx < len(self._aligned_lines) else None
            new_aligned.append(
                LyricLine(
                    index=idx,
                    text=txt,
                    start=old.start if old else None,
                    end=old.end if old else None,
                )
            )
            new_parsed.append(ParsedLyricEntry(raw_line_no=idx + 1, lyric_index=idx, text=txt, is_tag=False))
        self._parsed_entries = new_parsed
        self._last_exported_path = None
        self.set_aligned_lines(new_aligned)
        self._lbl_status.setText(f"Taslak düzenlemesi tabloya uygulandı ({len(new_aligned)} satır).")
        return len(new_aligned)

    def _on_save_txt_clicked(self) -> None:
        self.apply_draft_text_edits()
        if not self._aligned_lines:
            return
        ensure_runtime_dirs()
        stem = (self._txt_path or self._audio_path or Path("sozler")).stem
        save_str, _ = QFileDialog.getSaveFileName(
            self, S.LYR_BTN_SAVE_TXT, str(EXPORTS_DIR / f"{stem}_sozler.txt"), S.LYR_TXT_FILTER
        )
        if save_str:
            saved = save_lyrics_txt_file(self._aligned_lines, Path(save_str))
            self._lbl_status.setText(S.STATUS_COMPLETED.format(path=saved))

    def _on_apply_mood_clicked(self) -> None:
        if self._suggested_bg_color or self._suggested_text_color:
            self.mood_theme_applied.emit(self._suggested_bg_color, self._suggested_text_color)
            self._lbl_status.setText("Önerilen renk teması Çok Kanallı Stüdyo projesine uygulandı.")

    def _on_select_txt(self) -> None:
        file_str, _ = QFileDialog.getOpenFileName(self, S.LYR_BTN_SELECT_TXT, "", S.LYR_TXT_FILTER)
        if file_str:
            self.load_lyrics_txt(Path(file_str))

    def _on_select_audio(self) -> None:
        file_str, _ = QFileDialog.getOpenFileName(self, S.LYR_BTN_SELECT_AUDIO, "", S.AUDIO_FILE_FILTER)
        if file_str:
            self.load_audio(Path(file_str))

    def open_expanded_dialog(self) -> _ExpandedLyricsDialog:
        """Taslak metni ve söz tablosunu büyük, yeniden boyutlandırılabilir pencerede açar."""
        dlg = _ExpandedLyricsDialog(self)
        self._expanded_dialog = dlg
        dlg.exec()
        return dlg

    def shift_all_lines(self, delta_sec: float) -> None:
        """Tüm şarkıdaki söz satırlarını tek tıkla `delta_sec` kadar öne/arkaya kaydırır."""
        if not self._aligned_lines:
            return
        shift_lines_from_index(self._aligned_lines, 0, delta_sec, self._audio_duration)
        self._last_exported_path = None
        self._refresh_table(keep_row=self.table.currentRow())
        direction = "ileri" if delta_sec >= 0 else "geri"
        self._lbl_status.setText(f"Tüm söz satırları {abs(delta_sec):.1f} sn {direction} kaydırıldı.")

    def _on_align_clicked(self) -> None:
        self.start_alignment_job()

    def start_alignment_job(self, provider: AIProvider | None = None) -> None:
        if self._audio_path is None:
            return
        aud = self._audio_path
        has_txt = bool(self._parsed_entries) and self._txt_path is not None
        entries = list(self._parsed_entries)
        lang = self._combo_lang.currentText()
        two_pass = (not has_txt) and self._chk_two_pass.isChecked()
        base_est = max(12.0, (self._audio_duration or 60.0) * 0.14)
        est_sec = base_est * (1.85 if two_pass else 1.0)
        prefix = (
            "⏳ Yapay zeka sözleri zamanlıyor..."
            if has_txt
            else (
                "⏳ Yapay zeka 2 aşamada söz + hassas zaman çıkarıyor..."
                if two_pass
                else "⏳ Yapay zeka şarkıdan söz + zaman tahmin ediyor..."
            )
        )

        def _task(progress_cb, _cancel_cb):
            progress_cb(12)
            if has_txt:
                res = align_lyrics_workflow(aud, entries, language_hint=lang, provider=provider)
            else:
                res = transcribe_lyrics_workflow(
                    aud,
                    language_hint=lang,
                    provider=provider,
                    two_pass_timing=two_pass,
                    progress_callback=progress_cb,
                )
            progress_cb(100)
            return res

        self._player.stop()
        self._set_busy(True)
        self._progress_helper.start(prefix, estimated_duration_sec=est_sec)
        self._progress_helper.on_progress(10)
        job = BackgroundJob(_task, self)
        job.progress_changed.connect(self._progress_helper.on_progress)
        job.completed.connect(self._on_align_completed)
        job.failed.connect(self._on_job_failed)
        job.cancelled.connect(self._on_job_cancelled)
        self._active_job = job
        job.start()

    def _on_align_completed(self, result: object) -> None:
        self._progress_helper.stop(final_pct=100)
        self._set_busy(False)
        self._last_exported_path = None
        if isinstance(result, TranscribedLyricsResult):
            self._parsed_entries = [
                ParsedLyricEntry(raw_line_no=i + 1, lyric_index=item.index, text=item.text, is_tag=False)
                for i, item in enumerate(result.lines)
            ]
            self.set_aligned_lines(result.lines)
            self._sync_draft_editor_from_lines()
            self._draft_group.setVisible(True)
            self._suggested_bg_color = result.suggested_bg_color or ""
            self._suggested_text_color = result.suggested_text_color or ""
            if result.mood_summary or self._suggested_bg_color or self._suggested_text_color:
                self._lbl_mood_hint.setText(
                    S.LYR_MOOD_SUMMARY_FMT.format(
                        mood=result.mood_summary or "Müzik atmosferi",
                        bg=self._suggested_bg_color or "Varsayılan",
                        fg=self._suggested_text_color or "Beyaz",
                    )
                )
                self._lbl_mood_hint.setVisible(True)
                self._btn_apply_mood.setVisible(bool(self._suggested_bg_color or self._suggested_text_color))
            else:
                self._lbl_mood_hint.setVisible(False)
                self._btn_apply_mood.setVisible(False)
            self._lbl_status.setText(
                f"Taslak söz + zamanlama hazırlandı ({len(result.lines)} satır). Lütfen kelimeleri kontrol edin."
            )
        elif isinstance(result, list):
            self.set_aligned_lines(result)
            self._sync_draft_editor_from_lines()
            self._lbl_status.setText(f"Zamanlama tamamlandı ({len(result)} söz satırı).")

    def _on_export_clicked(self) -> None:
        if not self._aligned_lines:
            return
        ensure_runtime_dirs()
        fmt = self._combo_export_fmt.currentText().lower()
        stem = (self._txt_path or self._audio_path or Path("sozler")).stem
        save_str, _ = QFileDialog.getSaveFileName(
            self,
            S.LYR_DLG_EXPORT_TITLE,
            str(EXPORTS_DIR / f"{stem}.{fmt}"),
            S.SUB_CONVERT_FILTER,
        )
        if not save_str:
            return
        self.export_to_path(Path(save_str), fmt)

    def export_to_path(self, target_path: Path, fmt: str | None = None) -> Path | None:
        try:
            saved = export_aligned_lyrics(self._aligned_lines, target_path, output_format=fmt)
            self._last_exported_path = saved
            self._btn_send_studio.setEnabled(True)
            self._lbl_status.setText(S.STATUS_COMPLETED.format(path=saved))
            return saved
        except UserFacingError as exc:
            QMessageBox.critical(self, S.DLG_ERROR_TITLE, exc.message_tr)
            return None

    def _on_cancel_clicked(self) -> None:
        if self._active_job is not None:
            self._active_job.request_cancel()

    def _on_job_failed(self, message_tr: str, _detail: str) -> None:
        self._progress_helper.stop(status_text=message_tr)
        self._set_busy(False)
        QMessageBox.critical(self, S.DLG_ERROR_TITLE, message_tr)

    def _on_job_cancelled(self) -> None:
        self._progress_helper.stop(final_pct=0, status_text=S.STATUS_CANCELLED)
        self._set_busy(False)

    def _on_send_to_studio(self) -> None:
        if self._last_exported_path is None and self._aligned_lines:
            ensure_runtime_dirs()
            stem = (self._txt_path or self._audio_path or Path("sozler")).stem
            self.export_to_path(EXPORTS_DIR / f"{stem}_studyo.srt", "srt")
        if self._last_exported_path is not None:
            self._app_state.subtitle_ready_for_studio.emit(self._last_exported_path)
            self._lbl_status.setText(S.STATUS_SENT_TO_STUDIO.format(name=self._last_exported_path.name))

    def _update_buttons(self) -> None:
        has_audio = self._audio_path is not None
        has_txt = bool(self._parsed_entries) and self._txt_path is not None
        has_timed = any(item.start is not None and item.end is not None for item in self._aligned_lines)
        has_any_lines = bool(self._aligned_lines) or bool(self._txt_draft_editor.toPlainText().strip())
        if has_txt:
            self._btn_align.setText(S.LYR_BTN_ALIGN_AI)
            self._btn_align.setStyleSheet(
                "background-color: #2563eb; color: #ffffff; font-weight: bold; padding: 7px 14px;"
            )
            self._chk_two_pass.setEnabled(False)
        else:
            self._btn_align.setText(S.LYR_BTN_TRANSCRIBE_AI)
            self._btn_align.setStyleSheet(
                "background-color: #7c3aed; color: #ffffff; font-weight: bold; padding: 7px 14px;"
            )
            self._chk_two_pass.setEnabled(True)
        self._btn_align.setEnabled(has_audio)
        self._btn_expand_popout.setEnabled(has_any_lines)
        self._btn_export.setEnabled(has_timed)
        self._btn_send_studio.setEnabled(has_timed or self._last_exported_path is not None)

    def _set_busy(self, busy: bool) -> None:
        self._btn_select_txt.setEnabled(not busy)
        self._btn_clear_txt.setEnabled(not busy)
        self._btn_select_audio.setEnabled(not busy)
        self._btn_align.setEnabled(not busy and self._audio_path is not None)
        self._chk_two_pass.setEnabled(not busy and not (bool(self._parsed_entries) and self._txt_path is not None))
        self._btn_expand_popout.setEnabled(
            not busy and (bool(self._aligned_lines) or bool(self._txt_draft_editor.toPlainText().strip()))
        )
        self._btn_cancel.setEnabled(busy)
        if busy:
            self._progress.setValue(0)
            self._lbl_status.setText(S.STATUS_PROCESSING)
