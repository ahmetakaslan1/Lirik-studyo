"""WebVTT (`.vtt`) altyazı okuma ve yazma modülü (ALT-01)."""
from __future__ import annotations

from pathlib import Path
import re

from lirik_studio.core.errors import ValidationError
from lirik_studio.formats.srt import SubtitleLine

VTT_TIME_RE = re.compile(
    r"(?:(\d{1,2}):)?(\d{2}):(\d{2})\.(\d{1,3})\s*-->\s*(?:(\d{1,2}):)?(\d{2}):(\d{2})\.(\d{1,3})"
)


def format_vtt_timestamp(seconds: float) -> str:
    """Saniyeyi `SS:DD:SN.mmm` biçimine dönüştürür."""
    ms_total = max(0, round(float(seconds) * 1000))
    hours, rem = divmod(ms_total, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}.{ms:03d}"


def _vtt_parts_to_sec(h_str: str | None, m_str: str, s_str: str, ms_str: str) -> float:
    hours = int(h_str) if h_str else 0
    ms_padded = ms_str.ljust(3, "0")[:3]
    return round(hours * 3600.0 + int(m_str) * 60.0 + int(s_str) + int(ms_padded) / 1000.0, 3)


def parse_vtt(content: str) -> list[SubtitleLine]:
    """WebVTT metnini ayrıştırıp `SubtitleLine` listesi döndürür."""
    cleaned = content.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not cleaned:
        return []

    blocks = re.split(r"\n\s*\n", cleaned)
    lines: list[SubtitleLine] = []

    for block in blocks:
        raw_lines = [ln.strip() for ln in block.split("\n") if ln.strip()]
        if not raw_lines:
            continue
        if raw_lines[0].upper().startswith("WEBVTT"):
            raw_lines = raw_lines[1:]
            if not raw_lines:
                continue

        time_idx = -1
        match = None
        for idx, candidate in enumerate(raw_lines[:2]):
            m = VTT_TIME_RE.search(candidate)
            if m:
                time_idx = idx
                match = m
                break

        if match is None:
            continue

        start_sec = _vtt_parts_to_sec(match.group(1), match.group(2), match.group(3), match.group(4))
        end_sec = _vtt_parts_to_sec(match.group(5), match.group(6), match.group(7), match.group(8))
        text_body = "\n".join(raw_lines[time_idx + 1 :]).strip()
        if text_body:
            lines.append(SubtitleLine(start=start_sec, end=max(start_sec, end_sec), text=text_body))

    return lines


def dump_vtt(lines: list[SubtitleLine]) -> str:
    """`SubtitleLine` listesini WebVTT metnine çevirir."""
    blocks: list[str] = ["WEBVTT\n"]
    for item in lines:
        start_txt = format_vtt_timestamp(item.start)
        end_txt = format_vtt_timestamp(max(item.start, item.end))
        blocks.append(f"{start_txt} --> {end_txt}\n{item.text}\n")
    return "\n".join(blocks)


def read_vtt_file(path: Path) -> list[SubtitleLine]:
    if not path.exists():
        raise ValidationError("VTT altyazı dosyası bulunamadı.", detail=str(path))
    return parse_vtt(path.read_text(encoding="utf-8-sig"))


def write_vtt_file(path: Path, lines: list[SubtitleLine]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dump_vtt(lines), encoding="utf-8")
    return path
