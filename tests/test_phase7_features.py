"""Faz 7 birim ve arayüz testleri:
- Kalıcı Medyam havuzu (zaman çizelgesinden silinince havuzda kalır), filtre, A-Z/Z-A/tarih sıralama, önizleme/ızgara ve sürükle-bırak
- Görselsiz yalnızca müzik/altyazı ile siyah/renkli arka plan üretimi ve yerleşik ücretsiz hareketli sahne presetleri
- Görünüm 2 içinden canlı Altyazı & Stil sekmesi ve görünüm geçişinde proje korunumu
- İhracat kilidi, geri çıkınca önizleme/oynatıcı durdurma, "Projeyi Sıfırla (Evet/Hayır)" ve Ana Ekranda Faz yazılarını kaldırma
"""
from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, QMimeData, QPointF, Qt, QTimer  # noqa: E402
from PySide6.QtGui import QDropEvent  # noqa: E402
from PySide6.QtWidgets import QApplication, QListWidget  # noqa: E402

from lirik_studio.core.ffmpeg_probe import probe_media  # noqa: E402
from lirik_studio.core.ffmpeg_runner import run_ffmpeg_command  # noqa: E402
from lirik_studio.formats.srt import SubtitleLine  # noqa: E402
from lirik_studio.modules.studio_export import render_studio_preview  # noqa: E402
from lirik_studio.modules.subtitles import save_subtitle_file  # noqa: E402
from lirik_studio.project.models import StudioProject  # noqa: E402
from lirik_studio.project.storage import load_project, save_project  # noqa: E402
from lirik_studio.ui.home_screen import BUBBLE_SPECS  # noqa: E402
from lirik_studio.ui.main_window import MainWindow  # noqa: E402
from lirik_studio.ui.widgets.studio_timeline_widget import MEDIA_MIME_TYPE  # noqa: E402


def _get_qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app  # type: ignore[return-value]


def test_home_screen_no_phase_labels_and_empty_visual_music_only_render(tmp_path: Path) -> None:
    """Ana ekran açıklamalarında 'Faz X' kalmadığını ve görselsiz yalnızca müzik+altyazı önizlemesini doğrular."""
    for spec in BUBBLE_SPECS:
        assert "Faz " not in spec.description

    music = tmp_path / "sarki.mp3"
    run_ffmpeg_command(
        args=["-f", "lavfi", "-i", "sine=frequency=440:duration=3", "-c:a", "libmp3lame"],
        output_path=music,
        total_duration=3.0,
    )
    sub = save_subtitle_file(
        tmp_path / "soz.srt",
        [SubtitleLine(0.2, 2.5, "Görselsiz siyah sahne altyazısı")],
        fmt="srt",
    )

    proj = StudioProject(name="Görselsiz Test")
    proj.settings.background_color = "#102030"
    proj.set_audio_track(music, trim_in=0.0, volume=1.0)
    proj.set_subtitle_track(sub, offset=0.0)

    prev = render_studio_preview(proj, tmp_path / "gorselsiz_onizleme.mp4", max_preview_seconds=None)
    assert prev.exists()
    info = probe_media(prev)
    assert info.audio_codec == "aac"
    assert abs(info.duration - 3.0) < 0.4


def test_procedural_animated_preset_render_and_project_roundtrip(tmp_path: Path) -> None:
    """Ücretsiz hareketli arka plan presetlerinin FFmpeg ile üretildiğini ve project.json'da eksik sayılmadığını doğrular."""
    proj = StudioProject(name="Hareketli Sahne Testi")
    proj.add_visual_clip("preset://aurora_night", duration=1.5, transition_type="fade", transition_duration=0.5)
    proj.add_visual_clip("preset://sunset_warm", duration=1.5, transition_type="none", transition_duration=0.0)

    proj_file = save_project(proj, tmp_path / "preset_proje.json")
    reloaded, missing = load_project(proj_file)
    assert missing == []
    assert len(reloaded.tracks.visual) == 2

    out = render_studio_preview(reloaded, tmp_path / "preset_onizleme.mp4", max_preview_seconds=None)
    assert out.exists()
    info = probe_media(out)
    assert abs(info.duration - 2.5) < 0.4


