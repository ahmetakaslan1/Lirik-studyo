"""`.txt` şarkı sözü dosyalarını ayrıştırır ve `[Verse]` gibi etiket satırlarını algılar.

Etiket satırları (`[...]`) arayüzde gizlenip gösterilebilir; ancak yapay zeka
zamanlamasına gönderilmez ve dışa aktarmada varsayılan olarak yer almaz (SOZ-01, SOZ-02).
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re

from lirik_studio.core.errors import ValidationError

TAG_LINE_RE = re.compile(r"^\[.*\]$")


@dataclass
class ParsedLyricEntry:
    """TXT dosyasındaki tek bir dolu satırı (etiket veya söz) temsil eder."""

    raw_line_no: int
    lyric_index: int | None  # Etiket satırları için None, söz satırları için 0, 1, 2...
    text: str
    is_tag: bool


def is_tag_line(line: str) -> bool:
    """Satırın `[Verse]`, `[Chorus]`, `[Nakarat]` gibi bir bölüm etiketi olup olmadığını döndürür."""
    stripped = line.strip()
    return bool(stripped) and bool(TAG_LINE_RE.match(stripped))


def parse_lyrics_txt(content: str) -> list[ParsedLyricEntry]:
    """UTF-8 söz metnini ayrıştırır; boş satırları atar, etiketleri ve sözleri numaralandırır."""
    cleaned = content.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    entries: list[ParsedLyricEntry] = []
    lyric_counter = 0

    for line_no, raw in enumerate(cleaned.split("\n"), start=1):
        text = raw.strip()
        if not text:
            continue
        if is_tag_line(text):
            entries.append(
                ParsedLyricEntry(
                    raw_line_no=line_no,
                    lyric_index=None,
                    text=text,
                    is_tag=True,
                )
            )
        else:
            entries.append(
                ParsedLyricEntry(
                    raw_line_no=line_no,
                    lyric_index=lyric_counter,
                    text=text,
                    is_tag=False,
                )
            )
            lyric_counter += 1

    return entries


def read_lyrics_txt_file(path: Path) -> list[ParsedLyricEntry]:
    """`.txt` söz dosyasını UTF-8 olarak okur ve ayrıştırır."""
    if not path.exists():
        raise ValidationError("Şarkı sözü (.txt) dosyası bulunamadı.", detail=str(path))
    return parse_lyrics_txt(path.read_text(encoding="utf-8-sig"))


def extract_alignable_lines(entries: list[ParsedLyricEntry]) -> list[str]:
    """Yalnızca etiket olmayan (`is_tag=False`) söz satırlarının metin listesini döndürür."""
    return [entry.text for entry in entries if not entry.is_tag]
