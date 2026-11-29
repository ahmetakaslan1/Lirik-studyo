"""Yapay Zeka, API Anahtarı (.env) ve Klavye Kısayolları Ayarları penceresi (AI-01, AI-03).

1. Sekme (`🤖 Yapay Zeka ve API Anahtarı`):
   Kullanıcı uygulama içinden Gemini API anahtarını girebilir; anahtar varsayılan olarak
   gizli (`••••`) görünür ve göz düğmesiyle (`👁 Göster / 🙈 Gizle`) açılıp kapatılabilir.
   Anahtar yalnızca yerel `.env` dosyasına kaydedilir.
2. Sekme (`⌨ Klavye Kısayolları`):
   Tüm klasikleşmiş kısayollar (`Space`, `F`, `Delete`, `Ctrl+Left/Right`, `M`, `Ctrl+S/P/E/G`)
   listelenir, kullanıcı tarafından değiştirilebilir, kaydedilebilir ve "Emin misiniz? (Evet/Hayır)"
   onayıyla varsayılan değerlere sıfırlanabilir.
"""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QKeySequenceEdit,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from lirik_studio.ai.gemini_provider import (
    GeminiProvider,
    read_api_key_optional,
    save_api_key_to_env,
)
from lirik_studio.core.app_config import ShortcutsConfig, load_app_config, save_app_config
from lirik_studio.core.errors import UserFacingError
from lirik_studio.ui import strings_tr as S

SHORTCUT_FIELDS: tuple[tuple[str, str], ...] = (
    ("play_pause", S.SC_LBL_PLAY_PAUSE),
    ("fullscreen", S.SC_LBL_FULLSCREEN),
    ("delete_item", S.SC_LBL_DELETE_ITEM),
    ("move_up", S.SC_LBL_MOVE_UP),
    ("move_down", S.SC_LBL_MOVE_DOWN),
    ("mute_clip", S.SC_LBL_MUTE_CLIP),
    ("save_project", S.SC_LBL_SAVE_PROJECT),
    ("preview_scene", S.SC_LBL_PREVIEW_SCENE),
    ("export_video", S.SC_LBL_EXPORT_VIDEO),
    ("switch_view", S.SC_LBL_SWITCH_VIEW),
)


