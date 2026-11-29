"""Video Kırpıcı & Birleştirici arayüz sayfası (VID-01, VID-02, VID-03, VID-04).

Varsayılan olarak "1. ✂ Aralık Kes" sekmesiyle açılır; ayrıca "2. İkiye Böl",
"3. Aralıkları At ve Birleştir" ve "4. ➕ Çoklu Video Birleştirici" sekmelerini içerir.
"""
from __future__ import annotations

from pathlib import Path
import shutil

from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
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
from lirik_studio.modules.video_cutter import (
    cut_video_range,
    merge_video_files,
    remove_ranges_and_merge,
    split_video_at,
)
from lirik_studio.ui import strings_tr as S
from lirik_studio.ui.widgets.job_progress_helper import JobProgressHelper
from lirik_studio.ui.widgets.media_player_widget import MediaPlayerWidget
from lirik_studio.ui.widgets.merge_list_widget import MergeListWidget
from lirik_studio.ui.widgets.time_input_widget import DualTimeInputWidget, seconds_to_clock_text
from lirik_studio.ui.widgets.trim_bar_widget import TrimBarWidget


class VideoCutterPage(QWidget):
    """Video kesme, bölme, aralık çıkarıp birleştirme ve çoklu video birleştirme sayfası."""

    def __init__(self, app_state: AppState, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._app_state = app_state
        self._input_path: Path | None = None
        self._last_output_path: Path | None = None
        self._active_job: BackgroundJob | None = None
        self._remove_ranges: list[tuple[float, float]] = []
        self._syncing_range: bool = False

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 12, 24, 16)
        root.setSpacing(8)

        title_lbl = QLabel(S.VIDEO_PAGE_TITLE, self)
        title_lbl.setStyleSheet("font-size: 22px; font-weight: bold; color: #f8fafc;")
        root.addWidget(title_lbl)

        file_row = QHBoxLayout()
        self._btn_select = QPushButton(S.VIDEO_BTN_SELECT_FILE, self)
        self._lbl_file_info = QLabel(S.VIDEO_NO_FILE, self)
        self._lbl_file_info.setStyleSheet("color: #cbd5e1;")
        file_row.addWidget(self._btn_select)
        file_row.addWidget(self._lbl_file_info, stretch=1)
        root.addLayout(file_row)

        self._player = MediaPlayerWidget(show_video=True, parent=self)
        root.addWidget(self._player)

        self._trim_bar = TrimBarWidget(self)
        root.addWidget(self._trim_bar)

        self._tabs = QTabWidget(self)
        self._tabs.addTab(self._build_range_tab(), S.VIDEO_TAB_RANGE)
        self._tabs.addTab(self._build_split_tab(), S.VIDEO_TAB_SPLIT)
        self._tabs.addTab(self._build_remove_tab(), S.VIDEO_TAB_REMOVE)
        self._tabs.addTab(self._build_merger_tab(), S.VIDEO_TAB_MERGER)
        root.addWidget(self._tabs)

        bottom_row = QHBoxLayout()
        self._btn_cancel = QPushButton(S.BTN_CANCEL, self)
        self._btn_cancel.setEnabled(False)
        self._btn_download = QPushButton(S.BTN_DOWNLOAD_OUTPUT, self)
        self._btn_download.setEnabled(False)
        self._btn_download.setStyleSheet(
            "background-color: #16a34a; color: #ffffff; font-weight: bold; padding: 7px 14px;"
        )
        self._btn_send_studio = QPushButton(S.BTN_SEND_TO_STUDIO, self)
        self._btn_send_studio.setEnabled(False)
        bottom_row.addWidget(self._btn_cancel)
        bottom_row.addWidget(self._btn_download)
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
        self._progress_helper = JobProgressHelper(self._progress, self._lbl_status, self)

        self._btn_select.clicked.connect(self._on_select_file)
        self._btn_cancel.clicked.connect(self._on_cancel_clicked)
        self._btn_download.clicked.connect(self._on_download_output)
        self._btn_send_studio.clicked.connect(self._on_send_to_studio)

        self._spin_cut_start.valueChanged.connect(lambda _v: self._on_cut_spins_changed(True))
        self._spin_cut_end.valueChanged.connect(lambda _v: self._on_cut_spins_changed(False))
        self._spin_rem_start.valueChanged.connect(lambda _v: self._on_rem_spins_changed(True))
        self._spin_rem_end.valueChanged.connect(lambda _v: self._on_rem_spins_changed(False))
        self._trim_bar.range_changed.connect(self._on_trim_bar_dragged)
        self._trim_bar.seek_requested.connect(self._player.seek_to_seconds)
        self._player.position_seconds_changed.connect(self._trim_bar.set_playhead)

    def _build_range_tab(self) -> QWidget:
        tab = QWidget(self)
        layout = QVBoxLayout(tab)
        row = QHBoxLayout()
        row.addWidget(QLabel(S.AUDIO_LBL_START, tab))
        self._spin_cut_start = DualTimeInputWidget(tab)
        row.addWidget(self._spin_cut_start)
        btn_s = QPushButton(S.BTN_SET_START_FROM_PLAYER, tab)
        btn_s.clicked.connect(lambda: self._spin_cut_start.setValue(self._player.current_seconds()))
        row.addWidget(btn_s)

        row.addSpacing(12)
        row.addWidget(QLabel(S.AUDIO_LBL_END, tab))
        self._spin_cut_end = DualTimeInputWidget(tab)
        row.addWidget(self._spin_cut_end)
        btn_e = QPushButton(S.BTN_SET_END_FROM_PLAYER, tab)
        btn_e.clicked.connect(lambda: self._spin_cut_end.setValue(self._player.current_seconds()))
        row.addWidget(btn_e)
        row.addStretch(1)
        layout.addLayout(row)

        self._chk_range_fast = QCheckBox(S.VIDEO_CHK_FAST_COPY, tab)
        layout.addWidget(self._chk_range_fast)
        warn_lbl = QLabel(S.VIDEO_WARN_FAST_COPY, tab)
        warn_lbl.setWordWrap(True)
        warn_lbl.setStyleSheet("color: #fbbf24; font-size: 12px;")
        layout.addWidget(warn_lbl)

        self._btn_cut_range = QPushButton(S.VIDEO_BTN_CUT_RANGE, tab)
        self._btn_cut_range.setEnabled(False)
        self._btn_cut_range.clicked.connect(self._on_cut_range_clicked)
        layout.addWidget(self._btn_cut_range)
        return tab

    def _build_split_tab(self) -> QWidget:
        tab = QWidget(self)
        layout = QVBoxLayout(tab)
        row = QHBoxLayout()
        row.addWidget(QLabel(S.VIDEO_LBL_SPLIT_SEC, tab))
        self._spin_split = DualTimeInputWidget(tab)
        row.addWidget(self._spin_split)
        btn_sp = QPushButton(S.BTN_SET_SPLIT_FROM_PLAYER, tab)
        btn_sp.clicked.connect(lambda: self._spin_split.setValue(self._player.current_seconds()))
        row.addWidget(btn_sp)
        row.addStretch(1)
        layout.addLayout(row)

        self._chk_split_fast = QCheckBox(S.VIDEO_CHK_FAST_COPY, tab)
        layout.addWidget(self._chk_split_fast)

        self._btn_split = QPushButton(S.VIDEO_BTN_SPLIT_SAVE, tab)
        self._btn_split.setEnabled(False)
        self._btn_split.clicked.connect(self._on_split_clicked)
        layout.addWidget(self._btn_split)
        return tab

    def _build_remove_tab(self) -> QWidget:
        tab = QWidget(self)
        layout = QVBoxLayout(tab)
        row = QHBoxLayout()
        row.addWidget(QLabel(S.VIDEO_LBL_REM_START, tab))
        self._spin_rem_start = DualTimeInputWidget(tab)
        row.addWidget(self._spin_rem_start)
        btn_rs = QPushButton(S.BTN_SET_START_FROM_PLAYER, tab)
        btn_rs.clicked.connect(lambda: self._spin_rem_start.setValue(self._player.current_seconds()))
        row.addWidget(btn_rs)

        row.addWidget(QLabel(S.VIDEO_LBL_REM_END, tab))
        self._spin_rem_end = DualTimeInputWidget(tab)
        row.addWidget(self._spin_rem_end)
        btn_re = QPushButton(S.BTN_SET_END_FROM_PLAYER, tab)
        btn_re.clicked.connect(lambda: self._spin_rem_end.setValue(self._player.current_seconds()))
        row.addWidget(btn_re)

        btn_add = QPushButton(S.VIDEO_BTN_ADD_REMOVE_RANGE, tab)
        btn_add.clicked.connect(self._on_add_remove_range)
        row.addWidget(btn_add)
        layout.addLayout(row)

        self._list_remove = QListWidget(tab)
        self._list_remove.setMaximumHeight(80)
        layout.addWidget(self._list_remove)

        act_row = QHBoxLayout()
        btn_del = QPushButton(S.VIDEO_BTN_DELETE_REMOVE_RANGE, tab)
        btn_del.clicked.connect(self._on_delete_selected_range)
        self._btn_remove_merge = QPushButton(S.VIDEO_BTN_REMOVE_AND_MERGE, tab)
        self._btn_remove_merge.setEnabled(False)
        self._btn_remove_merge.clicked.connect(self._on_remove_merge_clicked)
        act_row.addWidget(btn_del)
        act_row.addWidget(self._btn_remove_merge)
        act_row.addStretch(1)
        layout.addLayout(act_row)
        return tab

    def _build_merger_tab(self) -> QWidget:
        tab = QWidget(self)
        layout = QVBoxLayout(tab)
        self._merge_list = MergeListWidget(is_video=True, parent=tab)
        layout.addWidget(self._merge_list)

        self._btn_merge_videos = QPushButton(S.VIDEO_BTN_MERGE_SAVE, tab)
        self._btn_merge_videos.setEnabled(False)
        self._btn_merge_videos.clicked.connect(self._on_merge_videos_clicked)
        layout.addWidget(self._btn_merge_videos)

        self._merge_list.items_changed.connect(
            lambda count: self._btn_merge_videos.setEnabled(count >= 2)
        )
        return tab

    def load_file(self, path: Path) -> None:
        try:
            info = probe_media(path)
        except UserFacingError as exc:
            QMessageBox.critical(self, S.DLG_ERROR_TITLE, exc.message_tr)
            return

        self._input_path = path
        self._lbl_file_info.setText(
            S.VIDEO_FILE_INFO.format(
                name=path.name,
                clock=seconds_to_clock_text(info.duration),
                duration=info.duration,
                width=info.width or 0,
                height=info.height or 0,
            )
        )
        max_d = max(0.1, info.duration)
        self._syncing_range = True
        try:
            for spin in (self._spin_cut_start, self._spin_cut_end, self._spin_split, self._spin_rem_start, self._spin_rem_end):
                spin.setMaximum(max_d)
            self._spin_cut_start.setValue(0.0)
            self._spin_cut_end.setValue(round(info.duration, 2))
            self._spin_split.setValue(round(info.duration / 2.0, 2))
            self._spin_rem_start.setValue(0.0)
            self._spin_rem_end.setValue(round(info.duration, 2))
            self._trim_bar.load_media(path, info.duration)
        finally:
            self._syncing_range = False

        self._remove_ranges.clear()
        self._list_remove.clear()
        self._player.load_media(path, known_duration_sec=info.duration)
        self._player.set_playback_bounds(0.0, info.duration, jump_to_start=True)
        self._set_action_buttons_enabled(True)
        self._lbl_status.setText(S.STATUS_READY)

    def _on_cut_spins_changed(self, start_changed: bool = False) -> None:
        if self._syncing_range or self._tabs.currentIndex() != 0:
            return
        s, e = self._spin_cut_start.value(), self._spin_cut_end.value()
        self._syncing_range = True
        try:
            self._trim_bar.set_range(s, e)
            self._player.set_playback_bounds(s, e, jump_to_start=start_changed)
        finally:
            self._syncing_range = False

    def _on_rem_spins_changed(self, start_changed: bool = False) -> None:
        if self._syncing_range or self._tabs.currentIndex() != 2:
            return
        s, e = self._spin_rem_start.value(), self._spin_rem_end.value()
        self._syncing_range = True
        try:
            self._trim_bar.set_range(s, e)
            self._player.set_playback_bounds(s, e, jump_to_start=start_changed)
        finally:
            self._syncing_range = False

    def _on_trim_bar_dragged(self, start_sec: float, end_sec: float) -> None:
        if self._syncing_range:
            return
        prev_start = self._spin_cut_start.value()
        self._syncing_range = True
        try:
            tab_idx = self._tabs.currentIndex()
            if tab_idx == 1:
                self._spin_split.setValue(start_sec)
            elif tab_idx == 2:
                self._spin_rem_start.setValue(start_sec)
                self._spin_rem_end.setValue(end_sec)
                self._spin_cut_start.setValue(start_sec)
                self._spin_cut_end.setValue(end_sec)
            else:
                self._spin_cut_start.setValue(start_sec)
                self._spin_cut_end.setValue(end_sec)
                self._spin_rem_start.setValue(start_sec)
                self._spin_rem_end.setValue(end_sec)
            self._player.set_playback_bounds(
                start_sec, end_sec, jump_to_start=abs(start_sec - prev_start) > 0.01
            )
        finally:
            self._syncing_range = False

    def _on_select_file(self) -> None:
        file_str, _ = QFileDialog.getOpenFileName(self, S.VIDEO_BTN_SELECT_FILE, "", S.VIDEO_FILE_FILTER)
        if file_str:
            self.load_file(Path(file_str))

    def _on_add_remove_range(self) -> None:
        s, e = self._spin_rem_start.value(), self._spin_rem_end.value()
        if e <= s:
            QMessageBox.warning(self, S.DLG_WARN_TITLE, "Bitiş saniyesi başlangıçtan büyük olmalıdır.")
            return
        self._remove_ranges.append((s, e))
        self._list_remove.addItem(
            S.VIDEO_REMOVE_ITEM_FMT.format(
                start_clock=seconds_to_clock_text(s),
                start=s,
                end_clock=seconds_to_clock_text(e),
                end=e,
            )
        )

    def _on_delete_selected_range(self) -> None:
        row = self._list_remove.currentRow()
        if 0 <= row < len(self._remove_ranges):
            self._remove_ranges.pop(row)
            self._list_remove.takeItem(row)

    def _on_cut_range_clicked(self) -> None:
        if self._input_path is None:
            return
        ensure_runtime_dirs()
        save_str, _ = QFileDialog.getSaveFileName(
            self, S.VIDEO_DLG_SAVE_TITLE, str(EXPORTS_DIR / f"{self._input_path.stem}_kesilen.mp4"), S.VIDEO_SAVE_FILTER
        )
        if not save_str:
            return
        src, out = self._input_path, Path(save_str)
        s, e, fast = self._spin_cut_start.value(), self._spin_cut_end.value(), self._chk_range_fast.isChecked()
        self._run_job(lambda p, c: cut_video_range(src, out, s, e, fast, p, c))

    def _on_split_clicked(self) -> None:
        if self._input_path is None:
            return
        ensure_runtime_dirs()
        save_str, _ = QFileDialog.getSaveFileName(
            self, S.VIDEO_DLG_SAVE_TITLE, str(EXPORTS_DIR / f"{self._input_path.stem}_bolum1.mp4"), S.VIDEO_SAVE_FILTER
        )
        if not save_str:
            return
        p1 = Path(save_str)
        p2 = p1.with_name(f"{p1.stem.replace('_bolum1', '')}_bolum2{p1.suffix}")
        src, sp, fast = self._input_path, self._spin_split.value(), self._chk_split_fast.isChecked()
        self._run_job(lambda p, c: split_video_at(src, p1, p2, sp, fast, p, c))

    def _on_remove_merge_clicked(self) -> None:
        if self._input_path is None:
            return
        ensure_runtime_dirs()
        save_str, _ = QFileDialog.getSaveFileName(
            self, S.VIDEO_DLG_SAVE_TITLE, str(EXPORTS_DIR / f"{self._input_path.stem}_birlesik.mp4"), S.VIDEO_SAVE_FILTER
        )
        if not save_str:
            return
        src, out, ranges = self._input_path, Path(save_str), list(self._remove_ranges)
        self._run_job(lambda p, c: remove_ranges_and_merge(src, out, ranges, p, c))

    def _on_merge_videos_clicked(self) -> None:
        paths = self._merge_list.ordered_paths()
        if len(paths) < 2:
            return
        ensure_runtime_dirs()
        save_str, _ = QFileDialog.getSaveFileName(
            self,
            S.VIDEO_DLG_MERGE_SAVE_TITLE,
            str(EXPORTS_DIR / f"{paths[0].stem}_coklu_birlesik.mp4"),
            S.VIDEO_SAVE_FILTER,
        )
        if not save_str:
            return
        self.start_merge_videos_job(paths, Path(save_str))

    def start_merge_videos_job(self, input_paths: list[Path], output_path: Path) -> None:
        paths = list(input_paths)
        self._run_job(lambda p, c: merge_video_files(paths, output_path, p, c))

    def _run_job(self, task_fn) -> None:
        self._player.stop()
        self._set_busy(True)
        self._progress_helper.start("⏳ Video işleniyor...")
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

    def _on_job_completed(self, result: object) -> None:
        self._progress_helper.stop(final_pct=100)
        self._set_busy(False)
        if isinstance(result, tuple) and len(result) == 2:
            p1, p2 = result
            self._last_output_path = p1
            self._btn_download.setEnabled(True)
            self._btn_send_studio.setEnabled(True)
            self._lbl_status.setText(S.STATUS_COMPLETED.format(path=f"{p1.name}, {p2.name}"))
        elif isinstance(result, Path):
            self._last_output_path = result
            self._btn_download.setEnabled(True)
            self._btn_send_studio.setEnabled(True)
            self._lbl_status.setText(S.STATUS_COMPLETED.format(path=result))

    def _on_download_output(self) -> None:
        if self._last_output_path is None or not self._last_output_path.exists():
            return
        save_str, _ = QFileDialog.getSaveFileName(
            self,
            S.DLG_DOWNLOAD_SAVE_TITLE,
            str(self._last_output_path.name),
            S.VIDEO_SAVE_FILTER,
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
            self._app_state.video_ready_for_studio.emit(self._last_output_path)
            self._lbl_status.setText(S.STATUS_SENT_TO_STUDIO.format(name=self._last_output_path.name))

    def _set_action_buttons_enabled(self, enabled: bool) -> None:
        self._btn_cut_range.setEnabled(enabled)
        self._btn_split.setEnabled(enabled)
        self._btn_remove_merge.setEnabled(enabled)

    def _set_busy(self, busy: bool) -> None:
        self._btn_select.setEnabled(not busy)
        self._set_action_buttons_enabled(not busy and self._input_path is not None)
        self._btn_merge_videos.setEnabled(not busy and len(self._merge_list.ordered_paths()) >= 2)
        self._btn_cancel.setEnabled(busy)
        if busy:
            self._progress.setValue(0)
            self._lbl_status.setText(S.STATUS_PROCESSING)
