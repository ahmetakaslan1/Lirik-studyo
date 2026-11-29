"""Faz 9 birim ve arayüz testleri:
- Altyazı varsayılanları (Noto Sans, 54 pt, Beyaz, Kalınlık 0, Alt, 60 px), margin=5 yazabilme,
  renk seçimi kalıcılığı (DontUseNativeDialog), konteyner kutusu otomatik açma ve onaylı Varsayılana Dön
- Zaman çizelgesinde xfade bindirmelerinin düşülmesiyle imleç-oynatma 1:1 süre uyumu
- Oynatıcı çubuğunda tıkla-atla / pürüzsüz sürükleme (_JumpableSlider)
- Medyam havuzundan çoklu seçip silme (havuz+çizelge) vs çizelgeden çıkarma ayrımı
- Altyazı eklendiğinde start_preview_job içi kendi kendini iptal döngüsünün olmaması + önizleme kalite/kırpma + kota bilgisi
"""
from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPointF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QMouseEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from lirik_studio.core.ffmpeg_probe import probe_media  # noqa: E402
from lirik_studio.core.ffmpeg_runner import run_ffmpeg_command  # noqa: E402
from lirik_studio.formats.ass import SubtitleStyle, generate_ass_content  # noqa: E402
from lirik_studio.formats.srt import SubtitleLine  # noqa: E402
from lirik_studio.modules import studio_export  # noqa: E402
from lirik_studio.modules.subtitles import save_subtitle_file  # noqa: E402
from lirik_studio.project.models import StudioProject  # noqa: E402
from lirik_studio.ui import strings_tr as S  # noqa: E402
from lirik_studio.ui.main_window import MainWindow  # noqa: E402
from lirik_studio.ui.pages.ai_settings_dialog import AISettingsDialog  # noqa: E402
from lirik_studio.ui.widgets.media_player_widget import MediaPlayerWidget  # noqa: E402
from lirik_studio.ui.widgets.studio_timeline_widget import StudioTimelineWidget  # noqa: E402
from lirik_studio.ui.widgets.subtitle_style_widget import SubtitleStyleWidget  # noqa: E402


def _get_qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app  # type: ignore[return-value]


def test_subtitle_style_defaults_margin_typing_color_pick_and_reset(monkeypatch) -> None:
    """Altyazı varsayılanlarını, 5px kenar boşluğunu, renk kalıcılığını ve onaylı Varsayılana Dön'ü doğrular."""
    _get_qapp()
    st_default = SubtitleStyle()
    assert st_default.font_size == 54
    assert st_default.outline_width == 0
    assert st_default.primary_color == "#FFFFFF"
    assert st_default.position == "bottom"
    assert st_default.margin_v == 60
    assert st_default.box_enabled is False

    w = SubtitleStyleWidget()
    assert w.spin_font_size.value() == 54
    assert w.spin_outline_width.value() == 0
    assert w.spin_margin_v.minimum() == 0
    assert w.spin_margin_v.value() == 60
    assert w.spin_margin_v.keyboardTracking() is False

    # 5 px kenar boşluğu girilebilmeli (önceden min=10 nedeniyle 60'a dönüyordu)
    w.spin_margin_v.setValue(5)
    assert w.current_style().margin_v == 5

    # Kutu rengi seçilince mavi kalmalı ve dikdörtgen konteyner otomatik etkinleşmeli
    monkeypatch.setattr(w, "_pick_color_dialog", lambda _init, _title: QColor("#1D4ED8"))
    w._pick_box_color()
    st_after_box = w.current_style()
    assert st_after_box.box_enabled is True
    assert st_after_box.box_color.startswith("#1D4ED8")

    # Çizgi rengi seçilince yeni renk korunmalı ve kalınlık 0 ise otomatik 2'ye çıkmalı
    monkeypatch.setattr(w, "_pick_color_dialog", lambda _init, _title: QColor("#FF00FF"))
    w._pick_outline_color()
    st_after_out = w.current_style()
    assert st_after_out.outline_color == "#FF00FF"
    assert st_after_out.outline_width == 2

    # ASS çıktısında konteyner etkin olduğunda BorderStyle=3 kullanılmalı
    ass_txt = generate_ass_content([SubtitleLine(0.0, 2.0, "Merhaba")], st_after_box)
    assert ",3," in ass_txt

    # Varsayılana Dön onaylanmazsa değişiklik korunmalı; onaylanırsa klasik varsayılana dönmeli
    assert w.reset_to_defaults(confirm_callback=lambda: False) is False
    assert w.current_style().margin_v == 5

    assert w.reset_to_defaults(confirm_callback=lambda: True) is True
    st_reset = w.current_style()
    assert st_reset.font_size == 54
    assert st_reset.outline_width == 0
    assert st_reset.primary_color == "#FFFFFF"
    assert st_reset.margin_v == 60
    assert st_reset.position == "bottom"
    assert st_reset.box_enabled is False
    w.close()


