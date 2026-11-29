"""Faz 1 arayüz (Ana ekran 6 baloncuk, Ses Kesici, Video Kesici ve BackgroundJob) testleri."""
from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from lirik_studio.core.ffmpeg_runner import run_ffmpeg_command  # noqa: E402
from lirik_studio.ui.main_window import MainWindow  # noqa: E402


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


def test_audio_cutter_page_background_job(tmp_path: Path) -> None:
    """Ses kesici sayfasında arka plan işinin (BackgroundJob) donmadan çalıştığını doğrular (ANA-03)."""
    _get_qapp()
    win = MainWindow(check_ffmpeg_on_startup=False)
    page = win.audio_cutter_page

    sample_mp3 = tmp_path / "test_ses.mp3"
    run_ffmpeg_command(
        args=["-f", "lavfi", "-i", "sine=frequency=440:duration=3", "-c:a", "libmp3lame"],
        output_path=sample_mp3,
        total_duration=3.0,
    )

    page.load_file(sample_mp3)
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
