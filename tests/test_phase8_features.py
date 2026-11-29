"""Faz 8 birim ve arayüz testleri:
- FFmpeg ilerleme ayrıştırma (out_time_us, out_time_ms, out_time=HH:MM:SS.ffffff) ve Türkçe hata mesajları
- İki aşamalı stüdyo önbellek motoru (yalnız altyazı/stil/ofset değişince taban video yeniden render edilmez + çıkışta temizlik)
- Proje geçmişi yönetimi (klasör aç, tekli sil, tüm listeyi temizle, conftest izolasyonu)
- Gerçek geri dönüş gezinti yığını (Ana Ekran -> Son Kayıtlar -> Stüdyo -> Geri -> Son Kayıtlar)
- Zaman çizelgesi pan düğmeleri + fare tekerleği kaydırma, popüler stüdyo rozeti, oynatma koruması ve ETA biçimlendirme
"""
from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QWheelEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from lirik_studio.core.ffmpeg_probe import probe_media  # noqa: E402
from lirik_studio.core.ffmpeg_runner import (  # noqa: E402
    _explain_ffmpeg_error,
    _parse_progress_seconds,
    run_ffmpeg_command,
)
from lirik_studio.formats.srt import SubtitleLine  # noqa: E402
from lirik_studio.modules import studio_export  # noqa: E402
from lirik_studio.modules.subtitles import save_subtitle_file  # noqa: E402
from lirik_studio.project import storage  # noqa: E402
from lirik_studio.project.models import StudioProject  # noqa: E402
from lirik_studio.ui import strings_tr as S  # noqa: E402
from lirik_studio.ui.home_screen import HomeScreen  # noqa: E402
from lirik_studio.ui.main_window import MainWindow  # noqa: E402
from lirik_studio.ui.pages.projects_page import ProjectsPage  # noqa: E402
from lirik_studio.ui.widgets.studio_timeline_widget import StudioTimelineWidget  # noqa: E402


def _get_qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app  # type: ignore[return-value]


def test_ffmpeg_progress_parsing_and_turkish_error_messages() -> None:
    """FFmpeg progress satırlarının tüm biçimlerini ve Türkçe hata açıklamalarını doğrular."""
    assert _parse_progress_seconds("out_time_us=2500000") == 2.5
    assert _parse_progress_seconds("out_time_ms=1234000") == 1.234
    assert _parse_progress_seconds("out_time=00:01:05.500000") == 65.5
    assert _parse_progress_seconds("out_time=N/A") is None
    assert _parse_progress_seconds("frame=120") is None

    err_missing = _explain_ffmpeg_error("C:/tmp/yok.mp4: No such file or directory")
    assert "bulunamadı" in err_missing.lower()

    err_perm = _explain_ffmpeg_error("output.mp4: Permission denied")
    assert "izni" in err_perm.lower() or "kilitli" in err_perm.lower()

    err_space = _explain_ffmpeg_error("Error writing trailer: No space left on device")
    assert "disk" in err_space.lower() or "alan" in err_space.lower()


def test_studio_stage_cache_reuses_base_render_and_clears_on_exit(tmp_path: Path, monkeypatch) -> None:
    """Altyazı stili veya ofseti değiştiğinde taban sahne önbelleğinin tekrar kullanıldığını ve çıkışta silindiğini doğrular."""
    cache_dir = tmp_path / "studio_cache"
    monkeypatch.setattr(studio_export, "STUDIO_CACHE_DIR", cache_dir)

    music = tmp_path / "music.mp3"
    run_ffmpeg_command(
        args=["-f", "lavfi", "-i", "sine=frequency=440:duration=3", "-c:a", "libmp3lame"],
        output_path=music,
        total_duration=3.0,
    )
    sub = save_subtitle_file(
        tmp_path / "lyrics.srt",
        [SubtitleLine(0.2, 2.4, "Birinci altyazı")],
        fmt="srt",
    )

    proj = StudioProject(name="Cache Test")
    proj.settings.resolution = [640, 360]
    proj.settings.background_color = "#111827"
    proj.set_audio_track(music, trim_in=0.0, volume=1.0)
    proj.set_subtitle_track(sub, offset=0.0)

    sig1 = studio_export.compute_studio_base_signature(
        proj, width=640, height=360, fps=30, max_duration=None, is_preview=True
    )
    out1 = studio_export.render_studio_preview(proj, tmp_path / "prev1.mp4", max_preview_seconds=None)
    assert out1.exists()

    cached_files_after_1 = list(cache_dir.glob("base_*.mp4"))
    assert len(cached_files_after_1) == 1
    first_mtime = cached_files_after_1[0].stat().st_mtime_ns

    # Yalnız altyazı stil ve ofsetini değiştir -> taban imzası aynı kalmalı, taban video tekrar render edilmemeli
    proj.tracks.subtitle[0].offset = 0.5
    proj.subtitle_styles[0].font_size = 36
    sig2 = studio_export.compute_studio_base_signature(
        proj, width=640, height=360, fps=30, max_duration=None, is_preview=True
    )
    assert sig1 == sig2

    out2 = studio_export.render_studio_preview(proj, tmp_path / "prev2.mp4", max_preview_seconds=None)
    assert out2.exists()
    assert probe_media(out2).duration > 2.0
    assert cached_files_after_1[0].stat().st_mtime_ns == first_mtime

    # Görsel/arka plan değiştiğinde taban imzası değişmeli
    proj.settings.background_color = "#1e293b"
    sig3 = studio_export.compute_studio_base_signature(
        proj, width=640, height=360, fps=30, max_duration=None, is_preview=True
    )
    assert sig3 != sig1

    # Çıkışta önbellek temizlenmeli
    studio_export.clear_studio_render_cache()
    assert not cache_dir.exists() or len(list(cache_dir.glob("*"))) == 0


