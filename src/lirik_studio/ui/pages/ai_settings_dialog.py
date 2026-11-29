"""Yapay Zeka Ayarları penceresi: bağlantı testi, model listeleme ve model seçimi (AI-01, AI-03)."""
from __future__ import annotations

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from lirik_studio.ai.gemini_provider import GeminiProvider
from lirik_studio.core.app_config import load_app_config, save_app_config
from lirik_studio.core.errors import UserFacingError
from lirik_studio.ui import strings_tr as S


class AISettingsDialog(QDialog):
    """`config/app_config.json` model ayarlarını görüntüleyen, test eden ve güncelleyen pencere."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(S.AI_DLG_TITLE)
        self.setMinimumWidth(480)

        self._config = load_app_config()

        root = QVBoxLayout(self)
        form = QFormLayout()

        self.lbl_provider = QLabel(self._config.ai.provider, self)
        form.addRow(S.AI_LBL_PROVIDER, self.lbl_provider)

        self.combo_model = QComboBox(self)
        self.combo_model.setEditable(True)
        self.combo_model.addItem(self._config.ai.model)
        self.combo_model.setCurrentText(self._config.ai.model)
        form.addRow(S.AI_LBL_MODEL, self.combo_model)

        self.combo_time_fmt = QComboBox(self)
        self.combo_time_fmt.addItems(["mmss", "seconds"])
        self.combo_time_fmt.setCurrentText(self._config.ai.timestamp_format)
        form.addRow(S.AI_LBL_TIME_FMT, self.combo_time_fmt)

        root.addLayout(form)

        btn_row = QHBoxLayout()
        self.btn_test = QPushButton(S.AI_BTN_TEST_CONN, self)
        self.btn_list = QPushButton(S.AI_BTN_LIST_MODELS, self)
        self.btn_save = QPushButton(S.AI_BTN_SAVE_CONFIG, self)
        self.btn_save.setStyleSheet(
            "background-color: #2563eb; color: #ffffff; font-weight: bold;"
        )
        btn_row.addWidget(self.btn_test)
        btn_row.addWidget(self.btn_list)
        btn_row.addWidget(self.btn_save)
        root.addLayout(btn_row)

        self.lbl_status = QLabel("", self)
        self.lbl_status.setWordWrap(True)
        self.lbl_status.setStyleSheet("color: #38bdf8; margin-top: 6px;")
        root.addWidget(self.lbl_status)

        self.btn_test.clicked.connect(self._on_test_connection)
        self.btn_list.clicked.connect(self._on_list_models)
        self.btn_save.clicked.connect(self._on_save)

    def _on_test_connection(self) -> None:
        try:
            self._config.ai.model = self.combo_model.currentText().strip()
            provider = GeminiProvider(config=self._config)
            msg = provider.test_connection()
            self.lbl_status.setText(msg)
        except UserFacingError as exc:
            self.lbl_status.setText(exc.message_tr)
            QMessageBox.warning(self, S.DLG_WARN_TITLE, exc.message_tr)

    def _on_list_models(self) -> None:
        try:
            provider = GeminiProvider(config=self._config)
            models = provider.list_models()
            current = self.combo_model.currentText().strip()
            self.combo_model.clear()
            self.combo_model.addItems(models)
            if current in models:
                self.combo_model.setCurrentText(current)
            self.lbl_status.setText(f"{len(models)} kullanılabilir model listelendi.")
        except UserFacingError as exc:
            self.lbl_status.setText(exc.message_tr)
            QMessageBox.warning(self, S.DLG_WARN_TITLE, exc.message_tr)

    def _on_save(self) -> None:
        try:
            self._config.ai.model = self.combo_model.currentText().strip()
            self._config.ai.timestamp_format = self.combo_time_fmt.currentText().strip()
            save_app_config(self._config)
            self.lbl_status.setText(S.AI_MSG_SAVED)
            self.accept()
        except UserFacingError as exc:
            QMessageBox.critical(self, S.DLG_ERROR_TITLE, exc.message_tr)
