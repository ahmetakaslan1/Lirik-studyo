"""Yapay Zeka Ayarları penceresi: API anahtarı (.env), bağlantı testi ve model seçimi (AI-01, AI-03).

Kullanıcı uygulama içinden Gemini API anahtarını girebilir; anahtar varsayılan olarak
gizli (`••••`) görünür ve göz düğmesiyle (`👁 Göster / 🙈 Gizle`) açılıp kapatılabilir.
Anahtar yalnızca yerel `.env` dosyasına kaydedilir (Git'e, loga veya `app_config.json`'a girmez).
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from lirik_studio.ai.gemini_provider import (
    GeminiProvider,
    read_api_key_optional,
    save_api_key_to_env,
)
from lirik_studio.core.app_config import load_app_config, save_app_config
from lirik_studio.core.errors import UserFacingError
from lirik_studio.ui import strings_tr as S


class AISettingsDialog(QDialog):
    """API anahtarını (`.env`) ve `config/app_config.json` model ayarlarını yöneten pencere."""

    def __init__(
        self,
        parent: QWidget | None = None,
        env_path: Path | None = None,
        config_path: Path | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(S.AI_DLG_TITLE)
        self.setMinimumWidth(560)

        self._env_path = env_path
        self._config_path = config_path
        self._config = load_app_config(config_path)

        root = QVBoxLayout(self)
        root.setSpacing(12)
        form = QFormLayout()
        form.setSpacing(10)

        self.lbl_provider = QLabel(self._config.ai.provider, self)
        form.addRow(S.AI_LBL_PROVIDER, self.lbl_provider)

        # API Anahtarı kutusu (gizli) + Göz (Göster/Gizle) düğmesi
        key_row = QHBoxLayout()
        self.edit_api_key = QLineEdit(self)
        self.edit_api_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.edit_api_key.setPlaceholderText(S.AI_PLACEHOLDER_API_KEY)
        self.edit_api_key.setText(read_api_key_optional(self._env_path))
        key_row.addWidget(self.edit_api_key, stretch=1)

        self.btn_toggle_eye = QPushButton(S.AI_BTN_SHOW_KEY, self)
        self.btn_toggle_eye.setCheckable(True)
        self.btn_toggle_eye.toggled.connect(self._on_toggle_key_visibility)
        key_row.addWidget(self.btn_toggle_eye)
        form.addRow(S.AI_LBL_API_KEY, key_row)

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

        sec_note = QLabel(S.AI_SECURITY_NOTE, self)
        sec_note.setWordWrap(True)
        sec_note.setStyleSheet("color: #94a3b8; font-size: 12px;")
        root.addWidget(sec_note)

        btn_row = QHBoxLayout()
        self.btn_test = QPushButton(S.AI_BTN_TEST_CONN, self)
        self.btn_list = QPushButton(S.AI_BTN_LIST_MODELS, self)
        self.btn_save = QPushButton(S.AI_BTN_SAVE_CONFIG, self)
        self.btn_save.setStyleSheet(
            "background-color: #2563eb; color: #ffffff; font-weight: bold; padding: 8px 16px;"
        )
        btn_row.addWidget(self.btn_test)
        btn_row.addWidget(self.btn_list)
        btn_row.addWidget(self.btn_save)
        root.addLayout(btn_row)

        self.lbl_status = QLabel("", self)
        self.lbl_status.setWordWrap(True)
        self.lbl_status.setStyleSheet("color: #38bdf8; margin-top: 6px; font-weight: bold;")
        root.addWidget(self.lbl_status)

        self.btn_test.clicked.connect(self._on_test_connection)
        self.btn_list.clicked.connect(self._on_list_models)
        self.btn_save.clicked.connect(self._on_save)

    def _on_toggle_key_visibility(self, visible: bool) -> None:
        if visible:
            self.edit_api_key.setEchoMode(QLineEdit.EchoMode.Normal)
            self.btn_toggle_eye.setText(S.AI_BTN_HIDE_KEY)
        else:
            self.edit_api_key.setEchoMode(QLineEdit.EchoMode.Password)
            self.btn_toggle_eye.setText(S.AI_BTN_SHOW_KEY)

    def _persist_key_if_entered(self) -> None:
        entered = self.edit_api_key.text().strip()
        if entered:
            save_api_key_to_env(entered, self._env_path)

    def _on_test_connection(self) -> None:
        try:
            self._persist_key_if_entered()
            self._config.ai.model = self.combo_model.currentText().strip()
            provider = GeminiProvider(config=self._config, env_path=self._env_path)
            msg = provider.test_connection()
            self.lbl_status.setText(msg)
        except UserFacingError as exc:
            self.lbl_status.setText(exc.message_tr)
            QMessageBox.warning(self, S.DLG_WARN_TITLE, exc.message_tr)

    def _on_list_models(self) -> None:
        try:
            self._persist_key_if_entered()
            provider = GeminiProvider(config=self._config, env_path=self._env_path)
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
            save_api_key_to_env(self.edit_api_key.text(), self._env_path)
            self._config.ai.model = self.combo_model.currentText().strip()
            self._config.ai.timestamp_format = self.combo_time_fmt.currentText().strip()
            save_app_config(self._config, self._config_path)
            self.lbl_status.setText(S.AI_MSG_SAVED)
            self.accept()
        except UserFacingError as exc:
            QMessageBox.critical(self, S.DLG_ERROR_TITLE, exc.message_tr)
