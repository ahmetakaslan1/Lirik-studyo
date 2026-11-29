"""Faz 6 birim ve arayüz testleri:
- Varsayılan Görünüm 2 (Clipchamp Zaman Çizelgesi)
- Tüm sahnenin birleşik önizlemesi (tek video ham yüklemesi olmadan)
- Video başına ses açma/kapatma (🔇/🔊 Mute) ve müzikle miksleme
- Sol panelden ve zaman çizelgesinden klip sıralama (Yukarı/Aşağı) ve Delete ile silme
- Video oynatıcı tam ekran (F / düğme / Esc) desteği
- Özelleştirilebilir klavye kısayolları, kaydetme ve Evet/Hayır onaylı sıfırlama (Reset)
"""
from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, Qt, QTimer  # noqa: E402
from PySide6.QtGui import QKeyEvent, QKeySequence  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from lirik_studio.core.app_config import load_app_config, save_app_config  # noqa: E402
from lirik_studio.core.ffmpeg_probe import probe_media  # noqa: E402
from lirik_studio.core.ffmpeg_runner import run_ffmpeg_command  # noqa: E402
from lirik_studio.formats.ass import SubtitleStyle, compute_ass_play_res, generate_ass_content  # noqa: E402
from lirik_studio.formats.srt import SubtitleLine  # noqa: E402
from lirik_studio.modules.studio_export import (  # noqa: E402
    build_studio_ffmpeg_args,
    export_studio_project,
)
from lirik_studio.project.models import StudioProject  # noqa: E402
from lirik_studio.ui.main_window import MainWindow  # noqa: E402
from lirik_studio.ui.pages.ai_settings_dialog import AISettingsDialog  # noqa: E402


def _get_qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app  # type: ignore[return-value]


def _make_sample_video(target: Path, color: str, freq: int, duration: float = 2.0) -> Path:
    run_ffmpeg_command(
        args=[
            "-f", "lavfi", "-i", f"color=c={color}:s=320x180:r=30:d={duration}",
            "-f", "lavfi", "-i", f"sine=frequency={freq}:duration={duration}",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            "-c:a", "aac",
        ],
        output_path=target,
        total_duration=duration,
    )
    return target


def test_default_view2_reordering_delete_and_fullscreen(tmp_path: Path) -> None:
    """Varsayılan Görünüm 2'yi, sol panelden sıralamayı, Delete ile silmeyi ve Tam Ekran (F) modunu doğrular."""
    _get_qapp()
    win = MainWindow(check_ffmpeg_on_startup=False)
    win.open_module("studio")
    studio = win.studio_page

    # 1. Varsayılan görünüm Görünüm 2 (Zaman Çizelgesi) olmalı
    assert studio.view_stack.currentIndex() == 1

    v1 = _make_sample_video(tmp_path / "v1.mp4", "red", 440, duration=2.0)
    v2 = _make_sample_video(tmp_path / "v2.mp4", "blue", 660, duration=2.0)
    img3 = tmp_path / "resim3.png"
    run_ffmpeg_command(
        args=["-f", "lavfi", "-i", "color=c=green:s=320x180", "-frames:v", "1"],
        output_path=img3,
    )

    studio.add_visual_files([v1, v2, img3])
    assert len(studio.project.tracks.visual) == 3

    # 2. Sol panelden 3. öğeyi (resim3.png, index 2) seçip 2 kez yukarı taşıyarak en başa alma
    studio._tl_media_list.setCurrentRow(2)
    studio.btn_tl_up.click()
    assert studio._current_selected_visual_row() == 1
    studio.btn_tl_up.click()
    assert studio._current_selected_visual_row() == 0

    first_asset = studio.project.get_asset(studio.project.tracks.visual[0].asset_id)
    assert first_asset is not None and Path(first_asset.path).name == "resim3.png"

    # Aşağı taşıma düğmesiyle tekrar 2. sıraya alma
    studio.btn_tl_down.click()
    second_asset = studio.project.get_asset(studio.project.tracks.visual[1].asset_id)
    assert second_asset is not None and Path(second_asset.path).name == "resim3.png"

    # 3. Zaman çizelgesinde Delete tuşuna basıldığında seçili klip silinmeli
    del_event = QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_Delete, Qt.KeyboardModifier.NoModifier)
    studio.timeline_widget.canvas.keyPressEvent(del_event)
    assert len(studio.project.tracks.visual) == 2

    # 4. Tam ekran (F / düğme / Esc) geçişi
    player = studio._player
    assert player.is_fullscreen() is False
    assert player.toggle_fullscreen() is True
    assert player.is_fullscreen() is True
    assert player.set_fullscreen(False) is False
    assert player.is_fullscreen() is False


