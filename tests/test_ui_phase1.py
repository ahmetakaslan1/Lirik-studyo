"""Faz 1 arayüz (Ana ekran 6 baloncuk, Ses/Video Kırpıcı & Birleştirici, TrimBar, Scroll) testleri."""
from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication, QScrollArea  # noqa: E402

from lirik_studio.core.ffmpeg_runner import run_ffmpeg_command  # noqa: E402
from lirik_studio.core.waveform_extractor import extract_audio_peaks  # noqa: E402
from lirik_studio.ui.main_window import MainWindow  # noqa: E402
from lirik_studio.ui.widgets.time_input_widget import (  # noqa: E402
    DualTimeInputWidget,
    clock_text_to_seconds,
    seconds_to_clock_text,
)


def _get_qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app  # type: ignore[return-value]


def test_home_screen_six_bubbles_scroll_and_navigation() -> None:
    """Ana ekranda 6 baloncuk olduğunu, tüm sayfaların Scroll içinde çalıştığını doğrular (ANA-01)."""
    _get_qapp()
    win = MainWindow(check_ffmpeg_on_startup=False)

    cards = win.home_screen.cards
    assert len(cards) == 6
    assert cards["audio_cutter"].spec.enabled is True
    assert cards["video_cutter"].spec.enabled is True
    assert cards["lyrics_sync"].spec.enabled is False
    assert cards["studio"].spec.enabled is False
    assert cards["subtitles"].spec.enabled is False
    assert cards["project"].spec.enabled is False

    # Model adı rozeti app_config.json'dan okunmalı (AI-01)
    assert "gemini-3.8-flash" in win.lbl_model_badge.text()

    # Sayfalar QScrollArea içinde olmalı ve varsayılan sekme Kırpıcı (index 0) olmalı
    win.open_module("audio_cutter")
    assert isinstance(win.stack.currentWidget(), QScrollArea)
    assert win.stack.currentWidget().widget() is win.audio_cutter_page
    assert win.audio_cutter_page._tabs.currentIndex() == 0

    win.open_module("video_cutter")
    assert isinstance(win.stack.currentWidget(), QScrollArea)
    assert win.stack.currentWidget().widget() is win.video_cutter_page
    assert win.video_cutter_page._tabs.currentIndex() == 0

    win.show_home()
    assert win.stack.currentWidget().widget() is win.home_screen


def test_dual_time_input_and_clock_formatting() -> None:
    """Dakika:Saniye (01:19.5) ve Saniye (79.50 sn) kutularının çift yönlü senkron çalıştığını doğrular."""
    _get_qapp()
    assert seconds_to_clock_text(79.51) == "01:19.5"
    assert seconds_to_clock_text(192.17) == "03:12.2"
    assert seconds_to_clock_text(3661.2) == "01:01:01.2"
    assert clock_text_to_seconds("01:19.5") == 79.5
    assert clock_text_to_seconds("01:01:01.2") == 3661.2

    widget = DualTimeInputWidget()
    widget.setMaximum(300.0)
    widget.clock_spin.setValue(79.5)
    assert abs(widget.seconds_spin.value() - 79.5) < 0.01
    assert widget.clock_spin.textFromValue(widget.value()) == "01:19.5"

    widget.seconds_spin.setValue(192.17)
    assert abs(widget.clock_spin.value() - 192.17) < 0.01


def test_audio_cutter_playback_bounds_merge_list_and_job(tmp_path: Path) -> None:
    """Seçili aralıkta oynatma kilidini, çoklu ses sıralama listesini ve arka plan kesimi doğrular."""
    _get_qapp()
    win = MainWindow(check_ffmpeg_on_startup=False)
    page = win.audio_cutter_page

    sample_mp3 = tmp_path / "test_ses_1.mp3"
    sample_mp3_2 = tmp_path / "test_ses_2.mp3"
    run_ffmpeg_command(
        args=["-f", "lavfi", "-i", "sine=frequency=440:duration=4", "-c:a", "libmp3lame"],
        output_path=sample_mp3,
        total_duration=4.0,
    )
    run_ffmpeg_command(
        args=["-f", "lavfi", "-i", "sine=frequency=660:duration=2", "-c:a", "libmp3lame"],
        output_path=sample_mp3_2,
        total_duration=2.0,
    )

    peaks = extract_audio_peaks(sample_mp3, num_buckets=60)
    assert len(peaks) == 60

    page.load_file(sample_mp3)

    # Sol tutamaç 1.2 sn'ye çekildiğinde oynatma sınırı ve sarı çizgi 1.2 sn'den öncesine inmemeli
    page._trim_bar._on_canvas_dragged(1.2, 3.4)
    assert abs(page._spin_start.value() - 1.2) < 0.01
    assert abs(page._spin_end.value() - 3.4) < 0.01
    assert page._player._bound_start_ms == 1200
    assert page._player._bound_end_ms == 3400

    # Çoklu birleştirici listesine 2 ses ekleyip sırasını değiştirme testi
    page._merge_list.add_files([sample_mp3, sample_mp3_2])
    assert page._merge_list.ordered_paths() == [sample_mp3, sample_mp3_2]
    page._merge_list.list_widget.setCurrentRow(1)
    page._merge_list.move_selected_up()
    assert page._merge_list.ordered_paths() == [sample_mp3_2, sample_mp3]

    out_mp3 = tmp_path / "arayuz_kesilen.mp3"
    loop = QEventLoop()
    page.start_cut_job(out_mp3, start_sec=0.5, end_sec=2.0, fmt="mp3")
    assert page._active_job is not None
    page._active_job.finished.connect(loop.quit)
    QTimer.singleShot(15000, loop.quit)
    loop.exec()

    assert out_mp3.exists()
    page._on_send_to_studio()
    assert win.app_state.pending_studio_audios == [out_mp3]
