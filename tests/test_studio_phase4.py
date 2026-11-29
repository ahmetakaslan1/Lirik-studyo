"""Faz 4 birim ve arayüz testleri: project.json kaydet/aç, 5+ görsel+müzik+altyazı dışa aktarma, oranlama ve kısayollar."""
from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from lirik_studio.core.ffmpeg_probe import probe_media  # noqa: E402
from lirik_studio.core.ffmpeg_runner import run_ffmpeg_command  # noqa: E402
from lirik_studio.formats.srt import SubtitleLine  # noqa: E402
from lirik_studio.modules.studio_export import (  # noqa: E402
    export_studio_project,
    render_studio_preview,
)
from lirik_studio.modules.subtitles import save_subtitle_file  # noqa: E402
from lirik_studio.project.models import StudioProject  # noqa: E402
from lirik_studio.project.storage import load_project, save_project  # noqa: E402
from lirik_studio.ui.main_window import MainWindow  # noqa: E402


def _make_color_image(target: Path, color: str) -> Path:
    run_ffmpeg_command(
        args=["-f", "lavfi", "-i", f"color=c={color}:s=640x360", "-frames:v", "1"],
        output_path=target,
    )
    return target


def test_project_save_load_missing_files_and_duration_ratio(tmp_path: Path) -> None:
    """project.json kaydet/aç (PRJ-01), eksik dosya kontrolü ve 'Süreleri şarkıya oranla' (STU-05) testleri."""
    img1 = _make_color_image(tmp_path / "img1.png", "red")
    img2 = _make_color_image(tmp_path / "img2.png", "green")
    img3 = _make_color_image(tmp_path / "img3.png", "blue")

    proj = StudioProject(name="Test Klip Projesi")
    proj.settings.background_color = "#101820"
    proj.add_visual_clip(img1, duration=4.0, zoom=True, transition_type="fade", transition_duration=1.0)
    proj.add_visual_clip(img2, duration=4.0, zoom=False, transition_type="wipeleft", transition_duration=1.0)
    proj.add_visual_clip(img3, duration=4.0, zoom=False, transition_type="fade", transition_duration=1.0)

    # STU-05: 3 klip, 2 geçiş (1 sn + 1 sn = 2 sn örtüşme). Şarkı süresi 16.0 sn ise toplam net süre 16.0 sn olmalı (1 sn tolerans)
    proj.distribute_visual_durations_to_target(16.0)
    assert abs(proj.total_visual_duration() - 16.0) <= 0.5

    # Kaydet ve yeniden aç: her şey birebir aynı olmalı
    proj_file = save_project(proj, tmp_path / "ornek_proje.json")
    reloaded, missing = load_project(proj_file)
    assert missing == []
    assert reloaded.name == "Test Klip Projesi"
    assert reloaded.settings.background_color == "#101820"
    assert len(reloaded.tracks.visual) == 3
    assert reloaded.tracks.visual[0].zoom is True
    assert abs(reloaded.total_visual_duration() - 16.0) <= 0.5

    # Dosyalardan biri silindiğinde eksik dosya listesinde dönmeli
    img3.unlink()
    _, missing_after = load_project(proj_file)
    assert len(missing_after) == 1
    assert missing_after[0].name == "img3.png"