def test_per_video_mute_unmute_and_audio_mixing(tmp_path: Path) -> None:
    """Videoların varsayılan sessiz (🔇) olduğunu, 🔊 açıldığında kendi sesinin korunduğunu ve müzikle mikslendiğini doğrular."""
    v1 = _make_sample_video(tmp_path / "klip1.mp4", "0x1e3a8a", 500, duration=2.0)
    v2 = _make_sample_video(tmp_path / "klip2.mp4", "0x0f766e", 800, duration=2.0)

    proj = StudioProject(name="Video Ses Testi")
    proj.settings.resolution = [640, 360]
    c1 = proj.add_visual_clip(v1, duration=2.0, transition_type="fade", transition_duration=0.5)
    c2 = proj.add_visual_clip(v2, duration=2.0, transition_type="none", transition_duration=0.0)

    # Varsayılan olarak her iki video da muted=True (sessiz arka plan videosu)
    assert c1.muted is True and c2.muted is True
    out_muted = export_studio_project(proj, tmp_path / "hepsi_sessiz.mp4")
    info_muted = probe_media(out_muted)
    assert info_muted.audio_codec is None

    # 1. videonun sesini açalım (muted=False), 2. video sessiz kalsın
    c1.muted = False
    out_unmuted = export_studio_project(proj, tmp_path / "birinci_sesli.mp4")
    info_unmuted = probe_media(out_unmuted)
    assert info_unmuted.audio_codec == "aac"
    assert abs(info_unmuted.duration - 3.5) < 0.4

    # Arka plan müziği de eklendiğinde hem 1. videonun sesi hem müzik mikslenmeli (amix)
    bg_music = tmp_path / "arka_muzik.mp3"
    run_ffmpeg_command(
        args=["-f", "lavfi", "-i", "sine=frequency=330:duration=4", "-c:a", "libmp3lame"],
        output_path=bg_music,
        total_duration=4.0,
    )
    proj.set_audio_track(bg_music, trim_in=0.0, volume=1.0)
    out_mixed = export_studio_project(proj, tmp_path / "miksli_cikti.mp4")
    info_mixed = probe_media(out_mixed)
    assert info_mixed.audio_codec == "aac"
    assert abs(info_mixed.duration - 4.0) < 0.45


def test_full_composite_preview_on_play_click(tmp_path: Path) -> None:
    """İki video eklendiğinde oynatıcının sadece ilk videoyu değil, geçişleriyle birleşik tam sahneyi önizlediğini doğrular."""
    _get_qapp()
    win = MainWindow(check_ffmpeg_on_startup=False)
    studio = win.studio_page

    v1 = _make_sample_video(tmp_path / "sahne1.mp4", "red", 440, duration=2.0)
    v2 = _make_sample_video(tmp_path / "sahne2.mp4", "purple", 660, duration=2.0)
    studio.add_visual_files([v1, v2])

    # İki adet 2.0 sn video + min(1.0, 2.0*0.45)=0.9 sn geçiş = 3.1 sn net birleşik sahne
    assert abs(studio.project.total_visual_duration() - 3.1) < 0.1
    assert studio._scene_dirty is True

    # Kullanıcı doğrudan Oynat düğmesine bastığında tam sahne önizleme işi başlamalı
    loop = QEventLoop()
    studio._player.toggle_play_pause()
    assert studio._active_job is not None
    studio._active_job.finished.connect(loop.quit)
    QTimer.singleShot(20000, loop.quit)
    loop.exec()

    assert studio._scene_dirty is False
    assert abs(studio._last_preview_duration - 3.1) < 0.1


