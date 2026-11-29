"""SRT (SubRip) altyazı okuma/yazma modülü ve ortak `SubtitleLine` veri sınıfı.

Tüm altyazı formatları (`srt`, `lrc`, `vtt`) bu modüldeki `SubtitleLine`
listesine dönüştürülerek ortak bir hat üzerinden işlenir (02_MIMARI.md bölüm 5.1).
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re

from lirik_studio.core.errors import ValidationError

SRT_TIME_RE = re.compile(
    r"(\d{1,2}):(\d{2}):(\d{2})[,.](\d{1,3})\s*-->\s*(\d{1,2}):(\d{2}):(\d{2})[,.](\d{1,3})"
)


@dataclass
class SubtitleLine:
    """Tek bir zamanlı altyazı satırını temsil eder (saniye cinsinden)."""

    start: float
    end: float
    text: str


def format_srt_timestamp(seconds: float) -> str:
    """Saniyeyi `SS:DD:SN,mmm` biçimine dönüştürür."""
    ms_total = max(0, round(float(seconds) * 1000))
    hours, rem = divmod(ms_total, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


def _parts_to_seconds(h_str: str, m_str: str, s_str: str, ms_str: str) -> float:
    ms_padded = ms_str.ljust(3, "0")[:3]
    return int(h_str) * 3600.0 + int(m_str) * 60.0 + int(s_str) + int(ms_padded) / 1000.0


def parse_srt(content: str) -> list[SubtitleLine]:
    """SRT metnini ayrıştırıp `SubtitleLine` listesi döndürür."""
    cleaned = content.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not cleaned:
        return []

    blocks = re.split(r"\n\s*\n", cleaned)
    lines: list[SubtitleLine] = []

    for block in blocks:
        raw_lines = [ln.strip() for ln in block.split("\n") if ln.strip()]
        if not raw_lines:
            continue

        time_idx = -1
        match = None
        for idx, candidate in enumerate(raw_lines[:2]):
            m = SRT_TIME_RE.search(candidate)
            if m:
                time_idx = idx
                match = m
                break

        if match is None:
            continue

        start_sec = _parts_to_seconds(match.group(1), match.group(2), match.group(3), match.group(4))
        end_sec = _parts_to_seconds(match.group(5), match.group(6), match.group(7), match.group(8))
        text_body = "\n".join(raw_lines[time_idx + 1 :]).strip()
        if text_body:
            lines.append(SubtitleLine(start=round(start_sec, 3), end=round(max(start_sec, end_sec), 3), text=text_body))

    return lines


def dump_srt(lines: list[SubtitleLine]) -> str:
    """`SubtitleLine` listesini SRT metnine çevirir."""
    blocks: list[str] = []
    for idx, item in enumerate(lines, start=1):
        start_txt = format_srt_timestamp(item.start)
        end_txt = format_srt_timestamp(max(item.start, item.end))
        blocks.append(f"{idx}\n{start_txt} --> {end_txt}\n{item.text}\n")
    return "\n".join(blocks)


def read_srt_file(path: Path) -> list[SubtitleLine]:
    if not path.exists():
        raise ValidationError("SRT altyazı dosyası bulunamadı.", detail=str(path))
    return parse_srt(path.read_text(encoding="utf-8-sig"))


def write_srt_file(path: Path, lines: list[SubtitleLine]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dump_srt(lines), encoding="utf-8")
    return path
