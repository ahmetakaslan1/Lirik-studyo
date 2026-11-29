"""Faz 12 doğrulama testleri: tüm sayfalarda canlı ETA, akıcı AI progress, pop-out pencere, 2 aşamalı hizalama."""

from __future__ import annotations

import os
from pathlib import Path
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QLabel, QProgressBar

from lirik_studio.ai.base import AIProvider, LyricLine, TranscribedLyricsResult
from lirik_studio.core.app_state import AppState
from lirik_studio.core.ffmpeg_probe import MediaInfo
from lirik_studio.modules.lyrics_sync import transcribe_lyrics_workflow
from lirik_studio.ui.pages.audio_cutter_page import AudioCutterPage
from lirik_studio.ui.pages.lyrics_sync_page import LyricsSyncPage, _ExpandedLyricsDialog
from lirik_studio.ui.pages.subtitles_page import SubtitlesPage
from lirik_studio.ui.pages.video_cutter_page import VideoCutterPage
from lirik_studio.ui.widgets.job_progress_helper import (
    JobProgressHelper,
    compute_asymptotic_progress,
    format_job_eta,
)


def _ensure_qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


class _TwoPassFakeProvider(AIProvider):
    def __init__(self) -> None:
        self.calls: list[str] = []

    def test_connection(self) -> tuple[bool, str]:
        return True, "OK"

    def list_available_models(self) -> list[str]:
        return ["gemini-3.8-flash"]

    def align_lyrics(
        self, audio_path: Path, lines: list[str], language_hint: str | None = None
    ) -> list[LyricLine]:
        self.calls.append(f"align:{len(lines)}")
        return [
            LyricLine(index=i, text=txt, start=round(0.4 + i * 2.5, 2), end=round(2.4 + i * 2.5, 2))
            for i, txt in enumerate(lines)
        ]

    def transcribe_lyrics(
        self, audio_path: Path, language_hint: str | None = None
    ) -> TranscribedLyricsResult:
        self.calls.append("transcribe")
        return TranscribedLyricsResult(
            lines=[
                LyricLine(index=0, text="İlk cümle buradadır", start=1.4, end=3.4),
                LyricLine(index=1, text="İkinci cümle devam eder", start=3.9, end=5.9),
            ],
            mood_summary="Sıcak akustik gece atmosferi",
            suggested_bg_color="#0F172A",
            suggested_text_color="#FFFFFF",
        )


def test_format_job_eta_and_asymptotic_progress() -> None:
    _ensure_qapp()
    assert "Hazırlanıyor" in format_job_eta(0, 0.8)
    eta_sec = format_job_eta(25, 6.0)
    assert "Tahmini kalan: ~18 sn" in eta_sec
    assert "Geçen: 6 sn" in eta_sec

    eta_min = format_job_eta(20, 40.0)
    assert "dk" in eta_min

    # Akıcı AI eğrisi süre ilerledikçe artmalı ve asla 92'yi geçmemeli
    p0 = compute_asymptotic_progress(0.0, 20.0)
    p5 = compute_asymptotic_progress(5.0, 20.0)
    p20 = compute_asymptotic_progress(20.0, 20.0)
    p120 = compute_asymptotic_progress(120.0, 20.0)
    assert p0 < p5 < p20 <= p120 <= 92


def test_job_progress_helper_smooth_ai_ramp_and_stop() -> None:
    _ensure_qapp()
    bar = QProgressBar()
    lbl = QLabel()
    helper = JobProgressHelper(bar, lbl, tick_interval_ms=200)
    helper.start("⏳ Yapay zeka söz + zaman tahmin ediyor...", estimated_duration_sec=10.0)
    # 4 saniye geçmiş gibi simüle et -> bar 15%'te takılı kalmamalı!
    helper._start_ts = time.monotonic() - 4.0
    eff = helper.on_progress(12)
    assert eff > 15
    assert bar.value() == eff
    assert "Tahmini kalan" in bar.format()
    assert "Tahmini kalan" in lbl.text()

    helper.stop(final_pct=100, status_text="Tamamlandı")
    assert bar.value() == 100
    assert bar.format() == "%p%"
    assert lbl.text() == "Tamamlandı"


def test_all_module_pages_have_progress_helper_and_visible_bar_height() -> None:
    _ensure_qapp()
    state = AppState()
    for page_cls in (AudioCutterPage, VideoCutterPage, SubtitlesPage, LyricsSyncPage):
        page = page_cls(state)
        assert hasattr(page, "_progress_helper")
        assert page._progress.minimumHeight() >= 18


def test_two_pass_transcribe_workflow_calls_transcribe_then_align(
    monkeypatch, tmp_path: Path
) -> None:
    aud = tmp_path / "demo.mp3"
    aud.write_bytes(b"fake")
    monkeypatch.setattr(
        "lirik_studio.modules.lyrics_sync.probe_media",
        lambda _p: MediaInfo(duration=30.0, audio_codec="mp3"),
    )
    provider = _TwoPassFakeProvider()
    seen_pcts: list[int] = []
    res = transcribe_lyrics_workflow(
        aud,
        language_hint="Kürtçe (Kurmancî)",
        provider=provider,
        two_pass_timing=True,
        progress_callback=seen_pcts.append,
    )
    assert provider.calls == ["transcribe", "align:2"]
    assert res.lines[0].start == 0.4
    assert res.mood_summary == "Sıcak akustik gece atmosferi"
    assert 12 in seen_pcts and 55 in seen_pcts


def test_lyrics_sync_popout_dialog_syncs_edits_and_full_song_shift() -> None:
    _ensure_qapp()
    state = AppState()
    page = LyricsSyncPage(state)
    page._audio_duration = 30.0
    page._on_align_completed(
        TranscribedLyricsResult(
            lines=[
                LyricLine(index=0, text="Eski birinci satır", start=2.0, end=4.0),
                LyricLine(index=1, text="Eski ikinci satır", start=5.0, end=7.0),
            ],
            mood_summary="Dramatik atmosfer",
            suggested_bg_color="#0B1120",
            suggested_text_color="#FFFFFF",
        )
    )
    assert page._btn_expand_popout.isEnabled()

    dlg = _ExpandedLyricsDialog(page)
    assert dlg.table.rowCount() == 2
    assert "Eski birinci satır" in dlg.draft_editor.toPlainText()

    # Pop-out tablodaki metni değiştir -> ana sayfa ve taslak senkronlanmalı
    dlg.table.item(0, 3).setText("Düzeltilmiş birinci satır")
    assert page._aligned_lines[0].text == "Düzeltilmiş birinci satır"
    assert "Düzeltilmiş birinci satır" in page._txt_draft_editor.toPlainText()

    # Pop-out üzerinden Tümünü -1.0 sn kaydır -> tüm satırlar 1.0 sn geri gelmeli
    dlg._on_shift_all(-1.0)
    assert page._aligned_lines[0].start == 1.0
    assert page._aligned_lines[1].start == 4.0

    # Taslak düzenleme kutusundan da yeni satır ekle + Tabloya Aktar
    dlg.draft_editor.setPlainText("Düzeltilmiş birinci satır\nDüzeltilmiş ikinci satır")
    dlg._on_apply_draft()
    assert page._aligned_lines[1].text == "Düzeltilmiş ikinci satır"
    dlg.close()