def test_customizable_shortcuts_save_and_reset_confirmation(tmp_path: Path) -> None:
    """Klavye kısayollarını düzenleme, kaydetme ve Evet/Hayır onaylı varsayılana sıfırlama (Reset) akışını doğrular."""
    _get_qapp()
    fake_env = tmp_path / ".env"
    fake_cfg = tmp_path / "app_config.json"
    save_app_config(load_app_config(), fake_cfg)

    dlg = AISettingsDialog(env_path=fake_env, config_path=fake_cfg)
    assert "fullscreen" in dlg.shortcut_edits
    assert dlg.shortcut_edits["fullscreen"].keySequence().toString() == "F"

    # Kısayolları özelleştir ve kaydet
    dlg.shortcut_edits["fullscreen"].setKeySequence(QKeySequence("Ctrl+F"))
    dlg.shortcut_edits["delete_item"].setKeySequence(QKeySequence("Backspace"))
    dlg._on_save()

    reloaded = load_app_config(fake_cfg)
    assert reloaded.shortcuts.fullscreen == "Ctrl+F"
    assert reloaded.shortcuts.delete_item == "Backspace"

    # Reset'e basıp onay sorusuna "Hayır" (False) denildiğinde kısayollar değişmemeli
    dlg2 = AISettingsDialog(env_path=fake_env, config_path=fake_cfg)
    was_reset = dlg2.reset_shortcuts_to_default(confirm_callback=lambda: False)
    assert was_reset is False
    assert dlg2.shortcut_edits["fullscreen"].keySequence().toString() == "Ctrl+F"

    # Reset'e basıp onay sorusuna "Evet" (True) denildiğinde tümü varsayılana dönmeli
    was_reset_yes = dlg2.reset_shortcuts_to_default(confirm_callback=lambda: True)
    assert was_reset_yes is True
    assert dlg2.shortcut_edits["fullscreen"].keySequence().toString() == "F"
    assert dlg2.shortcut_edits["delete_item"].keySequence().toString() == "Del"


def test_ass_font_scaling_4k_label_transitions_duration_and_fill_mode(tmp_path: Path) -> None:
    """Önizleme vs 1080p/4K altyazı oranı tutarlılığını, geçiş süresini, 4K etiketini ve sığdır/kapla modunu doğrular."""
    _get_qapp()
    # 1. ASS PlayRes tutarlılığı (360p önizleme, 1080p ve 4K için aynı 1080p sanal yükseklik)
    assert compute_ass_play_res(640, 360) == (1920, 1080)
    assert compute_ass_play_res(1920, 1080) == (1920, 1080)
    assert compute_ass_play_res(3840, 2160) == (1920, 1080)
    ass_txt = generate_ass_content([SubtitleLine(0.0, 2.0, "Test")], SubtitleStyle(font_size=52), 1920, 1080)
    assert "PlayResY: 1080" in ass_txt

    # 2. Stüdyoda 4K seçimi, düğme metninin güncellenmesi ve sahne kirlenmesi (_scene_dirty)
    win = MainWindow(check_ffmpeg_on_startup=False)
    studio = win.studio_page
    img1 = tmp_path / "r1.png"
    img2 = tmp_path / "r2.png"
    run_ffmpeg_command(args=["-f", "lavfi", "-i", "color=c=red:s=320x320", "-frames:v", "1"], output_path=img1)
    run_ffmpeg_command(args=["-f", "lavfi", "-i", "color=c=blue:s=320x320", "-frames:v", "1"], output_path=img2)
    studio.add_visual_files([img1, img2])

    studio._scene_dirty = False
    studio.combo_res.setCurrentText("4K")
    assert studio.project.settings.resolution == [3840, 2160]
    assert "4K MP4" in studio._btn_export.text()
    assert studio._scene_dirty is True

    # 3. Geçiş süresi (2.5 sn) ve sürükle-bırak ile geçiş değiştirme
    studio._scene_dirty = False
    studio._tl_trans_dur.setValue(2.5)
    studio._on_timeline_transition_dropped(0, "wiperight")
    tr0 = studio.project.tracks.visual[0].transition_out
    assert tr0 is not None
    assert tr0.type == "wiperight"
    assert tr0.duration == 2.5
    assert studio._scene_dirty is True

    # 4. Kare Yerleşimi ("Tam Ekran Kapla / fill" vs "Sığdır / fit") FFmpeg filtre doğrulaması
    idx_fill = studio.combo_scale_mode.findData("fill")
    studio.combo_scale_mode.setCurrentIndex(idx_fill)
    assert studio.project.settings.scale_mode == "fill"
    args_fill, _ = build_studio_ffmpeg_args(studio.project, 1280, 720, 30)
    fc_fill = args_fill[args_fill.index("-filter_complex") + 1]
    assert "crop=1280:720" in fc_fill

    # Medyam listesi sürükle-bırak sonrası sıra güncelleme kontrolü
    studio._on_tl_media_rows_moved(None, 0, 0, None, 2)
    moved_first = studio.project.get_asset(studio.project.tracks.visual[0].asset_id)
    assert moved_first is not None and Path(moved_first.path).name == "r2.png"