class AISettingsDialog(QDialog):
    """API anahtarını (`.env`), model ayarlarını ve klavye kısayollarını yöneten 2 sekmeli pencere."""

    def __init__(
        self,
        parent: QWidget | None = None,
        env_path: Path | None = None,
        config_path: Path | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(S.AI_DLG_TITLE)
        self.setMinimumWidth(620)

        self._env_path = env_path
        self._config_path = config_path
        self._config = load_app_config(config_path)
        self.shortcut_edits: dict[str, QKeySequenceEdit] = {}

        root = QVBoxLayout(self)
        root.setSpacing(10)

        self.tabs = QTabWidget(self)
        self.tabs.addTab(self._build_ai_tab(), S.AI_TAB_MODEL)
        self.tabs.addTab(self._build_shortcuts_tab(), S.AI_TAB_SHORTCUTS)
        root.addWidget(self.tabs)

        btn_row = QHBoxLayout()
        self.btn_reset_shortcuts = QPushButton(S.SC_BTN_RESET_DEFAULTS, self)
        self.btn_reset_shortcuts.clicked.connect(lambda: self.reset_shortcuts_to_default())
        btn_row.addWidget(self.btn_reset_shortcuts)
        btn_row.addStretch(1)

        self.btn_save = QPushButton(S.AI_BTN_SAVE_CONFIG, self)
        self.btn_save.setStyleSheet(
            "background-color: #2563eb; color: #ffffff; font-weight: bold; padding: 8px 18px;"
        )
        self.btn_save.clicked.connect(self._on_save)
        btn_row.addWidget(self.btn_save)
        root.addLayout(btn_row)

        self.lbl_status = QLabel("", self)
        self.lbl_status.setWordWrap(True)
        self.lbl_status.setStyleSheet("color: #38bdf8; margin-top: 4px; font-weight: bold;")
        root.addWidget(self.lbl_status)

    def _build_ai_tab(self) -> QWidget:
        tab = QWidget(self)
        layout = QVBoxLayout(tab)
        layout.setSpacing(10)
        form = QFormLayout()
        form.setSpacing(10)

        self.lbl_provider = QLabel(self._config.ai.provider, tab)
        form.addRow(S.AI_LBL_PROVIDER, self.lbl_provider)

        key_row = QHBoxLayout()
        self.edit_api_key = QLineEdit(tab)
        self.edit_api_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.edit_api_key.setPlaceholderText(S.AI_PLACEHOLDER_API_KEY)
        self.edit_api_key.setText(read_api_key_optional(self._env_path))
        key_row.addWidget(self.edit_api_key, stretch=1)

        self.btn_toggle_eye = QPushButton(S.AI_BTN_SHOW_KEY, tab)
        self.btn_toggle_eye.setCheckable(True)
        self.btn_toggle_eye.toggled.connect(self._on_toggle_key_visibility)
        key_row.addWidget(self.btn_toggle_eye)
        form.addRow(S.AI_LBL_API_KEY, key_row)

        self.combo_model = QComboBox(tab)
        self.combo_model.setEditable(True)
        self.combo_model.addItem(self._config.ai.model)
        self.combo_model.setCurrentText(self._config.ai.model)
        form.addRow(S.AI_LBL_MODEL, self.combo_model)

        self.combo_time_fmt = QComboBox(tab)
        self.combo_time_fmt.addItems(["mmss", "seconds"])
        self.combo_time_fmt.setCurrentText(self._config.ai.timestamp_format)
        form.addRow(S.AI_LBL_TIME_FMT, self.combo_time_fmt)
        layout.addLayout(form)

        sec_note = QLabel(S.AI_SECURITY_NOTE, tab)
        sec_note.setWordWrap(True)
        sec_note.setStyleSheet("color: #94a3b8; font-size: 12px;")
        layout.addWidget(sec_note)

        quota_box = QLabel(S.AI_QUOTA_INFO_FULL, tab)
        quota_box.setWordWrap(True)
        quota_box.setStyleSheet(
            "background-color: #172554; color: #dbeafe; border: 1px solid #3b82f6; "
            "border-radius: 6px; padding: 8px 10px; font-size: 12px;"
        )
        layout.addWidget(quota_box)

        ai_btns = QHBoxLayout()
        self.btn_test = QPushButton(S.AI_BTN_TEST_CONN, tab)
        self.btn_list = QPushButton(S.AI_BTN_LIST_MODELS, tab)
        self.btn_test.clicked.connect(self._on_test_connection)
        self.btn_list.clicked.connect(self._on_list_models)
        ai_btns.addWidget(self.btn_test)
        ai_btns.addWidget(self.btn_list)
        ai_btns.addStretch(1)
        layout.addLayout(ai_btns)
        layout.addStretch(1)
        return tab

    def _build_shortcuts_tab(self) -> QWidget:
        tab = QWidget(self)
        layout = QVBoxLayout(tab)
        layout.setSpacing(8)

        hint = QLabel(S.SC_HINT, tab)
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #94a3b8; font-size: 12px;")
        layout.addWidget(hint)

        form = QFormLayout()
        form.setSpacing(7)
        for field_name, label_tr in SHORTCUT_FIELDS:
            cur_val = getattr(self._config.shortcuts, field_name, "")
            editor = QKeySequenceEdit(QKeySequence(cur_val), tab)
            self.shortcut_edits[field_name] = editor
            form.addRow(label_tr, editor)

        layout.addLayout(form)
        layout.addStretch(1)
        return tab

    def _ask_reset_confirmation_dialog(self) -> bool:
        """Kullanıcıya Türkçe Evet / Hayır onay kutusu gösterir."""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(S.SC_CONFIRM_RESET_TITLE)
        box.setText(S.SC_CONFIRM_RESET_MSG)
        btn_yes = box.addButton(S.SC_BTN_YES, QMessageBox.ButtonRole.YesRole)
        btn_no = box.addButton(S.SC_BTN_NO, QMessageBox.ButtonRole.NoRole)
        box.setDefaultButton(btn_no)
        box.exec()
        return box.clickedButton() == btn_yes

    def reset_shortcuts_to_default(
        self, confirm_callback: Callable[[], bool] | None = None
    ) -> bool:
        """Onay alındığında tüm kısayol kutularını varsayılan değerlerine döndürür."""
        checker = confirm_callback or self._ask_reset_confirmation_dialog
        if not checker():
            return False
        defaults = ShortcutsConfig()
        for field_name, editor in self.shortcut_edits.items():
            def_seq = getattr(defaults, field_name, "")
            editor.setKeySequence(QKeySequence(def_seq))
        self.lbl_status.setText(S.SC_MSG_RESET_DONE)
        return True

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
            defaults = ShortcutsConfig()
            for field_name, editor in self.shortcut_edits.items():
                seq_txt = editor.keySequence().toString().strip()
                fallback = getattr(defaults, field_name, "")
                setattr(self._config.shortcuts, field_name, seq_txt or fallback)
            save_app_config(self._config, self._config_path)
            self.lbl_status.setText(S.AI_MSG_SAVED)
            self.accept()
        except UserFacingError as exc:
            QMessageBox.critical(self, S.DLG_ERROR_TITLE, exc.message_tr)