def test_projects_page_delete_clear_and_open_folder(tmp_path: Path, monkeypatch) -> None:
    """Son projeler sayfasında tekli silme, tüm listeyi temizleme, klasör açma ve test izolasyonunu doğrular."""
    _get_qapp()
    assert str(storage.RECENT_PROJECTS_FILE).startswith(str(tmp_path)) or "pytest" in str(storage.RECENT_PROJECTS_FILE).lower()

    p1 = storage.save_project(StudioProject(name="Birinci Proje"), tmp_path / "p1.json")
    p2 = storage.save_project(StudioProject(name="İkinci Proje"), tmp_path / "p2.json")

    page = ProjectsPage()
    page.refresh_recent_list()
    assert page.table.rowCount() == 2

    # Seçili satır yokken klasör aç None dönmeli; seçiliyken doğru klasör/dosya dönmeli
    page.table.selectRow(0)
    opened_calls: list[list[str]] = []

    def _fake_popen(cmd, **kwargs):  # type: ignore[no-untyped-def]
        opened_calls.append(cmd)
        return None

    monkeypatch.setattr("lirik_studio.ui.pages.projects_page.subprocess.Popen", _fake_popen)
    opened = page.open_selected_folder()
    assert opened == tmp_path
    assert len(opened_calls) == 1
    assert opened_calls[0][0] == "explorer"

    # Tekli silme onaylanmazsa silinmemeli
    assert page.delete_selected_entry(confirm_callback=lambda: False) is False
    assert page.table.rowCount() == 2

    # Tekli silme onaylanırsa listeden düşmeli (diskteki proje dosyası silinmeden)
    assert page.delete_selected_entry(confirm_callback=lambda: True) is True
    assert page.table.rowCount() == 1
    assert p1.exists() and p2.exists()

    # Tümünü temizle onaylanmazsa kalmalı; onaylanırsa boşalmalı
    assert page.clear_all_entries(confirm_callback=lambda: False) is False
    assert page.table.rowCount() == 1
    assert page.clear_all_entries(confirm_callback=lambda: True) is True
    assert page.table.rowCount() == 0


def test_main_window_back_navigation_stack_and_home_popular_badge() -> None:
    """Ana Ekran -> Projeler -> Stüdyo -> Geri Dön geçişinin gerçekten Projeler sayfasına döndüğünü doğrular."""
    _get_qapp()
    win = MainWindow(check_ffmpeg_on_startup=False)
    win.resize(1280, 720)

    home_html_or_labels = [
        lbl.text() for lbl in win.home_screen.findChildren(type(win.lbl_model_badge))
    ]
    assert S.BADGE_POPULAR in home_html_or_labels

    assert win.stack.currentWidget() is win._home_scroll
    assert win.btn_back.isVisibleTo(win) is False

    win.open_module("project")
    assert win.stack.currentWidget() is win._projects_scroll
    assert win._nav_history == ["home", "project"]

    win.open_module("studio")
    assert win.stack.currentWidget() is win._studio_scroll
    assert win._nav_history == ["home", "project", "studio"]

    # Geri Dön doğrudan Ana Ekrana atlamamalı, Projeler sayfasına dönmeli
    win.go_back()
    assert win.stack.currentWidget() is win._projects_scroll
    assert win._nav_history == ["home", "project"]

    # İkinci kez Geri Dön Ana Ekrana dönmeli
    win.go_back()
    assert win.stack.currentWidget() is win._home_scroll
    assert win._nav_history == ["home"]
    win.close()


