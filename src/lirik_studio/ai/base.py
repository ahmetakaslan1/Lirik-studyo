"""Yapay zeka sağlayıcı arayüzü (`AIProvider`) ve `LyricLine` veri sınıfı (02_MIMARI.md bölüm 3.2)."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol


@dataclass
class LyricLine:
    """Zamanlanmış tek bir şarkı sözü satırı.

    `text` alanı orijinal `.txt` dosyasından veya kullanıcının düzenlediği AI taslağından alınır.
    """

    index: int
    text: str
    start: float | None
    end: float | None
    issue: str = ""


@dataclass
class TranscribedLyricsResult:
    """Yalnızca sesten yapay zekâ ile çıkarılmış düzenlenebilir taslak sözler ve tema önerisi."""

    lines: list[LyricLine] = field(default_factory=list)
    mood_summary: str = ""
    suggested_bg_color: str | None = None
    suggested_text_color: str | None = None


class AIProvider(Protocol):
    """Ses girdisiyle söz zamanlayabilen veya sesten söz çıkarabilen yapay zeka sağlayıcı sözleşmesi."""

    def align_lyrics(
        self,
        audio_path: Path,
        lines: list[str],
        language_hint: str | None = None,
    ) -> list[LyricLine]: ...

    def transcribe_lyrics(
        self,
        audio_path: Path,
        language_hint: str | None = None,
    ) -> TranscribedLyricsResult: ...

    def test_connection(self) -> str: ...

    def list_models(self) -> list[str]: ...
