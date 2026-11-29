"""Ana uygulama penceresi: üst gezinti çubuğunu ve kaydırılabilir sayfa yığınını yönetir.

Başlangıçta `config/app_config.json` ayarlarını ve FFmpeg varlığını kontrol eder;
tüm sayfalar `QScrollArea` içinde olduğundan küçük ekranlarda bile aşağı kaydırılabilir.
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from lirik_studio.core.app_config import AppConfig, load_app_config
from lirik_studio.core.app_state import AppState
from lirik_studio.core.errors import FFmpegMissingError, UserFacingError
from lirik_studio.core.ffmpeg_probe import ensure_ffmpeg_binaries
from lirik_studio.core.paths import APP_ICON_ICO, APP_ICON_PNG
from lirik_studio.modules.studio_export import clear_studio_render_cache
from lirik_studio.ui import strings_tr as S
from lirik_studio.ui.home_screen import HomeScreen
from lirik_studio.ui.pages.ai_settings_dialog import AISettingsDialog
from lirik_studio.ui.pages.audio_cutter_page import AudioCutterPage
from lirik_studio.ui.pages.lyrics_sync_page import LyricsSyncPage
from lirik_studio.ui.pages.projects_page import ProjectsPage
from lirik_studio.ui.pages.studio_page import StudioPage
from lirik_studio.ui.pages.subtitles_page import SubtitlesPage
from lirik_studio.ui.pages.video_cutter_page import VideoCutterPage


def _wrap_in_scroll(page: QWidget, parent: QWidget) -> QScrollArea:
    """Verilen sayfayı dikey/yatay kaydırılabilir (`QScrollArea`) kapsayıcıya alır."""
    scroll = QScrollArea(parent)
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.Shape.NoFrame)
    scroll.setWidget(page)
    return scroll


class MainWindow(QMainWindow):
    """Lirik Stüdyo ana penceresi."""

    def __init__(self, check_ffmpeg_on_startup: bool = True) -> None:
        super().__init__()
        self.setWindowTitle(S.APP_TITLE)
        icon_path = APP_ICON_ICO if APP_ICON_ICO.exists() else APP_ICON_PNG
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))
        self.resize(1120, 720)
        self._apply_theme()

        self.app_state = AppState(self)
        self.app_config: AppConfig | None = None
        self._nav_history: list[str] = ["home"]

        central = QWidget(self)
        self.setCentralWidget(central)
        root_layout = QVBoxLayout(central)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # Üst gezinti çubuğu (Geri Dön yığını + Ana Ekran + Yapay Zeka Ayarları)
        top_bar = QWidget(self)
        top_bar.setStyleSheet("background-color: #0f172a; border-bottom: 1px solid #1e293b;")
        top_layout = QHBoxLayout(top_bar)
        top_layout.setContentsMargins(18, 10, 18, 10)
        top_layout.setSpacing(8)

        self.btn_back = QPushButton(S.BTN_BACK, self)
        self.btn_back.setVisible(False)
        self.btn_back.clicked.connect(self.go_back)
        top_layout.addWidget(self.btn_back)

        self.btn_home = QPushButton(S.BTN_HOME, self)
        self.btn_home.setVisible(False)
        self.btn_home.clicked.connect(self.show_home)
        top_layout.addWidget(self.btn_home)

        top_layout.addStretch(1)
        self.lbl_model_badge = QLabel("", self)
        self.lbl_model_badge.setStyleSheet("color: #94a3b8; font-size: 12px;")
        top_layout.addWidget(self.lbl_model_badge)

        self.btn_ai_quota_info = QPushButton(S.BTN_AI_QUOTA_INFO, self)
        self.btn_ai_quota_info.setStyleSheet("padding: 5px 10px; font-size: 12px; color: #bae6fd;")
        self.btn_ai_quota_info.clicked.connect(self.show_ai_quota_info)
        top_layout.addWidget(self.btn_ai_quota_info)

        self.btn_ai_settings = QPushButton(S.BTN_AI_SETTINGS, self)
        self.btn_ai_settings.clicked.connect(self.open_ai_settings)
        top_layout.addWidget(self.btn_ai_settings)
        root_layout.addWidget(top_bar)

        # Kaydırılabilir sayfa yığını
        self.stack = QStackedWidget(self)
        self.home_screen = HomeScreen(self)
        self.audio_cutter_page = AudioCutterPage(self.app_state, self)
        self.video_cutter_page = VideoCutterPage(self.app_state, self)
        self.subtitles_page = SubtitlesPage(self.app_state, self)
        self.lyrics_sync_page = LyricsSyncPage(self.app_state, self)
        self.studio_page = StudioPage(self.app_state, self)
        self.projects_page = ProjectsPage(self)

        self._home_scroll = _wrap_in_scroll(self.home_screen, self)
        self._audio_scroll = _wrap_in_scroll(self.audio_cutter_page, self)
        self._video_scroll = _wrap_in_scroll(self.video_cutter_page, self)
        self._subtitles_scroll = _wrap_in_scroll(self.subtitles_page, self)
        self._lyrics_scroll = _wrap_in_scroll(self.lyrics_sync_page, self)
        self._studio_scroll = _wrap_in_scroll(self.studio_page, self)
        self._projects_scroll = _wrap_in_scroll(self.projects_page, self)

        self.stack.addWidget(self._home_scroll)
        self.stack.addWidget(self._audio_scroll)
        self.stack.addWidget(self._video_scroll)
        self.stack.addWidget(self._subtitles_scroll)
        self.stack.addWidget(self._lyrics_scroll)
        self.stack.addWidget(self._studio_scroll)
        self.stack.addWidget(self._projects_scroll)
        root_layout.addWidget(self.stack, stretch=1)

        self.home_screen.module_selected.connect(self.open_module)
        self.lyrics_sync_page.mood_theme_applied.connect(self.studio_page.apply_suggested_theme)
        self.projects_page.new_project_requested.connect(self._on_new_project_from_projects_page)
        self.projects_page.open_project_requested.connect(self._on_open_project_from_projects_page)
        self._load_config()

        if check_ffmpeg_on_startup:
            self.verify_ffmpeg()

    def _load_config(self) -> None:
        try:
            self.app_config = load_app_config()
            self.lbl_model_badge.setText(
                S.STATUS_MODEL_BADGE.format(
                    provider=self.app_config.ai.provider,
                    model=self.app_config.ai.model,
                )
            )
        except UserFacingError as exc:
            self.lbl_model_badge.setText(exc.message_tr)

    def verify_ffmpeg(self) -> bool:
        """Sistemde FFmpeg ve ffprobe olup olmadığını kontrol eder; yoksa Türkçe uyarı gösterir."""
        try:
            ensure_ffmpeg_binaries()
            return True
        except FFmpegMissingError as exc:
            QMessageBox.warning(self, S.DLG_WARN_TITLE, f"{S.MSG_FFMPEG_MISSING}\n\n{exc.message_tr}")
            return False

    def _stop_all_players_and_previews(self) -> bool:
        """Aktif modülden ayrılırken oynatıcıları durdurur ve önizleme işlerini sonlandırır."""
        if not self.studio_page.on_page_leave():
            return False
        for page in (
            self.audio_cutter_page,
            self.video_cutter_page,
            self.subtitles_page,
            self.lyrics_sync_page,
        ):
            player = getattr(page, "_player", None)
            if player is not None:
                player.stop()
        return True

    def _switch_to_module_widget(self, module_key: str) -> None:
        mapping = {
            "home": self._home_scroll,
            "audio_cutter": self._audio_scroll,
            "video_cutter": self._video_scroll,
            "subtitles": self._subtitles_scroll,
            "lyrics_sync": self._lyrics_scroll,
            "studio": self._studio_scroll,
            "project": self._projects_scroll,
        }
        if module_key == "project":
            self.projects_page.refresh_recent_list()
        target = mapping.get(module_key, self._home_scroll)
        self.stack.setCurrentWidget(target)
        is_home = module_key == "home"
        self.btn_back.setVisible(not is_home)
        self.btn_home.setVisible(not is_home)

    def show_home(self) -> None:
        if not self._stop_all_players_and_previews():
            return
        self._nav_history = ["home"]
        self._switch_to_module_widget("home")

    def go_back(self) -> None:
        """Bir önceki ekrana döner (ör. Kayıtlı Projeler -> Stüdyo -> Geri => Kayıtlı Projeler)."""
        if not self._stop_all_players_and_previews():
            return
        if len(self._nav_history) > 1:
            self._nav_history.pop()
        prev_key = self._nav_history[-1] if self._nav_history else "home"
        self._switch_to_module_widget(prev_key)

    def closeEvent(self, event) -> None:  # noqa: N802
        if not self._stop_all_players_and_previews():
            event.ignore()
            return
        clear_studio_render_cache()
        super().closeEvent(event)

    def open_module(self, module_key: str) -> None:
        """Ana ekrandaki baloncuk anahtarına göre ilgili modül sayfasını açar ve gezinti geçmişini korur."""
        if not self._nav_history or self._nav_history[-1] != module_key:
            if not self._stop_all_players_and_previews():
                return
            self._nav_history.append(module_key)
        self._switch_to_module_widget(module_key)

    def _on_new_project_from_projects_page(self) -> None:
        self.studio_page.start_new_project()
        self.open_module("studio")

    def _on_open_project_from_projects_page(self, project_path: Path) -> None:
        self.studio_page.load_project_from_path(project_path)
        self.open_module("studio")

    def show_ai_quota_info(self) -> None:
        """Gemini API kotasının nerelerde kullanıldığını açıkça gösteren bilgi penceresi açar."""
        QMessageBox.information(self, S.AI_QUOTA_INFO_TITLE, S.AI_QUOTA_INFO_FULL)

    def open_ai_settings(self) -> None:
        """Yapay zeka ve kısayol ayarları penceresini açar; kaydedilirse rozeti ve kısayolları yeniler."""
        dlg = AISettingsDialog(self)
        if dlg.exec():
            self._load_config()
            self.studio_page.reload_shortcuts(self.app_config)

    def _apply_theme(self) -> None:
        self.setStyleSheet(
            """
            QMainWindow, QWidget {
                background-color: #0b1120;
                color: #f1f5f9;
                font-family: "Segoe UI", "Noto Sans", sans-serif;
                font-size: 14px;
            }
            QLabel, QCheckBox {
                background-color: transparent;
            }
            QPushButton {
                background-color: #1e293b;
                color: #f8fafc;
                border: 1px solid #334155;
                border-radius: 7px;
                padding: 7px 14px;
            }
            QPushButton:hover:enabled {
                background-color: #334155;
            }
            QPushButton:disabled {
                background-color: #0f172a;
                color: #475569;
                border-color: #1e293b;
            }
            QTabBar::tab {
                background-color: #141d2f;
                color: #cbd5e1;
                border: 1px solid #1e293b;
                border-top-left-radius: 7px;
                border-top-right-radius: 7px;
                padding: 8px 16px;
                margin-right: 4px;
                font-weight: bold;
            }
            QTabBar::tab:selected {
                background-color: #1e3a8a;
                color: #ffffff;
                border-color: #3b82f6;
            }
            QDoubleSpinBox, QSpinBox, QComboBox, QListWidget, QLineEdit, QTableWidget {
                background-color: #1e293b;
                border: 1px solid #334155;
                border-radius: 6px;
                padding: 5px 8px;
                color: #f8fafc;
            }
            QGroupBox {
                border: 1px solid #1e293b;
                border-radius: 8px;
                margin-top: 8px;
                padding: 10px;
            }
            QProgressBar {
                background-color: #1e293b;
                border: 1px solid #334155;
                border-radius: 6px;
                text-align: center;
                color: #f8fafc;
                height: 20px;
            }
            QProgressBar::chunk {
                background-color: #2563eb;
                border-radius: 5px;
            }
            """
        )
