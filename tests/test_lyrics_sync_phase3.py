"""Faz 3 birim ve arayüz testleri: TXT söz ayrıştırma, etiket gizleme, doğrulama, manuel kaydırma ve dışa aktarma."""
from __future__ import annotations

import json
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from lirik_studio.ai.base import LyricLine  # noqa: E402
from lirik_studio.ai.gemini_provider import parse_ai_timestamp  # noqa: E402
from lirik_studio.ai.usage_log import log_ai_usage  # noqa: E402
from lirik_studio.core.ffmpeg_runner import run_ffmpeg_command  # noqa: E402
from lirik_studio.core.paths import AI_USAGE_LOG_PATH  # noqa: E402
from lirik_studio.formats.lyrics_txt import (  # noqa: E402
    extract_alignable_lines,
    parse_lyrics_txt,
)
from lirik_studio.modules.lyrics_sync import (  # noqa: E402
    export_aligned_lyrics,
    find_active_lyric_index,
    shift_lines_from_index,
    shift_single_line,
    validate_aligned_lines,
)
from lirik_studio.modules.subtitles import load_subtitle_file  # noqa: E402
from lirik_studio.ui.main_window import MainWindow  # noqa: E402


class FakeAIProvider:
    """Ücretli API çağrısı yapmadan zamanlama akışını uçtan uca test eden sahte sağlayıcı."""

    def align_lyrics(self, audio_path: Path, lines: list[str], language_hint: str | None = None) -> list[LyricLine]:
        _ = (audio_path, language_hint)
        out: list[LyricLine] = []
        for idx, text in enumerate(lines):
            out.append(LyricLine(index=idx, text=text, start=round(idx * 2.0 + 0.5, 2), end=round(idx * 2.0 + 2.2, 2)))
        return out

    def test_connection(self) -> str:
        return "Sahte bağlantı tamam"

    def list_models(self) -> list[str]:
        return ["gemini-3.8-flash"]


def test_lyrics_txt_parsing_and_tag_filtering() -> None:
    """Etiket satırlarının ([Verse], [Chorus]) algılandığını ve zamanlamaya gönderilmediğini doğrular (SOZ-01, SOZ-02)."""
    raw_txt = """
    [Intro]
    Şev dirêj e, bajar kerr û lal e...

    [Verse 1]
    Di nav kolanên teng de, siya me dirêj e
    Kevirên vî bajarî, çîroka me dibêje
    [Chorus]
    Tariya şevê nikare roniya me veşêre
    """
    entries = parse_lyrics_txt(raw_txt)
    assert len(entries) == 7
    tags = [e for e in entries if e.is_tag]
    lyrics = [e for e in entries if not e.is_tag]
    assert len(tags) == 3
    assert len(lyrics) == 4
    assert [e.lyric_index for e in lyrics] == [0, 1, 2, 3]

    alignable = extract_alignable_lines(entries)
    assert len(alignable) == 4
    assert "[Intro]" not in alignable
    assert "[Chorus]" not in alignable


