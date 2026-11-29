"""Yapay zeka sağlayıcı arayüzü (`AIProvider`) ve `LyricLine` veri sınıfı (02_MIMARI.md bölüm 3.2)."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


@dataclass
class LyricLine:
    """Zamanlanmış tek bir şarkı sözü satırı.

    `text` alanı her zaman kullanıcının orijinal `.txt` dosyasından alınır;
    yapay zeka metni değiştiremez.
    """

    index: int
    text: str
    start: float | None
    end: float | None
    issue: str = ""


class AIProvider(Protocol):
    """Ses girdisiyle söz zamanlayabilen yapay zeka sağlayıcı sözleşmesi."""

    def align_lyrics(
        self,
        audio_path: Path,
        lines: list[str],
        language_hint: str | None = None,
    ) -> list[LyricLine]: ...

    def test_connection(self) -> str: ...

    def list_models(self) -> list[str]: ...
