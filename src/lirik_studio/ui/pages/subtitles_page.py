"""Hızlı Altyazı Gömme ve Biçim Dönüştürücü arayüz sayfası (ALT-01..04).

Video ve altyazı (`.srt/.lrc/.vtt`) seçer, biçimler arası dönüştürür, dinamik stil
uygular, 5 sn hızlı önizleme üretip oynatır ve filigransız kalıcı gömer.
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from lirik_studio.core.app_state import AppState
from lirik_studio.core.errors import UserFacingError
from lirik_studio.core.ffmpeg_probe import probe_media
from lirik_studio.core.job_runner import BackgroundJob
from lirik_studio.core.paths import EXPORTS_DIR, create_temp_file_path, ensure_runtime_dirs
from lirik_studio.formats.srt import SubtitleLine
from lirik_studio.modules.subtitles import (
    burn_subtitles_to_video,
    load_subtitle_file,
    render_subtitle_preview,
    save_subtitle_file,
)
from lirik_studio.ui import strings_tr as S
from lirik_studio.ui.widgets.media_player_widget import MediaPlayerWidget
from lirik_studio.ui.widgets.subtitle_style_widget import SubtitleStyleWidget
from lirik_studio.ui.widgets.time_input_widget import DualTimeInputWidget, seconds_to_clock_text


class SubtitlesPage(QWidget):
    """Altyazı gömme, önizleme ve SRT/LRC/VTT dönüştürme sayfası."""

    def __init__(self, app_state: AppState, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._app_state = app_state
        self._video_path: Path | None = None
        self._video_duration: float = 0.0
        self._subtitle_path: Path | None = None
        self._subtitle_lines: list[SubtitleLine] = []
        self._last_output_path: Path | None = None
        self._active_job: BackgroundJob | None = None
        self._is_preview_job: bool = False

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 12, 24, 16)
        root.setSpacing(10)

        title_lbl = QLabel(S.SUB_PAGE_TITLE, self)
        title_lbl.setStyleSheet("font-size: 22px; font-weight: bold; color: #f8fafc;")
        root.addWidget(title_lbl)

        # 1. Video seçim satırı
        vid_row = QHBoxLayout()
        self._btn_select_video = QPushButton(S.SUB_BTN_SELECT_VIDEO, self)
        self._lbl_video_info = QLabel(S.SUB_NO_VIDEO, self)
        self._lbl_video_info.setStyleSheet("color: #cbd5e1;")
        vid_row.addWidget(self._btn_select_video)
        vid_row.addWidget(self._lbl_video_info, stretch=1)
        root.addLayout(vid_row)

        # 2. Altyazı seçim ve biçim dönüştürme satırı
        sub_row = QHBoxLayout()
        self._btn_select_sub = QPushButton(S.SUB_BTN_SELECT_SUB, self)
        self._lbl_sub_info = QLabel(S.SUB_NO_SUB, self)
        self._lbl_sub_info.setStyleSheet("color: #cbd5e1;")
        self._btn_convert_sub = QPushButton(S.SUB_BTN_CONVERT, self)
        self._btn_convert_sub.setEnabled(False)
        sub_row.addWidget(self._btn_select_sub)
        sub_row.addWidget(self._lbl_sub_info, stretch=1)
        sub_row.addWidget(self._btn_convert_sub)
        root.addLayout(sub_row)

        # Video oynatıcı
        self._player = MediaPlayerWidget(show_video=True, parent=self)
        root.addWidget(self._player)

        # Dinamik stil düzenleyici
        self.style_widget = SubtitleStyleWidget(self)
        root.addWidget(self.style_widget)

        # Önizleme ve Kalıcı Gömme satırı
        act_row = QHBoxLayout()
        act_row.addWidget(QLabel(S.SUB_LBL_PREVIEW_START, self))
        self._spin_preview_start = DualTimeInputWidget(self)
        act_row.addWidget(self._spin_preview_start)

        btn_from_player = QPushButton(S.BTN_SET_START_FROM_PLAYER, self)
        btn_from_player.clicked.connect(
            lambda: self._spin_preview_start.setValue(self._player.current_seconds())
        )
        act_row.addWidget(btn_from_player)

        self._btn_preview = QPushButton(S.SUB_BTN_PREVIEW, self)
        self._btn_preview.setEnabled(False)
        act_row.addWidget(self._btn_preview)

        self._btn_burn = QPushButton(S.SUB_BTN_BURN_SAVE, self)
        self._btn_burn.setEnabled(False)
        self._btn_burn.setStyleSheet(
            "background-color: #2563eb; color: #ffffff; font-weight: bold; padding: 7px 14px;"
        )
        act_row.addWidget(self._btn_burn)
        act_row.addStretch(1)
        root.addLayout(act_row)

        # Alt kontrol ve ilerleme
        bottom_row = QHBoxLayout()
        self._btn_cancel = QPushButton(S.BTN_CANCEL, self)
        self._btn_cancel.setEnabled(False)
        self._btn_send_studio = QPushButton(S.BTN_SEND_TO_STUDIO, self)
        self._btn_send_studio.setEnabled(False)
        bottom_row.addWidget(self._btn_cancel)
        bottom_row.addWidget(self._btn_send_studio)
        bottom_row.addStretch(1)
        root.addLayout(bottom_row)

        self._progress = QProgressBar(self)
        self._progress.setRange(0, 100)
        self._progress.setValue(0)
        root.addWidget(self._progress)

        self._lbl_status = QLabel(S.STATUS_READY, self)
        self._lbl_status.setStyleSheet("color: #94a3b8;")
        root.addWidget(self._lbl_status)

        self._btn_select_video.clicked.connect(self._on_select_video)
        self._btn_select_sub.clicked.connect(self._on_select_subtitle)
        self._btn_convert_sub.clicked.connect(self._on_convert_subtitle)
        self._btn_preview.clicked.connect(self._on_preview_clicked)
        self._btn_burn.clicked.connect(self._on_burn_clicked)
        self._btn_cancel.clicked.connect(self._on_cancel_clicked)
        self._btn_send_studio.clicked.connect(self._on_send_to_studio)

    def load_video(self, path: Path) -> None:
        try:
            info = probe_media(path)
        except UserFacingError as exc:
            QMessageBox.critical(self, S.DLG_ERROR_TITLE, exc.message_tr)
            return

        self._video_path = path
        self._video_duration = info.duration
        self._lbl_video_info.setText(
            S.VIDEO_FILE_INFO.format(
                name=path.name,
                clock=seconds_to_clock_text(info.duration),
                duration=info.duration,
                width=info.width or 0,
                height=info.height or 0,
            )
        )
        self._spin_preview_start.setMaximum(max(0.1, info.duration))
        self._spin_preview_start.setValue(0.0)
        self._player.load_media(path, known_duration_sec=info.duration)
        self._update_buttons()

    def load_subtitle(self, path: Path) -> None:
        try:
            lines = load_subtitle_file(path)
        except UserFacingError as exc:
            QMessageBox.critical(self, S.DLG_ERROR_TITLE, exc.message_tr)
            return

        self._subtitle_path = path
        self._subtitle_lines = lines
        self._lbl_sub_info.setText(S.SUB_FILE_INFO.format(name=path.name, count=len(lines)))
        self._btn_convert_sub.setEnabled(bool(lines))
        self._btn_send_studio.setEnabled(bool(lines) or self._last_output_path is not None)
        self._btn_send_studio.setText(
            S.SUB_BTN_SEND_VIDEO_STUDIO if self._last_output_path is not None else S.SUB_BTN_SEND_SUB_STUDIO
        )
        self._update_buttons()

    def _on_select_video(self) -> None:
        file_str, _ = QFileDialog.getOpenFileName(self, S.SUB_BTN_SELECT_VIDEO, "", S.VIDEO_FILE_FILTER)
        if file_str:
            self.load_video(Path(file_str))

    def _on_select_subtitle(self) -> None:
        file_str, _ = QFileDialog.getOpenFileName(self, S.SUB_BTN_SELECT_SUB, "", S.SUB_FILE_FILTER)
        if file_str:
            self.load_subtitle(Path(file_str))

    def _on_convert_subtitle(self) -> None:
        if not self._subtitle_lines or self._subtitle_path is None:
            return
        ensure_runtime_dirs()
        save_str, selected_filter = QFileDialog.getSaveFileName(
            self,
            S.SUB_DLG_CONVERT_TITLE,
            str(EXPORTS_DIR / f"{self._subtitle_path.stem}.srt"),
            S.SUB_CONVERT_FILTER,
        )
        if not save_str:
            return
        target = Path(save_str)
        fmt = target.suffix.lstrip(".").lower()
        if not fmt:
            fmt = "lrc" if "lrc" in selected_filter.lower() else ("vtt" if "vtt" in selected_filter.lower() else "srt")
        try:
            saved = save_subtitle_file(target, self._subtitle_lines, fmt=fmt)
            self._lbl_status.setText(S.STATUS_COMPLETED.format(path=saved))
        except UserFacingError as exc:
            QMessageBox.critical(self, S.DLG_ERROR_TITLE, exc.message_tr)

    def _on_preview_clicked(self) -> None:
        if self._video_path is None or not self._subtitle_lines:
            return
        preview_out = create_temp_file_path(suffix=".mp4", prefix="sub_preview_")
        self.start_preview_job(preview_out, self._spin_preview_start.value())

    def start_preview_job(self, output_path: Path, start_sec: float) -> None:
        if self._video_path is None or not self._subtitle_lines:
            return
        vid = self._video_path
        lines = list(self._subtitle_lines)
        style = self.style_widget.current_style()
        fonts = self.style_widget.custom_font_files()
        self._is_preview_job = True
        self._run_job(
            lambda p, c: render_subtitle_preview(
                vid, lines, style, output_path, preview_start_sec=start_sec, extra_fonts=fonts,
                progress_callback=p, cancel_check=c,
            )
        )

    def _on_burn_clicked(self) -> None:
        if self._video_path is None or not self._subtitle_lines:
            return
        ensure_runtime_dirs()
        default_name = f"{self._video_path.stem}_altyazili.mp4"
        save_str, _ = QFileDialog.getSaveFileName(
            self, S.SUB_DLG_BURN_SAVE_TITLE, str(EXPORTS_DIR / default_name), S.VIDEO_SAVE_FILTER
        )
        if not save_str:
            return
        self.start_burn_job(Path(save_str))

    def start_burn_job(self, output_path: Path) -> None:
        if self._video_path is None or not self._subtitle_lines:
            return
        vid = self._video_path
        lines = list(self._subtitle_lines)
        style = self.style_widget.current_style()
        fonts = self.style_widget.custom_font_files()
        self._is_preview_job = False
        self._run_job(
            lambda p, c: burn_subtitles_to_video(
                vid, lines, style, output_path, extra_fonts=fonts, progress_callback=p, cancel_check=c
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
            self._lbl_status.setText(S.STATUS_COMPLETED.format(path=result_path))
            if self._is_preview_job:
                self._player.load_media(result_path, known_duration_sec=5.0)
                self._player.toggle_play_pause()
            else:
                self._last_output_path = result_path
                self._player.load_media(result_path, known_duration_sec=self._video_duration)
                self._btn_send_studio.setText(S.SUB_BTN_SEND_VIDEO_STUDIO)
                self._btn_send_studio.setEnabled(True)

    def _on_job_failed(self, message_tr: str, _detail: str) -> None:
        self._set_busy(False)
        self._lbl_status.setText(message_tr)
        QMessageBox.critical(self, S.DLG_ERROR_TITLE, message_tr)

    def _on_job_cancelled(self) -> None:
        self._set_busy(False)
        self._progress.setValue(0)
        self._lbl_status.setText(S.STATUS_CANCELLED)

    def _on_send_to_studio(self) -> None:
        if self._last_output_path is not None:
            self._app_state.video_ready_for_studio.emit(self._last_output_path)
            self._lbl_status.setText(S.STATUS_SENT_TO_STUDIO.format(name=self._last_output_path.name))
        elif self._subtitle_path is not None:
            self._app_state.subtitle_ready_for_studio.emit(self._subtitle_path)
            self._lbl_status.setText(S.STATUS_SENT_TO_STUDIO.format(name=self._subtitle_path.name))

    def _update_buttons(self) -> None:
        ready = self._video_path is not None and bool(self._subtitle_lines)
        self._btn_preview.setEnabled(ready)
        self._btn_burn.setEnabled(ready)

    def _set_busy(self, busy: bool) -> None:
        self._btn_select_video.setEnabled(not busy)
        self._btn_select_sub.setEnabled(not busy)
        self._btn_preview.setEnabled(not busy and self._video_path is not None and bool(self._subtitle_lines))
        self._btn_burn.setEnabled(not busy and self._video_path is not None and bool(self._subtitle_lines))
        self._btn_cancel.setEnabled(busy)
        if busy:
            self._progress.setValue(0)
            self._lbl_status.setText(S.STATUS_PROCESSING)