def test_validation_manual_shifts_and_usage_log(tmp_path: Path) -> None:
    """Zaman doğrulama, manuel kaydırma (SOZ-06), dışa aktarma (SOZ-07) ve kullanım logunu (AI-02) doğrular."""
    assert parse_ai_timestamp("01:12.40") == 72.4
    assert parse_ai_timestamp(15.25) == 15.25
    assert parse_ai_timestamp(None) is None

    lines = [
        LyricLine(0, "Birinci satır", 1.0, 3.0),
        LyricLine(1, "İkinci satır (sıra hatası)", 0.5, 2.0),
        LyricLine(2, "Üçüncü satır (belirsiz)", None, None),
        LyricLine(3, "Dördüncü satır (süreyi aşıyor)", 12.0, 15.0),
    ]
    validate_aligned_lines(lines, audio_duration=10.0)
    assert lines[0].issue == ""
    assert "Sıra hatası" in lines[1].issue
    assert "Zamanı belirsiz" in lines[2].issue
    assert "Şarkı süresini aşıyor" in lines[3].issue

    # Manuel düzeltme
    clean_lines = [
        LyricLine(0, "Satır A", 1.0, 2.5),
        LyricLine(1, "Satır B", 3.0, 4.5),
        LyricLine(2, "Satır C", 5.0, 6.5),
    ]
    shift_single_line(clean_lines, 0, 0.5, audio_duration=10.0)
    assert clean_lines[0].start == 1.5 and clean_lines[0].end == 3.0

    shift_lines_from_index(clean_lines, 1, 1.0, audio_duration=10.0)
    assert clean_lines[1].start == 4.0 and clean_lines[2].start == 6.0

    assert find_active_lyric_index(clean_lines, 4.2) == 1
    assert find_active_lyric_index(clean_lines, 9.0) == -1

    # SRT, LRC ve VTT olarak kaydetme ve düzeltilmiş zamanları doğrulama
    for fmt in ("srt", "lrc", "vtt"):
        out_path = export_aligned_lyrics(clean_lines, tmp_path / f"cikti.{fmt}", output_format=fmt)
        loaded = load_subtitle_file(out_path)
        assert len(loaded) == 3
        assert abs(loaded[0].start - 1.5) <= 0.01
        assert abs(loaded[1].start - 4.0) <= 0.01

    # AI kullanım günlüğünde anahtar veya söz metni bulunmamalı (AI-02)
    log_ai_usage("gemini-3.8-flash", "test_phase3", 100, 50, 1.2)
    assert AI_USAGE_LOG_PATH.exists()
    last_line = AI_USAGE_LOG_PATH.read_text(encoding="utf-8").strip().splitlines()[-1]
    rec = json.loads(last_line)
    assert rec["model"] == "gemini-3.8-flash"
    assert "GEMINI_API_KEY" not in last_line


def test_lyrics_sync_page_ui_tag_toggle_and_export(tmp_path: Path) -> None:
    """Arayüz sayfasında TXT yükleme, etiket gizle/göster, zamanlama ve dışa aktarma akışını doğrular."""
    app = QApplication.instance() or QApplication([])
    win = MainWindow(check_ffmpeg_on_startup=False)
    win.open_module("lyrics_sync")
    page = win.lyrics_sync_page

    txt_file = tmp_path / "sozler.txt"
    txt_file.write_text("[Verse]\nBirinci söz\n[Chorus]\nİkinci söz\n", encoding="utf-8")
    audio_file = tmp_path / "sarki.mp3"
    run_ffmpeg_command(
        args=["-f", "lavfi", "-i", "sine=frequency=440:duration=6", "-c:a", "libmp3lame"],
        output_path=audio_file,
        total_duration=6.0,
    )

    page.load_lyrics_txt(txt_file)
    page.load_audio(audio_file)

    # Etiketler açıkken 4 satır, gizlendiğinde 2 satır görünmeli (SOZ-02)
    assert page.table.rowCount() == 4
    page._chk_show_tags.setChecked(False)
    assert page.table.rowCount() == 2

    # Arka plan zamanlama işi
    loop = QEventLoop()
    page.start_alignment_job(provider=FakeAIProvider())
    assert page._active_job is not None
    page._active_job.finished.connect(loop.quit)
    QTimer.singleShot(15000, loop.quit)
    loop.exec()

    assert page._aligned_lines[0].start == 0.5
    page.table.selectRow(0)
    page.shift_selected_line(0.5)
    assert page._aligned_lines[0].start == 1.0

    exported_srt = page.export_to_path(tmp_path / "sonuc.srt", "srt")
    assert exported_srt is not None and exported_srt.exists()
    page._on_send_to_studio()
    assert exported_srt in win.app_state.pending_studio_subtitles
    _ = app
