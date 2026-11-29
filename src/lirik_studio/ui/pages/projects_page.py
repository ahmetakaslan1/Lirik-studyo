"""Mevcut / Kayıtlı Projeler arayüz sayfası (PRJ-01, PRJ-02).

Son kaydedilen veya açılan `project.json` projelerini listeler; seçili projeyi
Stüdyoda açma, sağ tık menüsü veya düğmelerle klasörüne gitme, tek tek silme ve
"Emin misiniz? (Evet/Hayır)" onayıyla tüm listeyi temizleme özelliklerini sunar.
"""
from __future__ import annotations

from collections.abc import Callable
import os
from pathlib import Path
import subprocess

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMenu,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from lirik_studio.core.paths import PROJECTS_DIR, ensure_runtime_dirs
from lirik_studio.project.storage import (
    clear_recent_projects,
    get_recent_projects,
    remove_recent_project,
)
from lirik_studio.ui import strings_tr as S


class _ProjectsTableWidget(QTableWidget):
    delete_pressed = Signal()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        if event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self.delete_pressed.emit()
            event.accept()
            return
        super().keyPressEvent(event)


class ProjectsPage(QWidget):
    """Son projeleri listeleyen, klasörüne giden, silen ve Stüdyo sayfasına yönlendiren ekran."""

    open_project_requested = Signal(Path)
    new_project_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._recent_entries: list[dict[str, str]] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 12, 20, 16)
        root.setSpacing(10)

        header_row = QHBoxLayout()
        title_lbl = QLabel(S.PRJ_PAGE_TITLE, self)
        title_lbl.setStyleSheet("font-size: 20px; font-weight: bold; color: #f8fafc;")
        header_row.addWidget(title_lbl)
        header_row.addStretch(1)

        self.btn_clear_all = QPushButton(S.PRJ_BTN_CLEAR_ALL, self)
        self.btn_clear_all.setStyleSheet("color: #fca5a5; padding: 6px 12px;")
        header_row.addWidget(self.btn_clear_all)
        root.addLayout(header_row)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(6)
        self.btn_new = QPushButton(S.PRJ_BTN_NEW, self)
        self.btn_new.setStyleSheet(
            "background-color: #2563eb; color: #ffffff; font-weight: bold; padding: 6px 12px;"
        )
        self.btn_open_disk = QPushButton(S.PRJ_BTN_OPEN_DISK, self)
        self.btn_open_selected = QPushButton(S.PRJ_BTN_OPEN_SELECTED, self)
        self.btn_open_folder = QPushButton(S.PRJ_BTN_OPEN_FOLDER, self)
        self.btn_delete_selected = QPushButton(S.PRJ_BTN_DELETE_SELECTED, self)
        self.btn_refresh = QPushButton(S.PRJ_BTN_REFRESH, self)

        for btn in (
            self.btn_open_disk,
            self.btn_open_selected,
            self.btn_open_folder,
            self.btn_delete_selected,
            self.btn_refresh,
        ):
            btn.setStyleSheet("padding: 6px 10px;")

        btn_row.addWidget(self.btn_new)
        btn_row.addWidget(self.btn_open_disk)
        btn_row.addWidget(self.btn_open_selected)
        btn_row.addWidget(self.btn_open_folder)
        btn_row.addWidget(self.btn_delete_selected)
        btn_row.addWidget(self.btn_refresh)
        btn_row.addStretch(1)
        root.addLayout(btn_row)

        self.table = _ProjectsTableWidget(0, 3, self)
        self.table.setHorizontalHeaderLabels([S.PRJ_COL_NAME, S.PRJ_COL_PATH, S.PRJ_COL_DATE])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        root.addWidget(self.table, stretch=1)

        self.btn_new.clicked.connect(self.new_project_requested.emit)
        self.btn_open_disk.clicked.connect(self._on_open_from_disk)
        self.btn_open_selected.clicked.connect(self._on_open_selected)
        self.btn_open_folder.clicked.connect(self.open_selected_folder)
        self.btn_delete_selected.clicked.connect(lambda: self.delete_selected_entry())
        self.btn_clear_all.clicked.connect(lambda: self.clear_all_entries())
        self.btn_refresh.clicked.connect(self.refresh_recent_list)
        self.table.cellDoubleClicked.connect(lambda _r, _c: self._on_open_selected())
        self.table.delete_pressed.connect(lambda: self.delete_selected_entry())
        self.table.customContextMenuRequested.connect(self._on_table_context_menu)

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

    def _selected_entry(self) -> dict[str, str] | None:
        row = self.table.currentRow()
        if 0 <= row < len(self._recent_entries):
            return self._recent_entries[row]
        return None

    def _ask_yes_no(self, title: str, msg: str) -> bool:
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(title)
        box.setText(msg)
        btn_yes = box.addButton(S.SC_BTN_YES, QMessageBox.ButtonRole.YesRole)
        btn_no = box.addButton(S.SC_BTN_NO, QMessageBox.ButtonRole.NoRole)
        box.setDefaultButton(btn_no)
        box.exec()
        return box.clickedButton() == btn_yes

    def open_selected_folder(self) -> Path | None:
        """Seçili proje dosyasının bulunduğu klasörü Windows Gezgini'nde açar."""
        entry = self._selected_entry()
        if not entry:
            return None
        target = Path(entry.get("path", ""))
        folder = target.parent if target.parent.exists() else PROJECTS_DIR
        if os.name == "nt":
            try:
                if target.exists():
                    subprocess.Popen(["explorer", "/select,", str(target.resolve())])
                else:
                    os.startfile(str(folder))  # type: ignore[attr-defined]
            except Exception:  # noqa: BLE001
                pass
        return folder

    def delete_selected_entry(
        self,
        confirm_callback: Callable[[], bool] | None = None,
        also_delete_file: bool = False,
    ) -> bool:
        """Seçili projeyi onay alarak son projeler listesinden (isteğe bağlı diskten) siler."""
        entry = self._selected_entry()
        if not entry:
            return False
        name = entry.get("name", "")
        checker = confirm_callback or (
            lambda: self._ask_yes_no(
                S.PRJ_CONFIRM_DELETE_TITLE, S.PRJ_CONFIRM_DELETE_MSG.format(name=name)
            )
        )
        if not checker():
            return False
        path_str = entry.get("path", "")
        if also_delete_file and path_str:
            try:
                Path(path_str).unlink(missing_ok=True)
            except OSError:
                pass
        remove_recent_project(path_str)
        self.refresh_recent_list()
        return True

    def clear_all_entries(self, confirm_callback: Callable[[], bool] | None = None) -> bool:
        """Onay alındığında tüm son projeler listesini temizler."""
        if not self._recent_entries:
            return False
        checker = confirm_callback or (
            lambda: self._ask_yes_no(S.PRJ_CONFIRM_CLEAR_TITLE, S.PRJ_CONFIRM_CLEAR_MSG)
        )
        if not checker():
            return False
        clear_recent_projects()
        self.refresh_recent_list()
        return True

    def _on_table_context_menu(self, pos: QPoint) -> None:
        index = self.table.indexAt(pos)
        if not index.isValid():
            return
        self.table.selectRow(index.row())
        menu = QMenu(self)
        act_open = menu.addAction(S.PRJ_BTN_OPEN_SELECTED)
        act_folder = menu.addAction(S.PRJ_BTN_OPEN_FOLDER)
        menu.addSeparator()
        act_del = menu.addAction(S.PRJ_BTN_DELETE_SELECTED)
        chosen = menu.exec(self.table.viewport().mapToGlobal(pos))
        if chosen == act_open:
            self._on_open_selected()
        elif chosen == act_folder:
            self.open_selected_folder()
        elif chosen == act_del:
            self.delete_selected_entry()

    def _on_open_from_disk(self) -> None:
        ensure_runtime_dirs()
        file_str, _ = QFileDialog.getOpenFileName(
            self, S.STU_BTN_OPEN_PROJ, str(PROJECTS_DIR), S.STU_PROJ_FILTER
        )
        if file_str:
            self.open_project_requested.emit(Path(file_str))

    def _on_open_selected(self) -> None:
        entry = self._selected_entry()
        if not entry:
            return
        path_str = entry.get("path", "")
        if not path_str:
            return
        target = Path(path_str)
        if not target.exists():
            QMessageBox.warning(self, S.DLG_WARN_TITLE, f"Proje dosyası bulunamadı:\n{target}")
            remove_recent_project(path_str)
            self.refresh_recent_list()
            return
        self.open_project_requested.emit(target)
