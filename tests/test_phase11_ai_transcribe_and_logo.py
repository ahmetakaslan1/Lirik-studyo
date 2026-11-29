"""Faz 11 birim ve arayüz testleri:
- Studio logosu (Photo/studio.png -> assets/icons/lirik_studyo.ico & .png) ve MainWindow pencere ikonu
- Ana Ekranda yalnız sesten söz + zaman tahmini özelliğinin (%100 doğruluk uyarısıyla) tanıtılması
- Söz Çıkarma & Saniyeye Oturtma sayfasında .txt olmadan yalnız sesten AI söz + süre tahmini,
  taslak inceleme alanı uyarısı, tabloda ve metin kutusunda kelime düzenleme ve tema rengi önerisi
"""
from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from lirik_studio.ai.base import LyricLine, TranscribedLyricsResult  # noqa: E402
from lirik_studio.core.ffmpeg_runner import run_ffmpeg_command  # noqa: E402
from lirik_studio.core.paths import APP_ICON_ICO, APP_ICON_PNG  # noqa: E402
from lirik_studio.modules.lyrics_sync import save_lyrics_txt_file, transcribe_lyrics_workflow  # noqa: E402
from lirik_studio.ui import strings_tr as S  # noqa: E402
from lirik_studio.ui.home_screen import BUBBLE_SPECS  # noqa: E402
from lirik_studio.ui.main_window import MainWindow  # noqa: E402


class _FakeTranscribeAIProvider:
    def align_lyrics(self, audio_path: Path, lines: list[str], language_hint: str | None = None) -> list[LyricLine]:
        return []

    def transcribe_lyrics(self, audio_path: Path, language_hint: str | None = None) -> TranscribedLyricsResult:
        return TranscribedLyricsResult(
            lines=[
                LyricLine(0, "Gecenin sessizliği sardı şehri", 0.4, 2.2),
                LyricLine(1, "   ", 2.3, 2.5),  # boş satır temizlenmeli
                LyricLine(2, "Bir umut ışığı doğar yeniden", 2.6, 4.8),
            ],
            mood_summary="Gece ve melankolik akustik",
            suggested_bg_color="#0F172A",
            suggested_text_color="#FDE047",
        )

    def test_connection(self) -> str:
        return "OK"

    def list_models(self) -> list[str]:
        return ["gemini-3.8-flash"]


def test_app_logo_icons_and_home_card_warning() -> None:
    """Studio logosunun ICO/PNG olarak yüklendiğini ve Ana Ekran kartının sesten tahmin uyarısını gösterdiğini doğrular."""
    assert APP_ICON_ICO.exists() and APP_ICON_ICO.stat().st_size > 1000
    assert APP_ICON_PNG.exists() and APP_ICON_PNG.stat().st_size > 1000

    _app = QApplication.instance() or QApplication([])
    win = MainWindow(check_ffmpeg_on_startup=False)
    assert not win.windowIcon().isNull()

    first_card = BUBBLE_SPECS[0]
    assert first_card.module_key == "lyrics_sync"
    assert "%100 doğruluk" in first_card.description
    assert "tahmin" in first_card.description.lower()
    win.close()


def test_transcribe_lyrics_workflow_and_txt_save(tmp_path: Path) -> None:
    """Yalnız sesten söz çıkarma akışının boş satırları temizleyip .txt kaydedebildiğini doğrular."""
    aud = tmp_path / "ornek.mp3"
    run_ffmpeg_command(
        args=["-f", "lavfi", "-i", "sine=frequency=440:duration=6", "-c:a", "libmp3lame"],
        output_path=aud,
        total_duration=6.0,
    )
    res = transcribe_lyrics_workflow(aud, language_hint="Türkçe", provider=_FakeTranscribeAIProvider())
    assert len(res.lines) == 2
    assert res.lines[0].index == 0 and res.lines[1].index == 1
    assert res.lines[0].text == "Gecenin sessizliği sardı şehri"
    assert res.suggested_bg_color == "#0F172A"

    saved_txt = save_lyrics_txt_file(res.lines, tmp_path / "cikan.txt")
    assert saved_txt.exists()
    assert "Bir umut ışığı doğar yeniden" in saved_txt.read_text(encoding="utf-8")


def test_lyrics_sync_page_audio_only_transcription_review_edit_and_mood(tmp_path: Path) -> None:
    """.txt olmadan yalnızca müzikle AI taslak üretimini, uyarıyı, metin düzenlemeyi ve tema aktarımını doğrular."""
    _app = QApplication.instance() or QApplication([])
    win = MainWindow(check_ffmpeg_on_startup=False)
    win.open_module("lyrics_sync")
    page = win.lyrics_sync_page

    aud = tmp_path / "muzik.mp3"
    run_ffmpeg_command(
        args=["-f", "lavfi", "-i", "sine=frequency=520:duration=6", "-c:a", "libmp3lame"],
        output_path=aud,
        total_duration=6.0,
    )

    page.load_audio(aud)
    assert page._btn_align.isEnabled() is True
    assert page._btn_align.text() == S.LYR_BTN_TRANSCRIBE_AI

    loop = QEventLoop()
    page.start_alignment_job(provider=_FakeTranscribeAIProvider())
    assert page._active_job is not None
    page._active_job.finished.connect(loop.quit)
    QTimer.singleShot(15000, loop.quit)
    loop.exec()

    # Taslak inceleme alanı görünür olmalı ve 2 satır tabloda görünmeli
    assert page._draft_group.isVisibleTo(page) is True
    assert page.table.rowCount() == 2
    assert "Gecenin sessizliği" in page._txt_draft_editor.toPlainText()

    # Taslak metin kutusundan kelime düzelt -> Tabloya aktar -> Zamanlar korunmalı
    page._txt_draft_editor.setPlainText("Gecenin sessizliği sardı şehrimizi\nBir umut ışığı doğar yeniden")
    assert page.apply_draft_text_edits() == 2
    assert page._aligned_lines[0].text == "Gecenin sessizliği sardı şehrimizi"
    assert page._aligned_lines[0].start == 0.4

    # Tablo hücresinden doğrudan düzenleme de modeli ve taslak kutuyu güncellemeli
    page.table.item(1, 3).setText("Yeni doğan umut ışığı")
    assert page._aligned_lines[1].text == "Yeni doğan umut ışığı"
    assert "Yeni doğan umut ışığı" in page._txt_draft_editor.toPlainText()

    # Önerilen tema rengini Stüdyoya uygula
    assert page._btn_apply_mood.isVisibleTo(page) is True
    page._on_apply_mood_clicked()
    assert win.studio_page.project.settings.background_color == "#0F172A"
    assert win.studio_page.project.subtitle_styles[0].primary_color == "#FDE047"
    win.close()