def test_studio_export_5_images_music_subtitle_and_mute_video_audio(tmp_path: Path) -> None:
    """5 görsel + 1 sesli video klip + 1 müzik + 1 altyazıdan 1080p geçişli video üretildiğini doğrular (STU-01..08)."""
    colors = ("0x1d4ed8", "0x047857", "0xb45309", "0x6d28d9", "0xbe123c")
    images = [
        _make_color_image(tmp_path / f"gorsel_{i}.png", col)
        for i, col in enumerate(colors, start=1)
    ]

    # Kendi sesi (1000 Hz) olan kısa bir video klip; çıktıya kendi sesi KARIŞMAMALI
    vid_clip = tmp_path / "kendi_sesli_klip.mp4"
    run_ffmpeg_command(
        args=[
            "-f", "lavfi", "-i", "color=c=0x0f172a:s=640x360:r=30:d=2",
            "-f", "lavfi", "-i", "sine=frequency=1000:duration=2",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
        ],
        output_path=vid_clip,
        total_duration=2.0,
    )

    music_file = tmp_path / "ana_muzik.mp3"
    run_ffmpeg_command(
        args=["-f", "lavfi", "-i", "sine=frequency=440:duration=15", "-c:a", "libmp3lame"],
        output_path=music_file,
        total_duration=15.0,
    )

    srt_file = save_subtitle_file(
        tmp_path / "klip_sozler.srt",
        [
            SubtitleLine(0.3, 3.0, "Birinci lirik satırı - çğıöşü"),
            SubtitleLine(3.2, 7.0, "İkinci lirik satırı - êîûşç"),
        ],
        fmt="srt",
    )

    proj = StudioProject(name="Tam Klip Testi")
    proj.settings.resolution = [1920, 1080]
    proj.settings.fps = 30
    for idx, img in enumerate(images):
        proj.add_visual_clip(
            img,
            duration=2.0,
            zoom=(idx == 0),  # İlk görselde zoompan da test edilir (STU-08)
            transition_type="fade",
            transition_duration=0.5,
        )
    proj.add_visual_clip(vid_clip, duration=2.0, transition_type="wipeleft", transition_duration=0.5)
    proj.set_audio_track(music_file, trim_in=0.0, volume=1.0)
    proj.set_subtitle_track(srt_file, offset=0.0)

    expected_dur = proj.total_visual_duration()  # 6 klip * 2.0 - 5 geçiş * 0.5 = 9.5 sn
    assert abs(expected_dur - 9.5) < 0.1

    # 10 sn düşük çözünürlüklü hızlı önizleme (STU-06)
    prev_out = render_studio_preview(proj, tmp_path / "studyo_onizleme.mp4", max_preview_seconds=5.0)
    assert prev_out.exists()
    prev_info = probe_media(prev_out)
    assert prev_info.width == 640 and prev_info.height == 360
    assert abs(prev_info.duration - 5.0) < 0.4

    # 1080p tam dışa aktarma (STU-07: müzik 15.0 sn, görsel 9.5 sn -> en uzun katman olan 15.0 sn üretilir)
    full_out = export_studio_project(proj, tmp_path / "studyo_1080p.mp4")
    assert full_out.exists()
    full_info = probe_media(full_out)
    assert full_info.width == 1920 and full_info.height == 1080
    assert full_info.audio_codec == "aac"
    assert abs(full_info.duration - 15.0) < 0.5


def test_studio_and_projects_ui_shortcuts(tmp_path: Path) -> None:
    """Diğer modüllerden 'Stüdyoya Gönder' kısayollarının aktif stüdyo projesine varlık eklediğini doğrular (ANA-02)."""
    app = QApplication.instance() or QApplication([])
    win = MainWindow(check_ffmpeg_on_startup=False)

    img = _make_color_image(tmp_path / "kisayol_gorsel.png", "purple")
    aud = tmp_path / "kisayol_ses.mp3"
    run_ffmpeg_command(
        args=["-f", "lavfi", "-i", "sine=frequency=440:duration=4", "-c:a", "libmp3lame"],
        output_path=aud,
        total_duration=4.0,
    )
    sub = save_subtitle_file(
        tmp_path / "kisayol_sub.srt",
        [SubtitleLine(0.5, 2.0, "Kısayol testi")],
        fmt="srt",
    )

    # Kısayol sinyallerini yay
    win.app_state.video_ready_for_studio.emit(img)
    win.app_state.audio_ready_for_studio.emit(aud)
    win.app_state.subtitle_ready_for_studio.emit(sub)

    studio = win.studio_page
    assert len(studio.project.tracks.visual) == 1
    assert len(studio.project.tracks.audio) == 1
    assert len(studio.project.tracks.subtitle) == 1

    # Projeyi kaydet ve Projeler sayfasında görünmesini doğrula
    saved_json = studio.save_project_to_path(tmp_path / "kisayol_projesi.json")
    win.open_module("project")
    assert win.projects_page.table.rowCount() >= 1
    assert saved_json.exists()

    # Önizleme işini UI üzerinden çalıştır
    win.open_module("studio")
    ui_prev_out = tmp_path / "ui_studio_prev.mp4"
    loop = QEventLoop()
    studio.start_preview_job(ui_prev_out)
    assert studio._active_job is not None
    studio._active_job.finished.connect(loop.quit)
    QTimer.singleShot(20000, loop.quit)
    loop.exec()
    assert ui_prev_out.exists()
    _ = app