def test_timeline_rects_match_xfade_overlap_duration_and_playhead() -> None:
    """Zaman çizelgesindeki klip X konumlarının FFmpeg xfade bindirme düşümüyle birebir eşleştiğini doğrular."""
    _get_qapp()
    proj = StudioProject(name="Xfade Sync Test")
    proj.add_visual_clip("preset://aurora_night", duration=8.0, transition_type="fade", transition_duration=1.0)
    proj.add_visual_clip("preset://sunset_warm", duration=5.0, transition_type="fade", transition_duration=1.0)
    proj.add_visual_clip("preset://ocean_wave", duration=10.0, transition_type="fade", transition_duration=1.0)

    # Net FFmpeg süresi: 8 + 5 + 10 - 2*1 = 21.0 sn
    assert proj.total_visual_duration() == 21.0

    tl = StudioTimelineWidget()
    tl.sync_from_project(proj, music_duration=0.0)
    rects = tl.canvas._clip_rects()
    assert len(rects) == 3

    # Clip 0 başlangıç = 0.0s, Clip 1 başlangıç = 7.0s, Clip 2 başlangıç = 11.0s
    c0_sec = tl.canvas._x_to_sec(rects[0][1].left())
    c1_sec = tl.canvas._x_to_sec(rects[1][1].left())
    c2_sec = tl.canvas._x_to_sec(rects[2][1].left())
    c2_end_sec = tl.canvas._x_to_sec(rects[2][1].right())
    assert abs(c0_sec - 0.0) < 0.1
    assert abs(c1_sec - 7.0) < 0.15
    assert abs(c2_sec - 11.0) < 0.15
    assert abs(c2_end_sec - 21.0) < 0.15
    assert abs(tl.canvas._visual_gross_duration() - 21.0) < 0.05
    tl.close()


