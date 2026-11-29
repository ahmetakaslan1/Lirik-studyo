"""Çoklu ses veya video dosyasını listeleme, sırasını değiştirme ve toplam süreyi gösterme bileşeni.

Hem Ses Kırpıcı & Birleştirici hem de Video Kırpıcı & Birleştirici sayfalarındaki
"Çoklu Birleştirici" sekmesinde ortak kullanılır.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from lirik_studio.core.errors import UserFacingError
from lirik_studio.core.ffmpeg_probe import probe_media
from lirik_studio.ui import strings_tr as S
from lirik_studio.ui.widgets.time_input_widget import seconds_to_clock_text


@dataclass
class MergeEntry:
    path: Path
    duration: float
    width: int | None = None
    height: int | None = None


class MergeListWidget(QWidget):
    """Çoklu medya seçme, yukarı/aşağı sıralama ve toplam süre özeti bileşeni."""

    items_changed = Signal(int)

    def __init__(
        self,
        is_video: bool,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._is_video = is_video
        self._entries: list[MergeEntry] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 4, 0, 4)
        root.setSpacing(8)

        hint_text = S.VIDEO_MERGE_HINT if is_video else S.AUDIO_MERGE_HINT
        hint_lbl = QLabel(hint_text, self)
        hint_lbl.setStyleSheet("color: #cbd5e1;")
        root.addWidget(hint_lbl)

        top_row = QHBoxLayout()
        btn_text = S.VIDEO_BTN_ADD_MULTI if is_video else S.AUDIO_BTN_ADD_MULTI
        self.btn_add_files = QPushButton(btn_text, self)
        self.btn_add_files.setStyleSheet(
            "background-color: #2563eb; color: #ffffff; font-weight: bold; padding: 7px 14px;"
        )
        self.btn_up = QPushButton(S.BTN_MOVE_UP, self)
        self.btn_down = QPushButton(S.BTN_MOVE_DOWN, self)
        self.btn_remove = QPushButton(S.BTN_REMOVE_SELECTED, self)
        self.btn_clear = QPushButton(S.BTN_CLEAR_LIST, self)

        top_row.addWidget(self.btn_add_files)
        top_row.addWidget(self.btn_up)
        top_row.addWidget(self.btn_down)
        top_row.addWidget(self.btn_remove)
        top_row.addWidget(self.btn_clear)
        top_row.addStretch(1)
        root.addLayout(top_row)

        self.list_widget = QListWidget(self)
        self.list_widget.setMinimumHeight(130)
        root.addWidget(self.list_widget)

        self.lbl_summary = QLabel("", self)
        self.lbl_summary.setStyleSheet("color: #38bdf8; font-weight: bold;")
        root.addWidget(self.lbl_summary)

        self.btn_add_files.clicked.connect(self._on_select_files)
        self.btn_up.clicked.connect(self.move_selected_up)
        self.btn_down.clicked.connect(self.move_selected_down)
        self.btn_remove.clicked.connect(self.remove_selected)
        self.btn_clear.clicked.connect(self.clear_all)

        self._refresh_list()

    def add_files(self, paths: list[Path]) -> None:
        """Verilen medya dosyalarını sürelerini okuyarak sırayla listeye ekler."""
        for path in paths:
            try:
                info = probe_media(path)
            except UserFacingError as exc:
                QMessageBox.warning(self, S.DLG_WARN_TITLE, f"{path.name}: {exc.message_tr}")
                continue
            self._entries.append(
                MergeEntry(
                    path=path,
                    duration=info.duration,
                    width=info.width,
                    height=info.height,
                )
            )
        self._refresh_list()

    def ordered_paths(self) -> list[Path]:
        """Kullanıcının belirlediği sıradaki dosya yollarını döndürür."""
        return [entry.path for entry in self._entries]

    def move_selected_up(self) -> None:
        row = self.list_widget.currentRow()
        if row > 0:
            self._entries[row - 1], self._entries[row] = self._entries[row], self._entries[row - 1]
            self._refresh_list(select_row=row - 1)

    def move_selected_down(self) -> None:
        row = self.list_widget.currentRow()
        if 0 <= row < len(self._entries) - 1:
            self._entries[row + 1], self._entries[row] = self._entries[row], self._entries[row + 1]
            self._refresh_list(select_row=row + 1)

    def remove_selected(self) -> None:
        row = self.list_widget.currentRow()
        if 0 <= row < len(self._entries):
            self._entries.pop(row)
            self._refresh_list(select_row=min(row, len(self._entries) - 1))

    def clear_all(self) -> None:
        self._entries.clear()
        self._refresh_list()

    def _on_select_files(self) -> None:
        dlg_title = S.VIDEO_BTN_ADD_MULTI if self._is_video else S.AUDIO_BTN_ADD_MULTI
        file_filter = S.VIDEO_FILE_FILTER if self._is_video else S.AUDIO_FILE_FILTER
        files, _ = QFileDialog.getOpenFileNames(self, dlg_title, "", file_filter)
        if files:
            self.add_files([Path(f) for f in files])

    def _refresh_list(self, select_row: int = -1) -> None:
        self.list_widget.clear()
        total_sec = 0.0
        for idx, entry in enumerate(self._entries, start=1):
            total_sec += entry.duration
            clock = seconds_to_clock_text(entry.duration)
            if self._is_video:
                item_txt = S.VIDEO_MERGE_ITEM_FMT.format(
                    idx=idx,
                    name=entry.path.name,
                    clock=clock,
                    seconds=entry.duration,
                    width=entry.width or 0,
                    height=entry.height or 0,
                )
            else:
                item_txt = S.AUDIO_MERGE_ITEM_FMT.format(
                    idx=idx,
                    name=entry.path.name,
                    clock=clock,
                    seconds=entry.duration,
                )
            self.list_widget.addItem(item_txt)

        if 0 <= select_row < len(self._entries):
            self.list_widget.setCurrentRow(select_row)

        summary_fmt = S.VIDEO_MERGE_SUMMARY if self._is_video else S.AUDIO_MERGE_SUMMARY
        self.lbl_summary.setText(
            summary_fmt.format(
                count=len(self._entries),
                clock=seconds_to_clock_text(total_sec),
                seconds=total_sec,
            )
        )
        self.items_changed.emit(len(self._entries))
