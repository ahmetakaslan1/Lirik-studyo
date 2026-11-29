"""Faz 1 arayüz (Ana ekran 6 baloncuk, Ses Kesici, Video Kesici, DualTimeInput ve TrimBar) testleri."""
from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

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


def test_home_screen_six_bubbles_and_navigation() -> None:
    """Ana ekranda 6 baloncuk olduğunu, yalnızca ses ve video kesicinin aktif olduğunu doğrular (ANA-01)."""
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

    # Tek tıkla modüle geçiş ve ana ekrana dönüş
    win.open_module("audio_cutter")
    assert win.stack.currentWidget() is win.audio_cutter_page
    assert win.btn_home.isVisible() is False or not win.btn_home.isHidden()

    win.open_module("video_cutter")
    assert win.stack.currentWidget() is win.video_cutter_page

    win.show_home()
    assert win.stack.currentWidget() is win.home_screen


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


def test_audio_cutter_page_trim_bar_and_background_job(tmp_path: Path) -> None:
    """Ses kesici sayfasında TrimBar, çift zaman kutuları ve arka plan kesim işinin çalıştığını doğrular."""
    _get_qapp()
    win = MainWindow(check_ffmpeg_on_startup=False)
    page = win.audio_cutter_page

    sample_mp3 = tmp_path / "test_ses.mp3"
    run_ffmpeg_command(
        args=["-f", "lavfi", "-i", "sine=frequency=440:duration=3", "-c:a", "libmp3lame"],
        output_path=sample_mp3,
        total_duration=3.0,
    )

    peaks = extract_audio_peaks(sample_mp3, num_buckets=60)
    assert len(peaks) == 60
    assert max(peaks) > 0.5

    page.load_file(sample_mp3)

    # Kırpma şeridi sürüklendiğinde sayısal kutular da güncellenmeli
    page._trim_bar._on_canvas_dragged(0.5, 2.2)
    assert abs(page._spin_start.value() - 0.5) < 0.01
    assert abs(page._spin_end.value() - 2.2) < 0.01

    # Sıfırla düğmesi başa ve sona döndürmeli
    page._trim_bar.reset_range()
    assert abs(page._spin_start.value() - 0.0) < 0.01
    assert abs(page._spin_end.value() - 3.0) < 0.2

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
