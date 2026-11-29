"""Faz 5 birim ve arayüz testleri: Göz düğmeli API anahtarı (.env), en uzun katman süresi, tam önizleme ve Görünüm 2 (Timeline)."""
from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QLineEdit  # noqa: E402

from lirik_studio.ai.gemini_provider import (  # noqa: E402
    read_api_key_optional,
    save_api_key_to_env,
)
from lirik_studio.core.ffmpeg_probe import probe_media  # noqa: E402
from lirik_studio.core.ffmpeg_runner import run_ffmpeg_command  # noqa: E402
from lirik_studio.modules.studio_export import (  # noqa: E402
    export_studio_project,
    render_studio_preview,
)
from lirik_studio.project.models import StudioProject  # noqa: E402
from lirik_studio.ui.main_window import MainWindow  # noqa: E402
from lirik_studio.ui.pages.ai_settings_dialog import AISettingsDialog  # noqa: E402


def _get_qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app  # type: ignore[return-value]


def test_api_key_dialog_eye_toggle_and_env_persistence(tmp_path: Path) -> None:
    """API anahtarının varsayılan gizli olduğunu, göz düğmesiyle açıldığını ve yalnızca .env'ye yazıldığını doğrular."""
    _get_qapp()
    fake_env = tmp_path / ".env"
    fake_cfg = tmp_path / "app_config.json"

    from lirik_studio.core.app_config import load_app_config, save_app_config
    save_app_config(load_app_config(), fake_cfg)

    dlg = AISettingsDialog(env_path=fake_env, config_path=fake_cfg)
    assert dlg.edit_api_key.echoMode() == QLineEdit.EchoMode.Password

    # Göz düğmesine basınca görünür olmalı, tekrar basınca gizlenmeli
    dlg.btn_toggle_eye.setChecked(True)
    assert dlg.edit_api_key.echoMode() == QLineEdit.EchoMode.Normal
    dlg.btn_toggle_eye.setChecked(False)
    assert dlg.edit_api_key.echoMode() == QLineEdit.EchoMode.Password

    # Anahtar girilip kaydedildiğinde .env dosyasına yazılmalı, app_config.json'a yazılmamalı
    test_key = "AIzaSyTestFakeKey123456789"
    dlg.edit_api_key.setText(test_key)
    dlg._on_save()

    assert read_api_key_optional(fake_env) == test_key
    assert test_key not in fake_cfg.read_text(encoding="utf-8")


def test_studio_longest_track_padding_and_full_preview(tmp_path: Path) -> None:
    """Müzik (5.0 sn) görselden (2.0 sn) uzunken videonun müziğin sonuna (5.0 sn) kadar siyah arka planla gittiğini doğrular."""
    img = tmp_path / "kisa_gorsel.png"
    run_ffmpeg_command(
        args=["-f", "lavfi", "-i", "color=c=blue:s=640x360", "-frames:v", "1"],
        output_path=img,
    )
    long_music = tmp_path / "uzun_muzik.mp3"
    run_ffmpeg_command(
        args=["-f", "lavfi", "-i", "sine=frequency=440:duration=5", "-c:a", "libmp3lame"],
        output_path=long_music,
        total_duration=5.0,
    )

    proj = StudioProject(name="Uzun Müzik Testi")
    proj.settings.resolution = [640, 360]
    proj.add_visual_clip(img, duration=2.0, transition_type="none", transition_duration=0.0)
    proj.set_audio_track(long_music, trim_in=0.0, volume=1.0)

    # Tam önizleme (max_preview_seconds=None) tüm 5.0 saniyeyi üretmeli (10 sn veya 2 sn'de kesmemeli)
    full_prev = render_studio_preview(proj, tmp_path / "tam_onizleme.mp4", max_preview_seconds=None)
    assert full_prev.exists()
    prev_info = probe_media(full_prev)
    assert abs(prev_info.duration - 5.0) < 0.45

    # Tam dışa aktarma da en uzun katman olan 5.0 saniye sürmeli
    exported = export_studio_project(proj, tmp_path / "uzun_cikti.mp4")
    assert exported.exists()
    exp_info = probe_media(exported)
    assert abs(exp_info.duration - 5.0) < 0.45


def test_studio_dual_view_mode_and_timeline_interaction(tmp_path: Path) -> None:
    """Stüdyoda Görünüm 1 (Klasik Liste) ile Görünüm 2 (Clipchamp Zaman Çizelgesi) geçişini ve süre/geçiş düzenlemeyi doğrular."""
    _get_qapp()
    win = MainWindow(check_ffmpeg_on_startup=False)
    win.open_module("studio")
    studio = win.studio_page

    img1 = tmp_path / "tl1.png"
    img2 = tmp_path / "tl2.png"
    run_ffmpeg_command(args=["-f", "lavfi", "-i", "color=c=red:s=320x180", "-frames:v", "1"], output_path=img1)
    run_ffmpeg_command(args=["-f", "lavfi", "-i", "color=c=green:s=320x180", "-frames:v", "1"], output_path=img2)

    studio.add_visual_files([img1, img2])
    assert studio.view_stack.currentIndex() == 0  # Varsayılan: Görünüm 1 (Klasik Liste)

    # Görünüm 2'ye (Clipchamp Görsel Zaman Çizelgesi) geçiş
    studio.toggle_view_mode()
    assert studio.view_stack.currentIndex() == 1
    assert not studio._left_clipchamp_panel.isHidden()

    # Zaman çizelgesindeki [+] geçiş rozetine tıklanınca sol panel Geçişler sekmesine (index 1) geçmeli
    studio._on_timeline_transition_badge_clicked(0)
    assert studio._left_clipchamp_panel.currentIndex() == 1

    # Sol panelden bir Türkçe geçiş kartı seçip tüm kliplere uygulama
    studio._tl_transitions_list.setCurrentRow(3)  # Erime / Çözülme (dissolve)
    studio._on_tl_apply_transition_all()
    assert studio.project.tracks.visual[0].transition_out is not None
    assert studio.project.tracks.visual[0].transition_out.type == "dissolve"

    # Tekrar Görünüm 1'e dönüş
    studio.toggle_view_mode()
    assert studio.view_stack.currentIndex() == 0
