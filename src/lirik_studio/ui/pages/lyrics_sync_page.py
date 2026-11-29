"""Sözleri Saniyeye Oturtma arayüz sayfası (SOZ-01..08).

TXT sözlerini ve şarkıyı yükler, etiketleri (`[Verse]` vb.) algılayıp gizler/gösterir,
Gemini API ile zamanlar, şarkı çalarken aktif satırı vurgular, manuel düzeltme
araçlarıyla (±0.1 / ±0.5 sn, şu anki an, toplu kaydırma, çift zaman kutuları)
düzenler ve `.srt / .lrc / .vtt` olarak dışa aktarır veya Stüdyoya gönderir.
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from lirik_studio.ai.base import AIProvider, LyricLine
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
    set_line_end_from_player,
    set_line_start_from_player,
    shift_lines_from_index,
    shift_single_line,
    validate_aligned_lines,
)
from lirik_studio.ui import strings_tr as S
from lirik_studio.ui.widgets.media_player_widget import MediaPlayerWidget
from lirik_studio.ui.widgets.time_input_widget import DualTimeInputWidget, seconds_to_clock_text


def _fmt_table_time(sec: float | None) -> str:
    if sec is None:
        return "—"
    return f"{seconds_to_clock_text(sec)} ({sec:.2f} sn)"


class LyricsSyncPage(QWidget):
    """Yapay zeka ve manuel düzenleme destekli söz zamanlama ekranı."""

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

        # 1. TXT ve Ses seçim satırları
        txt_row = QHBoxLayout()
        self._btn_select_txt = QPushButton(S.LYR_BTN_SELECT_TXT, self)
        self._lbl_txt_info = QLabel(S.LYR_NO_TXT, self)
        self._lbl_txt_info.setStyleSheet("color: #cbd5e1;")
        txt_row.addWidget(self._btn_select_txt)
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

        # 3. Medya oynatıcı
        self._player = MediaPlayerWidget(show_video=False, parent=self)
        root.addWidget(self._player)

        # 4. Söz tablosu
        self.table = QTableWidget(0, 5, self)
        self.table.setHorizontalHeaderLabels(
            [S.LYR_COL_NO, S.LYR_COL_START, S.LYR_COL_END, S.LYR_COL_TEXT, S.LYR_COL_STATUS]
        )
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setMinimumHeight(210)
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

        self._btn_select_txt.clicked.connect(self._on_select_txt)
        self._btn_select_audio.clicked.connect(self._on_select_audio)
        self._chk_show_tags.toggled.connect(lambda _v: self._refresh_table())
        self._btn_align.clicked.connect(self._on_align_clicked)
        self._btn_export.clicked.connect(self._on_export_clicked)
        self._btn_cancel.clicked.connect(self._on_cancel_clicked)
        self._btn_send_studio.clicked.connect(self._on_send_to_studio)
        self.table.cellClicked.connect(self._on_table_row_clicked)
        self._player.position_seconds_changed.connect(self._on_player_position_changed)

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
            else:
                lyr = aligned_map.get(entry.lyric_index or 0)
                start_txt = _fmt_table_time(lyr.start if lyr else None)
                end_txt = _fmt_table_time(lyr.end if lyr else None)
                status_txt = (lyr.issue if lyr and lyr.issue else S.LYR_STATUS_OK)
                cells = [f"#{entry.lyric_index}", start_txt, end_txt, entry.text, status_txt]
                color = QColor("#f87171") if (lyr and lyr.issue) else QColor("#f8fafc")

            for col, val in enumerate(cells):
                item = QTableWidgetItem(val)
                item.setForeground(color)
                if col in (0, 1, 2):
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.table.setItem(row, col, item)

        if 0 <= keep_row < self.table.rowCount():
            self.table.selectRow(keep_row)

    def _on_select_txt(self) -> None:
        file_str, _ = QFileDialog.getOpenFileName(self, S.LYR_BTN_SELECT_TXT, "", S.LYR_TXT_FILTER)
        if file_str:
            self.load_lyrics_txt(Path(file_str))

    def _on_select_audio(self) -> None:
        file_str, _ = QFileDialog.getOpenFileName(self, S.LYR_BTN_SELECT_AUDIO, "", S.AUDIO_FILE_FILTER)
        if file_str:
            self.load_audio(Path(file_str))

    def _on_align_clicked(self) -> None:
        self.start_alignment_job()

    def start_alignment_job(self, provider: AIProvider | None = None) -> None:
        if self._audio_path is None or not self._parsed_entries:
            return
        aud = self._audio_path
        entries = list(self._parsed_entries)
        lang = self._combo_lang.currentText()

        def _task(progress_cb, _cancel_cb):
            progress_cb(15)
            res = align_lyrics_workflow(aud, entries, language_hint=lang, provider=provider)
            progress_cb(100)
            return res

        self._player.stop()
        self._set_busy(True)
        job = BackgroundJob(_task, self)
        job.progress_changed.connect(self._progress.setValue)
        job.completed.connect(self._on_align_completed)
        job.failed.connect(self._on_job_failed)
        job.cancelled.connect(self._on_job_cancelled)
        self._active_job = job
        job.start()

    def _on_align_completed(self, result: object) -> None:
        self._set_busy(False)
        if isinstance(result, list):
            self.set_aligned_lines(result)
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
        self._set_busy(False)
        self._lbl_status.setText(message_tr)
        QMessageBox.critical(self, S.DLG_ERROR_TITLE, message_tr)

    def _on_job_cancelled(self) -> None:
        self._set_busy(False)
        self._progress.setValue(0)
        self._lbl_status.setText(S.STATUS_CANCELLED)

    def _on_send_to_studio(self) -> None:
        if self._last_exported_path is None and self._aligned_lines:
            ensure_runtime_dirs()
            stem = (self._txt_path or self._audio_path or Path("sozler")).stem
            self.export_to_path(EXPORTS_DIR / f"{stem}_studyo.srt", "srt")
        if self._last_exported_path is not None:
            self._app_state.subtitle_ready_for_studio.emit(self._last_exported_path)
            self._lbl_status.setText(S.STATUS_SENT_TO_STUDIO.format(name=self._last_exported_path.name))

    def _update_buttons(self) -> None:
        has_both = self._audio_path is not None and bool(self._parsed_entries)
        has_timed = any(item.start is not None and item.end is not None for item in self._aligned_lines)
        self._btn_align.setEnabled(has_both)
        self._btn_export.setEnabled(has_timed)
        self._btn_send_studio.setEnabled(has_timed or self._last_exported_path is not None)

    def _set_busy(self, busy: bool) -> None:
        self._btn_select_txt.setEnabled(not busy)
        self._btn_select_audio.setEnabled(not busy)
        self._btn_align.setEnabled(not busy and self._audio_path is not None and bool(self._parsed_entries))
        self._btn_cancel.setEnabled(busy)
        if busy:
            self._progress.setValue(0)
            self._lbl_status.setText(S.STATUS_PROCESSING)
