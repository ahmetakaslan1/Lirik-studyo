"""MP3 / Ses Kırpıcı & Birleştirici arayüz sayfası (SES-01 ve SES-02).

Varsayılan olarak "1. ✂ Ses Kırpıcı / Kesici" sekmesiyle açılır; ikinci sekmede
"2. ➕ Çoklu Ses / MP3 Birleştirici" ile birden fazla müziği istenen sırayla birleştirir.
"""
from __future__ import annotations

from pathlib import Path
import shutil

from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from lirik_studio.core.app_state import AppState
from lirik_studio.core.errors import UserFacingError
from lirik_studio.core.ffmpeg_probe import probe_media
from lirik_studio.core.job_runner import BackgroundJob
from lirik_studio.core.paths import EXPORTS_DIR, ensure_runtime_dirs
from lirik_studio.modules.audio_cutter import cut_audio, merge_audio_files
from lirik_studio.ui import strings_tr as S
from lirik_studio.ui.widgets.job_progress_helper import JobProgressHelper
from lirik_studio.ui.widgets.media_player_widget import MediaPlayerWidget
from lirik_studio.ui.widgets.merge_list_widget import MergeListWidget
from lirik_studio.ui.widgets.time_input_widget import DualTimeInputWidget, seconds_to_clock_text
from lirik_studio.ui.widgets.trim_bar_widget import TrimBarWidget


