"""Faz 2 birim ve arayüz testleri: SRT/LRC/VTT gidiş-dönüş, ASS üretimi, altyazı gömme ve önizleme."""
from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from lirik_studio.core.ffmpeg_probe import probe_media  # noqa: E402
from lirik_studio.core.ffmpeg_runner import run_ffmpeg_command  # noqa: E402
from lirik_studio.formats.ass import (  # noqa: E402
    SubtitleStyle,
    generate_ass_content,
    hex_to_ass_color,
    make_box_color_hex,
)
from lirik_studio.formats.lrc import dump_lrc, parse_lrc  # noqa: E402
from lirik_studio.formats.srt import SubtitleLine, dump_srt, parse_srt  # noqa: E402
from lirik_studio.formats.vtt import dump_vtt, parse_vtt  # noqa: E402
from lirik_studio.modules.subtitles import (  # noqa: E402
    burn_subtitles_to_video,
    convert_subtitle_file,
    load_subtitle_file,
    render_subtitle_preview,
    save_subtitle_file,
)
from lirik_studio.ui.main_window import MainWindow  # noqa: E402


def test_srt_lrc_vtt_lossless_roundtrip_multilingual(tmp_path: Path) -> None:
    """SRT/LRC/VTT arasında dönüşümün 10 ms içinde kayıpsız ve çok dilli çalıştığını doğrular (ALT-01)."""
    original = [
        SubtitleLine(start=1.24, end=4.56, text="Türkçe karakter testi: çğıöşü ÇĞİÖŞÜ"),
        SubtitleLine(start=5.10, end=8.85, text="Kurmancî: Ev ceribandinek e - êîûşç ÊÎÛŞÇ"),
        SubtitleLine(start=9.00, end=12.40, text="ئەمە تاقیکردنەوەی کوردیی سۆرانییە"),
        SubtitleLine(start=13.05, end=16.90, text="これは日本語のテストです"),
    ]

    # SRT -> LRC -> VTT -> SRT zincirleme dönüşüm
    srt_text = dump_srt(original)
    from_srt = parse_srt(srt_text)
    lrc_text = dump_lrc(from_srt)
    from_lrc = parse_lrc(lrc_text)
    vtt_text = dump_vtt(from_lrc)
    from_vtt = parse_vtt(vtt_text)

    assert len(from_vtt) == len(original)
    for orig, conv in zip(original, from_vtt):
        assert abs(orig.start - conv.start) <= 0.01  # <= 10 ms
        assert abs(orig.end - conv.end) <= 0.01      # <= 10 ms
        assert orig.text == conv.text

    # Dosya tabanlı dönüştürme (Türkçe karakterli klasör)
    tr_dir = tmp_path / "Altyazı Dönüşüm ğüşiöç"
    srt_path = save_subtitle_file(tr_dir / "sözler.srt", original, fmt="srt")
    lrc_path = convert_subtitle_file(srt_path, tr_dir / "sözler.lrc", output_format="lrc")
    vtt_path = convert_subtitle_file(lrc_path, tr_dir / "sözler.vtt", output_format="vtt")

    reloaded = load_subtitle_file(vtt_path)
    assert len(reloaded) == 4
    assert reloaded[2].text == original[2].text
    assert reloaded[3].text == original[3].text


def test_ass_generation_styles_and_colors() -> None:
    """Dinamik stil alanlarının (renk, kutu, saydamlık, konum, fade) ASS içeriğine yansıdığını doğrular (ALT-02)."""
    assert hex_to_ass_color("#FF8000") == "&H000080FF"
    box_hex = make_box_color_hex("#000000", 50)
    style = SubtitleStyle(
        font_family="Noto Sans JP",
        font_size=52,
        primary_color="#00FF00",
        outline_color="#000000",
        outline_width=3,
        box_enabled=True,
        box_color=box_hex,
        position="top",
        margin_v=45,
        fade_in_ms=300,
        fade_out_ms=400,
    )
    ass_txt = generate_ass_content([SubtitleLine(0.5, 2.5, "Deneme satırı")], style)
    assert "Noto Sans JP,52" in ass_txt
    assert ",3," in ass_txt  # BorderStyle=3 (arka plan kutusu)
    assert ",8,40,40,45,1" in ass_txt  # Alignment=8 (üst konum) ve MarginV=45
    assert r"{\fad(300,400)}Deneme satırı" in ass_txt


def test_burn_subtitles_and_preview_in_turkish_path(tmp_path: Path) -> None:
    """Altyazı gömme (ALT-03), 5 sn önizleme (ALT-04) ve arayüz sayfasının Türkçe yolda çalıştığını doğrular."""
    work_dir = tmp_path / "Altyazı Gömme Klasörü ŞĞÜÇİÖ"
    source_video = work_dir / "kaynak video.mp4"
    run_ffmpeg_command(
        args=[
            "-f", "lavfi",
            "-i", "color=c=0x1e293b:s=640x360:r=20:d=6",
            "-c:v", "libx264",
            "-pix_fmt", "yuv420p",
        ],
        output_path=source_video,
        total_duration=6.0,
    )

    lines = [
        SubtitleLine(0.2, 2.5, "Türkçe: çğıöşü ÇĞİÖŞÜ"),
        SubtitleLine(2.6, 5.5, "Kurmancî: êîûşç | 日本語テスト"),
    ]
    style = SubtitleStyle(
        font_family="Noto Sans",
        font_size=36,
        primary_color="#FFFF00",
        box_enabled=True,
        box_color="#00000080",
        position="bottom",
        fade_in_ms=200,
        fade_out_ms=200,
    )

    burned_out = burn_subtitles_to_video(
        video_path=source_video,
        subtitle_lines=lines,
        style=style,
        output_path=work_dir / "gömülü çıktı.mp4",
    )
    assert burned_out.exists()
    assert abs(probe_media(burned_out).duration - 6.0) < 0.35

    preview_out = render_subtitle_preview(
        video_path=source_video,
        subtitle_lines=lines,
        style=style,
        output_path=work_dir / "önizleme_5sn.mp4",
        preview_start_sec=0.5,
        preview_duration_sec=3.0,
    )
    assert preview_out.exists()
    prev_info = probe_media(preview_out)
    assert prev_info.width == 640 and prev_info.height == 360
    assert abs(prev_info.duration - 3.0) < 0.35

    # UI üzerinden yükleme ve arka plan işi doğrulaması
    app = QApplication.instance() or QApplication([])
    win = MainWindow(check_ffmpeg_on_startup=False)
    win.open_module("subtitles")
    page = win.subtitles_page

    srt_file = save_subtitle_file(work_dir / "test.srt", lines, fmt="srt")
    page.load_video(source_video)
    page.load_subtitle(srt_file)
    page.style_widget.apply_style(style)
    assert page.style_widget.current_style().box_enabled is True

    ui_burn_out = work_dir / "ui_gömülü.mp4"
    loop = QEventLoop()
    page.start_burn_job(ui_burn_out)
    assert page._active_job is not None
    page._active_job.finished.connect(loop.quit)
    QTimer.singleShot(20000, loop.quit)
    loop.exec()
    assert ui_burn_out.exists()
    _ = app