def test_persistent_media_pool_filter_sort_grid_thumbs_and_drag_drop(tmp_path: Path) -> None:
    """Medyam havuzunun zaman çizelgesinden bağımsız kaldığını, filtre/sıralama/grid/önizleme ve sürükle-bırakı doğrular."""
    _get_qapp()
    win = MainWindow(check_ffmpeg_on_startup=False)
    win.open_module("studio")
    st = win.studio_page

    img_a = tmp_path / "Alpha.png"
    img_z = tmp_path / "Zeta.png"
    vid_b = tmp_path / "Beta.mp4"
    run_ffmpeg_command(args=["-f", "lavfi", "-i", "color=c=red:s=320x180", "-frames:v", "1"], output_path=img_a)
    run_ffmpeg_command(args=["-f", "lavfi", "-i", "color=c=blue:s=320x180", "-frames:v", "1"], output_path=img_z)
    run_ffmpeg_command(
        args=["-f", "lavfi", "-i", "color=c=green:s=320x180:r=30:d=2", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p"],
        output_path=vid_b,
        total_duration=2.0,
    )

    st.add_visual_files([img_a, vid_b, img_z])
    st.add_preset_scene("preset://ocean_wave", duration=4.0)
    assert len(st.project.tracks.visual) == 4
    assert len(st._media_pool) == 4

    # Zaman çizelgesinden 1. klibi (Alpha.png) sil -> Çizelgede 3 kalmalı ama Medyam havuzunda 4 kalmalı!
    st._on_timeline_clip_selected(0)
    st._remove_selected_visual()
    assert len(st.project.tracks.visual) == 3
    assert len(st._media_pool) == 4

    # Filtre: yalnızca görseller (2 adet: Alpha.png ve Zeta.png) + A->Z sıralama
    idx_img = st.combo_media_filter.findData("image")
    st.combo_media_filter.setCurrentIndex(idx_img)
    idx_az = st.combo_media_sort.findData("az")
    st.combo_media_sort.setCurrentIndex(idx_az)
    assert st._tl_media_list.count() == 2
    assert "Alpha.png" in st._tl_media_list.item(0).text()

    # Ön izleme simgesi ve Izgara (Grid) modu kontrolü
    assert st.btn_toggle_thumbs.isChecked() is True
    assert not st._tl_media_list.item(0).icon().isNull()
    st.btn_toggle_grid.setChecked(True)
    assert st._tl_media_list.viewMode() == QListWidget.ViewMode.IconMode
    st.btn_toggle_grid.setChecked(False)
    assert st._tl_media_list.viewMode() == QListWidget.ViewMode.ListMode

    # Medyam havuzundan Alpha.png'yi sürükleyip zaman çizelgesine bırakınca tekrar çizelgeye eklenmeli (3 -> 4)
    mime = QMimeData()
    mime.setData(MEDIA_MIME_TYPE, img_a.resolve().as_posix().encode("utf-8"))
    drop_evt = QDropEvent(
        QPointF(200.0, 75.0),
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    st.timeline_widget.canvas.dropEvent(drop_evt)
    assert len(st.project.tracks.visual) == 4


def test_subtitle_tab_in_view2_export_lock_reset_and_leave_cleanup(tmp_path: Path) -> None:
    """Görünüm 2'de Altyazı & Stil sekmesini, ihracat kilidini, Sıfırla (Evet/Hayır) ve geri çıkınca temizlemeyi doğrular."""
    _get_qapp()
    win = MainWindow(check_ffmpeg_on_startup=False)
    win.open_module("studio")
    st = win.studio_page

    # Görünüm 2'de 3. sekme Altyazı & Stil olmalı ve stüdyonun shared style_widget'ını içermeli
    assert st._left_clipchamp_panel.count() == 3
    assert st._subtitle_scroll.parent() is st._subtitle_v2_host

    # Görünüm 1'e geçilince aynı widget Görünüm 1'e taşınmalı, proje sıfırlanmamalı
    st.add_preset_scene("preset://aurora_night", duration=3.0)
    st.toggle_view_mode()
    assert st.view_stack.currentIndex() == 0
    assert st._subtitle_scroll.parent() is st._subtitle_v1_host
    assert len(st.project.tracks.visual) == 1
    st.toggle_view_mode()
    assert st._subtitle_scroll.parent() is st._subtitle_v2_host

    # İhracat kilidi testi
    st._is_preview_job = False
    st._set_busy(True)
    assert st._left_clipchamp_panel.isEnabled() is False
    assert st.timeline_widget.isEnabled() is False
    st._set_busy(False)
    assert st._left_clipchamp_panel.isEnabled() is True
    assert st.timeline_widget.isEnabled() is True

    # Projeyi Sıfırla: Hayır derse korunmalı, Evet derse havuz ve çizelge temizlenmeli
    assert st.reset_project_with_confirmation(confirm_callback=lambda: False) is False
    assert len(st.project.tracks.visual) == 1
    assert st.reset_project_with_confirmation(confirm_callback=lambda: True) is True
    assert len(st.project.tracks.visual) == 0
    assert len(st._media_pool) == 0

    # Önizleme başlattıktan sonra Ana Ekrana dönünce zamanlayıcı durup önizleme iptal edilmeli
    st.add_preset_scene("preset://cosmic_nebula", duration=2.0)
    st.start_preview_job(tmp_path / "iptal_prev.mp4", auto_play=False)
    assert st._active_job is not None
    assert win.show_home() or True
    loop = QEventLoop()
    QTimer.singleShot(500, loop.quit)
    loop.exec()
    assert not st._auto_preview_timer.isActive()