class AudioCutterPage(QWidget):
    """Ses kırpma/kesme ve çoklu ses birleştirme ekranı."""

    def __init__(self, app_state: AppState, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._app_state = app_state
        self._input_path: Path | None = None
        self._last_output_path: Path | None = None
        self._active_job: BackgroundJob | None = None
        self._syncing_range: bool = False

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 14, 24, 20)
        root.setSpacing(10)

        title_lbl = QLabel(S.AUDIO_PAGE_TITLE, self)
        title_lbl.setStyleSheet("font-size: 22px; font-weight: bold; color: #f8fafc;")
        root.addWidget(title_lbl)

        # Varsayılan 1. sekme: Kırpıcı, 2. sekme: Çoklu Birleştirici
        self._tabs = QTabWidget(self)
        self._tabs.addTab(self._build_cutter_tab(), S.AUDIO_TAB_CUTTER)
        self._tabs.addTab(self._build_merger_tab(), S.AUDIO_TAB_MERGER)
        root.addWidget(self._tabs)

        # Ortak alt kontrol satırı (İptal, Bilgisayara İndir, Stüdyoya Gönder, İlerleme)
        action_row = QHBoxLayout()
        self._btn_cancel = QPushButton(S.BTN_CANCEL, self)
        self._btn_cancel.setEnabled(False)
        self._btn_download = QPushButton(S.BTN_DOWNLOAD_OUTPUT, self)
        self._btn_download.setEnabled(False)
        self._btn_download.setStyleSheet(
            "background-color: #16a34a; color: #ffffff; font-weight: bold; padding: 7px 14px;"
        )
        self._btn_send_studio = QPushButton(S.BTN_SEND_TO_STUDIO, self)
        self._btn_send_studio.setEnabled(False)
        action_row.addWidget(self._btn_cancel)
        action_row.addWidget(self._btn_download)
        action_row.addWidget(self._btn_send_studio)
        action_row.addStretch(1)
        root.addLayout(action_row)

        self._progress = QProgressBar(self)
        self._progress.setRange(0, 100)
        self._progress.setValue(0)
        root.addWidget(self._progress)

        self._lbl_status = QLabel(S.STATUS_READY, self)
        self._lbl_status.setStyleSheet("color: #94a3b8;")
        root.addWidget(self._lbl_status)
        self._progress_helper = JobProgressHelper(self._progress, self._lbl_status, self)
        root.addStretch(1)

        self._btn_cancel.clicked.connect(self._on_cancel_clicked)
        self._btn_download.clicked.connect(self._on_download_output)
        self._btn_send_studio.clicked.connect(self._on_send_to_studio)

    def _build_cutter_tab(self) -> QWidget:
        tab = QWidget(self)
        layout = QVBoxLayout(tab)
        layout.setSpacing(10)

        file_row = QHBoxLayout()
        self._btn_select = QPushButton(S.AUDIO_BTN_SELECT_FILE, tab)
        self._lbl_file_info = QLabel(S.AUDIO_NO_FILE, tab)
        self._lbl_file_info.setStyleSheet("color: #cbd5e1;")
        file_row.addWidget(self._btn_select)
        file_row.addWidget(self._lbl_file_info, stretch=1)
        layout.addLayout(file_row)

        self._player = MediaPlayerWidget(show_video=False, parent=tab)
        layout.addWidget(self._player)

        self._trim_bar = TrimBarWidget(tab)
        layout.addWidget(self._trim_bar)

        cut_group = QGroupBox(tab)
        cut_layout = QVBoxLayout(cut_group)

        range_row = QHBoxLayout()
        range_row.addWidget(QLabel(S.AUDIO_LBL_START, tab))
        self._spin_start = DualTimeInputWidget(tab)
        range_row.addWidget(self._spin_start)
        self._btn_set_start = QPushButton(S.BTN_SET_START_FROM_PLAYER, tab)
        range_row.addWidget(self._btn_set_start)

        range_row.addSpacing(14)
        range_row.addWidget(QLabel(S.AUDIO_LBL_END, tab))
        self._spin_end = DualTimeInputWidget(tab)
        range_row.addWidget(self._spin_end)
        self._btn_set_end = QPushButton(S.BTN_SET_END_FROM_PLAYER, tab)
        range_row.addWidget(self._btn_set_end)
        range_row.addStretch(1)
        cut_layout.addLayout(range_row)

        fmt_row = QHBoxLayout()
        fmt_row.addWidget(QLabel(S.AUDIO_LBL_FORMAT, tab))
        self._combo_format = QComboBox(tab)
        self._combo_format.addItems(["mp3", "wav"])
        fmt_row.addWidget(self._combo_format)
        self._btn_cut = QPushButton(S.AUDIO_BTN_CUT_SAVE, tab)
        self._btn_cut.setEnabled(False)
        fmt_row.addSpacing(14)
        fmt_row.addWidget(self._btn_cut)
        fmt_row.addStretch(1)
        cut_layout.addLayout(fmt_row)
        layout.addWidget(cut_group)

        self._btn_select.clicked.connect(self._on_select_file)
        self._btn_set_start.clicked.connect(
            lambda: self._spin_start.setValue(self._player.current_seconds())
        )
        self._btn_set_end.clicked.connect(
            lambda: self._spin_end.setValue(self._player.current_seconds())
        )
        self._spin_start.valueChanged.connect(lambda _v: self._on_spins_changed(start_changed=True))
        self._spin_end.valueChanged.connect(lambda _v: self._on_spins_changed(start_changed=False))
        self._trim_bar.range_changed.connect(self._on_trim_bar_dragged)
        self._trim_bar.seek_requested.connect(self._player.seek_to_seconds)
        self._player.position_seconds_changed.connect(self._trim_bar.set_playhead)
        self._btn_cut.clicked.connect(self._on_cut_clicked)
        return tab

    def _build_merger_tab(self) -> QWidget:
        tab = QWidget(self)
        layout = QVBoxLayout(tab)
        self._merge_list = MergeListWidget(is_video=False, parent=tab)
        layout.addWidget(self._merge_list)

        bottom = QHBoxLayout()
        bottom.addWidget(QLabel(S.AUDIO_LBL_FORMAT, tab))
        self._combo_merge_format = QComboBox(tab)
        self._combo_merge_format.addItems(["mp3", "wav"])
        bottom.addWidget(self._combo_merge_format)
        bottom.addSpacing(14)

        self._btn_merge_save = QPushButton(S.AUDIO_BTN_MERGE_SAVE, tab)
        self._btn_merge_save.setEnabled(False)
        bottom.addWidget(self._btn_merge_save)
        bottom.addStretch(1)
        layout.addLayout(bottom)

        self._merge_list.items_changed.connect(
            lambda count: self._btn_merge_save.setEnabled(count >= 2)
        )
        self._btn_merge_save.clicked.connect(self._on_merge_clicked)
        return tab

    def load_file(self, path: Path) -> None:
        """Verilen ses dosyasını inceler, dalga formunu çizer ve alanları doldurur."""
        try:
            info = probe_media(path)
        except UserFacingError as exc:
            QMessageBox.critical(self, S.DLG_ERROR_TITLE, exc.message_tr)
            return

        self._input_path = path
        self._lbl_file_info.setText(
            S.AUDIO_FILE_INFO.format(
                name=path.name,
                clock=seconds_to_clock_text(info.duration),
                duration=info.duration,
                codec=info.audio_codec or "-",
            )
        )
        max_d = max(0.1, info.duration)
        self._syncing_range = True
        try:
            self._spin_start.setMaximum(max_d)
            self._spin_end.setMaximum(max_d)
            self._spin_start.setValue(0.0)
            self._spin_end.setValue(round(info.duration, 2))
            self._trim_bar.load_media(path, info.duration)
        finally:
            self._syncing_range = False

        self._player.load_media(path, known_duration_sec=info.duration)
        self._player.set_playback_bounds(0.0, info.duration, jump_to_start=True)
        self._btn_cut.setEnabled(True)
        self._lbl_status.setText(S.STATUS_READY)

    def _on_spins_changed(self, start_changed: bool = False) -> None:
        if self._syncing_range:
            return
        s, e = self._spin_start.value(), self._spin_end.value()
        self._syncing_range = True
        try:
            self._trim_bar.set_range(s, e)
            self._player.set_playback_bounds(s, e, jump_to_start=start_changed)
        finally:
            self._syncing_range = False

    def _on_trim_bar_dragged(self, start_sec: float, end_sec: float) -> None:
        if self._syncing_range:
            return
        prev_start = self._spin_start.value()
        self._syncing_range = True
        try:
            self._spin_start.setValue(start_sec)
            self._spin_end.setValue(end_sec)
            self._player.set_playback_bounds(
                start_sec, end_sec, jump_to_start=abs(start_sec - prev_start) > 0.01
            )
        finally:
            self._syncing_range = False

    def _on_select_file(self) -> None:
        file_str, _ = QFileDialog.getOpenFileName(
            self, S.AUDIO_BTN_SELECT_FILE, "", S.AUDIO_FILE_FILTER
        )
        if file_str:
            self.load_file(Path(file_str))

    def _on_cut_clicked(self) -> None:
        if self._input_path is None:
            return
        ensure_runtime_dirs()
        fmt = self._combo_format.currentText().lower()
        default_name = f"{self._input_path.stem}_kesilen.{fmt}"
        save_filter = S.AUDIO_SAVE_FILTER_MP3 if fmt == "mp3" else S.AUDIO_SAVE_FILTER_WAV
        save_str, _ = QFileDialog.getSaveFileName(
            self, S.AUDIO_DLG_SAVE_TITLE, str(EXPORTS_DIR / default_name), save_filter
        )
        if not save_str:
            return
        self.start_cut_job(Path(save_str), self._spin_start.value(), self._spin_end.value(), fmt)

    def _on_merge_clicked(self) -> None:
        paths = self._merge_list.ordered_paths()
        if len(paths) < 2:
            return
        ensure_runtime_dirs()
        fmt = self._combo_merge_format.currentText().lower()
        default_name = f"{paths[0].stem}_birlesik.{fmt}"
        save_filter = S.AUDIO_SAVE_FILTER_MP3 if fmt == "mp3" else S.AUDIO_SAVE_FILTER_WAV
        save_str, _ = QFileDialog.getSaveFileName(
            self, S.AUDIO_DLG_MERGE_SAVE_TITLE, str(EXPORTS_DIR / default_name), save_filter
        )
        if not save_str:
            return
        self.start_merge_job(paths, Path(save_str), fmt)

    def start_cut_job(self, output_path: Path, start_sec: float, end_sec: float, fmt: str) -> None:
        if self._input_path is None:
            return
        src = self._input_path
        self._run_job(lambda p, c: cut_audio(src, output_path, start_sec, end_sec, fmt, p, c))

    def start_merge_job(self, input_paths: list[Path], output_path: Path, fmt: str) -> None:
        paths = list(input_paths)
        self._run_job(lambda p, c: merge_audio_files(paths, output_path, fmt, p, c))

    def _run_job(self, task_fn) -> None:
        self._player.stop()
        self._set_busy(True)
        self._progress_helper.start("⏳ Ses işleniyor...")
        job = BackgroundJob(task_fn, self)
        job.progress_changed.connect(self._progress_helper.on_progress)
        job.completed.connect(self._on_job_completed)
        job.failed.connect(self._on_job_failed)
        job.cancelled.connect(self._on_job_cancelled)
        self._active_job = job
        job.start()

    def _on_cancel_clicked(self) -> None:
        if self._active_job is not None:
            self._active_job.request_cancel()

    def _on_job_completed(self, result_path: object) -> None:
        self._progress_helper.stop(final_pct=100)
        self._set_busy(False)
        if isinstance(result_path, Path):
            self._last_output_path = result_path
            self._btn_download.setEnabled(True)
            self._btn_send_studio.setEnabled(True)
            self._lbl_status.setText(S.STATUS_COMPLETED.format(path=result_path))

    def _on_download_output(self) -> None:
        if self._last_output_path is None or not self._last_output_path.exists():
            return
        save_str, _ = QFileDialog.getSaveFileName(
            self,
            S.DLG_DOWNLOAD_SAVE_TITLE,
            str(self._last_output_path.name),
            S.AUDIO_FILE_FILTER,
        )
        if save_str:
            target = Path(save_str)
            if target.resolve() != self._last_output_path.resolve():
                shutil.copy2(self._last_output_path, target)
            self._lbl_status.setText(S.STATUS_COMPLETED.format(path=target))

    def _on_job_failed(self, message_tr: str, _detail: str) -> None:
        self._progress_helper.stop(status_text=message_tr)
        self._set_busy(False)
        QMessageBox.critical(self, S.DLG_ERROR_TITLE, message_tr)

    def _on_job_cancelled(self) -> None:
        self._progress_helper.stop(final_pct=0, status_text=S.STATUS_CANCELLED)
        self._set_busy(False)

    def _on_send_to_studio(self) -> None:
        if self._last_output_path is not None:
            self._app_state.audio_ready_for_studio.emit(self._last_output_path)
            self._lbl_status.setText(
                S.STATUS_SENT_TO_STUDIO.format(name=self._last_output_path.name)
            )

    def _set_busy(self, busy: bool) -> None:
        self._btn_select.setEnabled(not busy)
        self._btn_cut.setEnabled(not busy and self._input_path is not None)
        self._btn_merge_save.setEnabled(not busy and len(self._merge_list.ordered_paths()) >= 2)
        self._btn_cancel.setEnabled(busy)
        if busy:
            self._progress.setValue(0)
            self._lbl_status.setText(S.STATUS_PROCESSING)
