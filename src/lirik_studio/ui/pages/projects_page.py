"""Mevcut / Kayıtlı Projeler arayüz sayfası (PRJ-01, PRJ-02).

Son kaydedilen veya açılan `project.json` projelerini listeler, eksik dosya kontrolü
yapar ve seçilen projeyi Çok Kanallı Stüdyo sayfasında açar.
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from lirik_studio.core.errors import UserFacingError
from lirik_studio.core.paths import PROJECTS_DIR, ensure_runtime_dirs
from lirik_studio.project.storage import get_recent_projects
from lirik_studio.ui import strings_tr as S


class ProjectsPage(QWidget):
    """Son projeleri listeleyen ve Stüdyo sayfasına yönlendiren ekran."""

    open_project_requested = Signal(Path)
    new_project_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._recent_entries: list[dict[str, str]] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 14, 24, 20)
        root.setSpacing(12)

        title_lbl = QLabel(S.PRJ_PAGE_TITLE, self)
        title_lbl.setStyleSheet("font-size: 22px; font-weight: bold; color: #f8fafc;")
        root.addWidget(title_lbl)

        btn_row = QHBoxLayout()
        self.btn_new = QPushButton(S.PRJ_BTN_NEW, self)
        self.btn_new.setStyleSheet(
            "background-color: #2563eb; color: #ffffff; font-weight: bold; padding: 7px 14px;"
        )
        self.btn_open_disk = QPushButton(S.PRJ_BTN_OPEN_DISK, self)
        self.btn_open_selected = QPushButton(S.PRJ_BTN_OPEN_SELECTED, self)
        self.btn_refresh = QPushButton(S.PRJ_BTN_REFRESH, self)

        btn_row.addWidget(self.btn_new)
        btn_row.addWidget(self.btn_open_disk)
        btn_row.addWidget(self.btn_open_selected)
        btn_row.addWidget(self.btn_refresh)
        btn_row.addStretch(1)
        root.addLayout(btn_row)

        self.table = QTableWidget(0, 3, self)
        self.table.setHorizontalHeaderLabels([S.PRJ_COL_NAME, S.PRJ_COL_PATH, S.PRJ_COL_DATE])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        root.addWidget(self.table, stretch=1)

        self.btn_new.clicked.connect(self.new_project_requested.emit)
        self.btn_open_disk.clicked.connect(self._on_open_from_disk)
        self.btn_open_selected.clicked.connect(self._on_open_selected)
        self.btn_refresh.clicked.connect(self.refresh_recent_list)
        self.table.cellDoubleClicked.connect(lambda _r, _c: self._on_open_selected())

        self.refresh_recent_list()

    def refresh_recent_list(self) -> None:
        """Son projeler dosyasını okur ve tabloyu günceller."""
        self._recent_entries = get_recent_projects()
        self.table.setRowCount(0)
        for entry in self._recent_entries:
            row = self.table.rowCount()
            self.table.insertRow(row)
            self.table.setItem(row, 0, QTableWidgetItem(entry.get("name", "")))
            self.table.setItem(row, 1, QTableWidgetItem(entry.get("path", "")))
            self.table.setItem(row, 2, QTableWidgetItem(entry.get("updated_at", "")))
        if self.table.rowCount() > 0:
            self.table.selectRow(0)

    def _on_open_from_disk(self) -> None:
        ensure_runtime_dirs()
        file_str, _ = QFileDialog.getOpenFileName(
            self, S.STU_BTN_OPEN_PROJ, str(PROJECTS_DIR), S.STU_PROJ_FILTER
        )
        if file_str:
            self.open_project_requested.emit(Path(file_str))

    def _on_open_selected(self) -> None:
        row = self.table.currentRow()
        if not (0 <= row < len(self._recent_entries)):
            return
        path_str = self._recent_entries[row].get("path", "")
        if not path_str:
            return
        target = Path(path_str)
        if not target.exists():
            QMessageBox.warning(self, S.DLG_WARN_TITLE, f"Proje dosyası bulunamadı:\n{target}")
            self.refresh_recent_list()
            return
        self.open_project_requested.emit(target)