def test_player_jumpable_slider_scrubs_exact_position_without_page_jump() -> None:
    """Oynatıcı çubuğuna tıklandığında pageStep sıçraması olmadan doğrudan o konuma gidildiğini doğrular."""
    _get_qapp()
    player = MediaPlayerWidget(show_video=False)
    player.resize(500, 80)
    player.show()
    player._duration_ms = 100_000
    player._bound_start_ms = 0
    player._bound_end_ms = 100_000
    player._slider.setRange(0, 100_000)
    player._slider.setEnabled(True)
    QApplication.processEvents()

    assert player._slider.pageStep() == 0
    mid_x = float(player._slider.width()) / 2.0
    press = QMouseEvent(
        QMouseEvent.Type.MouseButtonPress,
        QPointF(mid_x, 8.0),
        QPointF(mid_x, 8.0),
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    player._slider.mousePressEvent(press)
    # Orta noktaya tıklandığında ~50.000 ms (+- %10) konumuna gitmeli
    assert 40_000 <= player._slider.value() <= 60_000

    release = QMouseEvent(
        QMouseEvent.Type.MouseButtonRelease,
        QPointF(mid_x, 8.0),
        QPointF(mid_x, 8.0),
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
    )
    player._slider.mouseReleaseEvent(release)
    player.close()


def test_medyam_pool_multi_delete_and_no_preview_restart_loop(tmp_path: Path, monkeypatch) -> None:
    """Medyam havuzundan çoklu silmeyi (çizelge dahil) ve start_preview_job'ın sonsuz iptal döngüsü açmadığını doğrular."""
    _get_qapp()
    win = MainWindow(check_ffmpeg_on_startup=False)
    win.open_module("studio")
    st = win.studio_page

    music = tmp_path / "song.mp3"
    run_ffmpeg_command(
        args=["-f", "lavfi", "-i", "sine=frequency=440:duration=2", "-c:a", "libmp3lame"],
        output_path=music,
        total_duration=2.0,
    )
    sub = save_subtitle_file(
        tmp_path / "lyrics.srt",
        [SubtitleLine(0.1, 1.8, "Test satırı")],
        fmt="srt",
    )

    st.add_preset_scene("preset://aurora_night", duration=4.0)
    st.add_preset_scene("preset://sunset_warm", duration=4.0)
    st.add_audio_from_shortcut(music)
    st.add_subtitle_from_shortcut(sub)
    assert len(st._media_pool) == 4
    assert len(st.project.tracks.visual) == 2

    # Çizelgeden çıkarınca yalnızca zaman çizelgesinden kalkmalı, Medyam havuzu 4 kalmalı
    st._on_timeline_clip_selected(0)
    st._remove_selected_visual()
    assert len(st.project.tracks.visual) == 1
    assert len(st._media_pool) == 4

    # start_preview_job çalıştırıldığında _sync_subtitle_params auto-preview timer'ı tekrar kurmamalı
    st._auto_preview_timer.stop()
    monkeypatch.setattr(st, "_run_job", lambda _fn: None)
    st.start_preview_job(tmp_path / "dummy.mp4", auto_play=False)
    assert st._auto_preview_timer.isActive() is False

    # Medyam havuzundan çoklu seçim yapıp delete_selected_pool_items çağrınca havuzdan VE çizelgeden silinmeli
    st._tl_media_list.clearSelection()
    for i in range(st._tl_media_list.count()):
        it = st._tl_media_list.item(i)
        if it and str(it.data(Qt.ItemDataRole.UserRole + 1)) in ("preset", "subtitle"):
            it.setSelected(True)
    deleted = st.delete_selected_pool_items()
    assert deleted == 3
    assert len(st._media_pool) == 1
    assert len(st.project.tracks.visual) == 0
    assert len(st.project.tracks.subtitle) == 0
    assert len(st.project.tracks.audio) == 1
    win.close()


def test_studio_preview_quality_cover_fill_and_quota_info(tmp_path: Path, monkeypatch) -> None:
    """Önizleme çözünürlük seçeneği (480p), kenarsız doldurma (cover) ve kota bilgi arayüzünü doğrular."""
    _get_qapp()
    cache_dir = tmp_path / "studio_cache"
    monkeypatch.setattr(studio_export, "STUDIO_CACHE_DIR", cache_dir)

    img = tmp_path / "kare.png"
    run_ffmpeg_command(args=["-f", "lavfi", "-i", "color=c=teal:s=400x400", "-frames:v", "1"], output_path=img)
    sub = save_subtitle_file(tmp_path / "s.srt", [SubtitleLine(0.1, 1.5, "Kalite testi")], fmt="srt")

    proj = StudioProject(name="Quality Test")
    proj.settings.fill_mode = "cover"
    proj.add_visual_clip(img, duration=2.0)
    proj.set_subtitle_track(sub)

    args, _dur = studio_export.build_studio_ffmpeg_args(proj, 854, 480, 30, is_preview=True)
    fc = args[args.index("-filter_complex") + 1]
    assert "force_original_aspect_ratio=increase,crop=854:480" in fc

    out_480 = studio_export.render_studio_preview(proj, tmp_path / "prev_480.mp4", preview_height=480)
    assert out_480.exists()
    assert probe_media(out_480).height == 480

    # Önbellek 2. koşuda (stage1_needed=False) 78% değil 0..100 arası raporlamalı
    pcts: list[int] = []
    out_480_2 = studio_export.render_studio_preview(
        proj, tmp_path / "prev_480_2.mp4", preview_height=480, progress_callback=pcts.append
    )
    assert out_480_2.exists()
    assert pcts and pcts[0] == 0

    win = MainWindow(check_ffmpeg_on_startup=False)
    assert win.btn_ai_quota_info.text() == S.BTN_AI_QUOTA_INFO
    dlg = AISettingsDialog(win)
    dlg_labels = " ".join(lbl.text() for lbl in dlg.findChildren(type(win.lbl_model_badge)))
    assert "Sözleri Saniyeye Oturtma" in dlg_labels
    dlg.close()
    win.close()


def test_frozen_runtime_bootstrap_creates_env_config_and_workspace(tmp_path: Path) -> None:
    """Kurulu (.exe) modda .env ve app_config.json yokken otomatik oluşturulduğunu ve API key yazıldığını doğrular."""
    from lirik_studio.ai.gemini_provider import read_api_key_optional, save_api_key_to_env
    from lirik_studio.core.app_config import load_app_config
    from lirik_studio.core.paths import BUNDLE_ROOT, bootstrap_user_data, get_user_data_dir

    u_dir = get_user_data_dir(frozen=True, local_app_data=tmp_path)
    assert u_dir == tmp_path / "LirikStudyo"

    bootstrap_user_data(user_data_dir=u_dir, bundle_root=BUNDLE_ROOT, create_env_if_missing=True)
    assert (u_dir / "config" / "app_config.json").exists()
    assert (u_dir / ".env").exists()
    assert (u_dir / "workspace" / "projects").is_dir()
    assert (u_dir / "workspace" / "exports").is_dir()
    assert (u_dir / "logs").is_dir()

    cfg = load_app_config(u_dir / "config" / "app_config.json")
    assert cfg.ai.model

    fresh_env = u_dir / "yeni_klasor" / ".env"
    save_api_key_to_env("AIzaFrozenTest999", env_path=fresh_env)
    assert fresh_env.exists()
    assert read_api_key_optional(fresh_env) == "AIzaFrozenTest999"