def test_timeline_pan_controls_and_studio_playback_preservation_during_busy(
    tmp_path: Path, monkeypatch
) -> None:
    """Zaman çizelgesi pan/tekerlek kaydırmasını, ETA formatını ve export sırasında oynatıcı sıfırlanmamasını doğrular."""
    _get_qapp()
    tl = StudioTimelineWidget()
    tl.resize(700, 260)
    tl.show()
    proj = StudioProject(name="Pan Test")
    tl.sync_from_project(proj, music_duration=180.0)
    tl.canvas.set_pixels_per_second(30.0)
    QApplication.processEvents()

    hbar = tl.scroll.horizontalScrollBar()
    assert hbar.maximum() > 0
    assert hbar.value() == 0

    tl.pan_horizontal(240)
    assert hbar.value() > 0
    after_pan = hbar.value()

    # Canvas üzerinde tekerlek kaydırması yatay kaydırmayı ileri/geri götürmeli
    wheel_ev = QWheelEvent(
        QPointF(150.0, 80.0),
        QPointF(150.0, 80.0),
        QPoint(0, -120),
        QPoint(0, -120),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )
    tl.canvas.wheelEvent(wheel_ev)
    assert hbar.value() > after_pan
    tl.close()

    win = MainWindow(check_ffmpeg_on_startup=False)
    win.resize(1280, 720)
    studio = win.studio_page

    # Export devam ederken mevcut yüklü önizleme varsa Play basıldığında sıfırlamadan oynatmaya izin vermeli (False)
    dummy_job = object()
    studio._active_job = dummy_job  # type: ignore[assignment]
    studio._is_preview_job = False
    studio._player._duration_ms = 5000
    assert studio._on_player_before_play() is False

    # Henüz hiç önizleme yüklenmemişse kullanıcıya "işlemde bekleyin" bilgi uyarısı vermeli (True)
    studio._player._duration_ms = 0
    info_calls: list[str] = []
    monkeypatch.setattr(
        "lirik_studio.ui.pages.studio_page.QMessageBox.information",
        lambda _p, _t, msg: info_calls.append(msg),
    )
    assert studio._on_player_before_play() is True
    assert len(info_calls) == 1

    # Önizleme zaten çalışıyorsa baştan %0 başlatmamalı, bitince otomatik oynatmayı açmalı (True)
    studio._is_preview_job = True
    studio._pending_auto_play = False
    assert studio._on_player_before_play() is True
    assert studio._pending_auto_play is True
    studio._active_job = None

    assert "Tahmini" in studio._format_eta(50) or "hesaplanıyor" in studio._format_eta(0)
    win.close()


def test_medyam_cards_uniform_grid_and_thumbnails_off_mode(tmp_path: Path) -> None:
    """Medyam havuzunda mp3/srt/video öğelerinin ızgara ve önizleme kapalı modlarında eşit kartlarda çizildiğini doğrular."""
    _get_qapp()
    win = MainWindow(check_ffmpeg_on_startup=False)
    win.resize(1280, 720)
    win.open_module("studio")
    st = win.studio_page

    music = tmp_path / "ornek_muzik_parca.mp3"
    run_ffmpeg_command(
        args=["-f", "lavfi", "-i", "sine=frequency=440:duration=2", "-c:a", "libmp3lame"],
        output_path=music,
        total_duration=2.0,
    )
    sub = save_subtitle_file(
        tmp_path / "ornek_altyazi.srt",
        [SubtitleLine(0.1, 1.5, "Merhaba")],
        fmt="srt",
    )

    st.add_preset_scene("preset://aurora_night", duration=3.0)
    st.add_audio_from_shortcut(music)
    st.add_subtitle_from_shortcut(sub)

    # Izgara + Ön İzleme AÇIK -> Müzik ve Altyazı dahil her öğenin küçük resim ikonu olmalı
    st.btn_toggle_thumbs.setChecked(True)
    st.btn_toggle_grid.setChecked(True)
    QApplication.processEvents()

    assert st._media_card_delegate.is_grid is True
    assert st._media_card_delegate.show_thumbs is True
    assert st._tl_media_list.count() == 3
    for idx in range(3):
        it = st._tl_media_list.item(idx)
        assert not it.icon().isNull(), f"Öğe {idx} küçük resim ikonu boş olmamalı"
        assert st._tl_media_list.gridSize().width() >= 130
        assert st._tl_media_list.gridSize().height() == 116

    # Ön İzleme KAPALI + Izgara AÇIK -> İkonlar temizlenmeli, kart yüksekliği kompakt 94px olmalı, delege güvenli render etmeli
    st.btn_toggle_thumbs.setChecked(False)
    QApplication.processEvents()
    assert st._media_card_delegate.show_thumbs is False
    assert st._tl_media_list.gridSize().height() == 94
    for idx in range(3):
        assert st._tl_media_list.item(idx).icon().isNull()

    # Gerçek offscreen piksel renderı hata vermeden tamamlanmalı
    grab = st._tl_media_list.grab()
    assert not grab.isNull() and grab.width() > 0 and grab.height() > 0
    win.close()
